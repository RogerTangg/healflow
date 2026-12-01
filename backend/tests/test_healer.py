"""Healer prompt assembly, response schema and response handling (no network)."""

import json
from types import SimpleNamespace
from typing import Any

import pytest

from app.core.config import Settings
from app.engine.axtree import DistilledAXTree, NodeMetadata
from app.engine.healer import (
    SYSTEM_PROMPT,
    ClaudeHealer,
    FailedAttempt,
    HealerError,
    HealRequest,
    build_user_prompt,
    estimate_cost,
    parse_answer,
    response_schema,
)

TREE = DistilledAXTree(
    url="http://shop.test/?version=v3",
    text='page "Shop"\n  [1] textbox "What are you looking for?" (value="")\n  [2] button "Buy Now"',
    refs={
        1: NodeMetadata(ref_id=1, backend_node_id=10, role="textbox", name="What are you looking for?"),
        2: NodeMetadata(ref_id=2, backend_node_id=11, role="button", name="Buy Now"),
    },
    raw_html_tokens=1000,
    axtree_tokens=50,
)


def request(**overrides: Any) -> HealRequest:
    base: dict[str, Any] = {
        "step_id": "add",
        "intent": "Add the keyboard to the cart",
        "action": "click",
        "value": None,
        "failed_selector": "#btn-add-cart-p01",
        "failure": "Locator.click: Timeout 2000ms exceeded.\nCall log: ...",
        "tree": TREE,
    }
    return HealRequest(**(base | overrides))


def test_user_prompt_contains_step_context_and_tree() -> None:
    prompt = build_user_prompt(request())
    assert "intent: Add the keyboard to the cart" in prompt
    assert "action: click" in prompt
    assert "failed_selector: #btn-add-cart-p01" in prompt
    assert "failure: Locator.click: Timeout 2000ms exceeded." in prompt
    assert "Call log" not in prompt  # only the first line of the error
    assert "value:" not in prompt  # click has no value
    assert '<page url="http://shop.test/?version=v3">' in prompt
    assert TREE.text in prompt
    assert "<failed_attempts>" not in prompt


def test_user_prompt_quotes_values_and_lists_failed_attempts() -> None:
    prompt = build_user_prompt(
        request(
            action="fill",
            value='say "hi"',
            previous_attempts=[FailedAttempt(2, 'button "Buy Now"', "postcondition not met")],
        )
    )
    assert 'value: "say \\"hi\\""' in prompt
    assert '- ref 2 (button "Buy Now"): postcondition not met' in prompt


def test_static_instructions_stay_out_of_the_user_prompt() -> None:
    # Keeps the system prompt byte-stable across requests (cache friendly).
    assert "Buy Now" in SYSTEM_PROMPT and "{" not in SYSTEM_PROMPT
    assert "repair broken steps" not in build_user_prompt(request())


def test_schema_restricts_ref_id_to_refs_on_the_page() -> None:
    schema = response_schema([2, 1])
    ref = schema["properties"]["ref_id"]["anyOf"]
    assert ref[0] == {"type": "integer", "enum": [1, 2]}
    assert ref[1] == {"type": "null"}
    assert schema["required"] == ["reasoning", "ref_id"]
    assert schema["additionalProperties"] is False
    assert list(schema["properties"]) == ["reasoning", "ref_id"]  # reason before choosing


def test_schema_drops_enum_for_huge_pages() -> None:
    assert "enum" not in response_schema(list(range(1, 1000)))["properties"]["ref_id"]["anyOf"][0]


def test_parse_answer_validates_ref() -> None:
    assert parse_answer('{"reasoning": "r", "ref_id": 2}', {1, 2}).ref_id == 2
    assert parse_answer('{"reasoning": "none fits", "ref_id": null}', {1, 2}).ref_id is None
    with pytest.raises(HealerError):
        parse_answer('{"reasoning": "r", "ref_id": 9}', {1, 2})
    with pytest.raises(HealerError):
        parse_answer("not json", {1, 2})


def test_estimate_cost() -> None:
    assert estimate_cost("claude-opus-5-5", 1_000_000, 100_000) == pytest.approx(4.0 + 2.0)
    assert estimate_cost("unknown-model", 10, 10) == 0.0


class FakeMessages:
    def __init__(self, response: Any) -> None:
        self.response = response
        self.calls: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return self.response


def fake_client(response: Any) -> tuple[Any, FakeMessages]:
    messages = FakeMessages(response)
    return SimpleNamespace(beta=SimpleNamespace(messages=messages)), messages


def response(text: str | None, stop_reason: str = "end_turn", category: str | None = None) -> Any:
    content = [SimpleNamespace(type="thinking", thinking="")]
    if text is not None:
        content.append(SimpleNamespace(type="text", text=text))
    return SimpleNamespace(
        content=content,
        stop_reason=stop_reason,
        stop_details=SimpleNamespace(category=category) if category else None,
        model="claude-opus-5-5",
        usage=SimpleNamespace(
            input_tokens=900, cache_creation_input_tokens=None, cache_read_input_tokens=100, output_tokens=40
        ),
    )


async def test_claude_healer_builds_request_and_parses_decision() -> None:
    client, messages = fake_client(response(json.dumps({"reasoning": "Buy Now adds to cart", "ref_id": 2})))
    healer = ClaudeHealer(Settings(healer_model="claude-opus-5-5", healer_effort="low"), client=client)

    decision = await healer.choose(request())

    assert (decision.ref_id, decision.reasoning) == (2, "Buy Now adds to cart")
    assert (decision.input_tokens, decision.output_tokens) == (1000, 40)
    call = messages.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["system"] == SYSTEM_PROMPT
    assert call["output_config"]["effort"] == "low"
    assert call["output_config"]["format"]["schema"] == response_schema([1, 2])
    assert call["fallbacks"] == "default" and call["betas"] == ["server-side-fallback-2026-07-01"]
    assert "thinking" not in call  # adaptive by default on this model
    assert "temperature" not in call


@pytest.mark.parametrize(
    ("resp", "message"),
    [
        (response(None, stop_reason="refusal", category="cyber"), "declined"),
        (response(None, stop_reason="max_tokens"), "cut off"),
        (response(None), "no text block"),
        (response('{"reasoning": "x", "ref_id": 42}'), "not on the page"),
    ],
)
async def test_claude_healer_surfaces_bad_responses(resp: Any, message: str) -> None:
    client, _ = fake_client(resp)
    with pytest.raises(HealerError, match=message):
        await ClaudeHealer(Settings(), client=client).choose(request())


async def test_missing_credentials_become_a_healer_error(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", "/nonexistent")  # no `ant auth login` profile either
    with pytest.raises(HealerError, match="credentials|API key|not configured"):
        await ClaudeHealer(Settings(_env_file=None)).choose(request())
