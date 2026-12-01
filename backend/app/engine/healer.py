"""Semantic re-grounding: ask Claude which element now fulfils a broken step.

The model never invents selectors. It only picks a `ref_id` from the
distilled AXTree, and the JSON schema restricts `ref_id` to the refs that
actually exist on the page (or null), so the answer is always actionable.
"""

import json
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

import anthropic
from pydantic import BaseModel, ValidationError

from app.core.config import Settings
from app.engine.axtree import DistilledAXTree

# USD per million tokens (input, output). Used for the telemetry estimate only.
PRICES_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}

# Structured-output grammars get slow with huge enums; past this size we
# validate the ref_id after the fact instead.
_MAX_ENUM = 400


def estimate_cost(model: str | None, input_tokens: int, output_tokens: int) -> float:
    price_in, price_out = PRICES_PER_MTOK.get(model or "", (0.0, 0.0))
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000


class HealerError(RuntimeError):
    """The healer could not produce a decision (API error, refusal, bad output)."""


@dataclass(frozen=True)
class FailedAttempt:
    ref_id: int
    target: str
    reason: str


@dataclass
class HealRequest:
    step_id: str
    intent: str
    action: str
    value: str | None
    failed_selector: str
    failure: str
    tree: DistilledAXTree
    previous_attempts: list[FailedAttempt] = field(default_factory=list)


@dataclass(frozen=True)
class HealDecision:
    ref_id: int | None
    reasoning: str
    input_tokens: int = 0
    output_tokens: int = 0
    model: str | None = None
    latency_ms: float = 0.0


class Healer(Protocol):
    async def choose(self, request: HealRequest) -> HealDecision: ...


# --------------------------------------------------------------------------- #
# Prompt assembly (pure, unit-tested)
# --------------------------------------------------------------------------- #

SYSTEM_PROMPT = """\
You repair broken steps in browser automation scripts.

A step targeted an element with a CSS selector that no longer works because \
the website changed: ids and classes were renamed or hashed, the DOM was \
restructured, or the UI was redesigned with new wording and layout.

You receive the step's intent and a distilled accessibility tree of the \
current page. Every interactive element is prefixed with a [ref_id]. Choose \
the one element a person would use to carry out the intent:
- Match meaning, not exact wording: labels are often reworded in a redesign \
(for example "Add to Cart" may now read "Buy Now").
- Use the surrounding context (headings and text in the same container) to \
tell repeated controls apart, such as identical buttons on different product cards.
- The element must support the action: fill needs a text field, select needs \
a combobox or listbox, click needs a button, link or similar control.
- If an earlier choice is listed as failed, do not pick it again.
- If no element fits, return null for ref_id instead of guessing.

Keep the reasoning to one or two sentences."""

_MAX_FAILURE_CHARS = 300


def _first_line(text: str) -> str:
    stripped = text.strip()
    return stripped.splitlines()[0][:_MAX_FAILURE_CHARS] if stripped else "unknown"


def build_user_prompt(req: HealRequest) -> str:
    """Assemble the per-step prompt. Static instructions live in SYSTEM_PROMPT."""
    lines = [
        "<step>",
        f"intent: {req.intent}",
        f"action: {req.action}",
    ]
    if req.value is not None:
        lines.append(f"value: {json.dumps(req.value, ensure_ascii=False)}")
    lines += [
        f"failed_selector: {req.failed_selector}",
        f"failure: {_first_line(req.failure)}",
        "</step>",
    ]
    if req.previous_attempts:
        lines.append("<failed_attempts>")
        lines += [
            f"- ref {a.ref_id} ({a.target}): {a.reason[:_MAX_FAILURE_CHARS]}" for a in req.previous_attempts
        ]
        lines.append("</failed_attempts>")
    lines += [f'<page url="{req.tree.url}">', req.tree.text, "</page>"]
    return "\n".join(lines)


def response_schema(ref_ids: list[int]) -> dict[str, Any]:
    """JSON schema for the answer. `reasoning` comes first so the model explains
    before committing to a ref_id."""
    ref_schema: dict[str, Any] = {"type": "integer"}
    if 0 < len(ref_ids) <= _MAX_ENUM:
        ref_schema["enum"] = sorted(ref_ids)
    return {
        "type": "object",
        "properties": {
            "reasoning": {"type": "string", "description": "One or two sentences on why this element fits."},
            "ref_id": {"anyOf": [ref_schema, {"type": "null"}], "description": "Chosen [ref_id], or null."},
        },
        "required": ["reasoning", "ref_id"],
        "additionalProperties": False,
    }


class _Answer(BaseModel):
    reasoning: str
    ref_id: int | None


def parse_answer(text: str, valid_refs: set[int]) -> _Answer:
    try:
        answer = _Answer.model_validate_json(text)
    except ValidationError as exc:
        raise HealerError(f"healer returned malformed JSON: {exc.errors()[:1]}") from exc
    if answer.ref_id is not None and answer.ref_id not in valid_refs:
        raise HealerError(f"healer chose ref_id {answer.ref_id}, which is not on the page")
    return answer


# --------------------------------------------------------------------------- #
# Claude client
# --------------------------------------------------------------------------- #


class ClaudeHealer:
    def __init__(self, settings: Settings, client: anthropic.AsyncAnthropic | None = None) -> None:
        self._settings = settings
        self._client = client

    def _get_client(self) -> anthropic.AsyncAnthropic:
        if self._client is None:
            key = self._settings.anthropic_api_key
            try:
                # Without an explicit key the SDK falls back to ANTHROPIC_API_KEY / `ant auth login`.
                self._client = anthropic.AsyncAnthropic(api_key=key.get_secret_value() if key else None)
            except anthropic.AnthropicError as exc:
                raise HealerError(f"Anthropic client not configured: {exc}") from exc
        return self._client

    async def choose(self, request: HealRequest) -> HealDecision:
        model = self._settings.healer_model
        t0 = time.perf_counter()
        try:
            response = await self._get_client().beta.messages.create(
                model=model,
                max_tokens=16000,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": build_user_prompt(request)}],
                output_config={
                    "effort": self._settings.healer_effort,
                    "format": {"type": "json_schema", "schema": response_schema(list(request.tree.refs))},
                },
                # On a policy decline, let the API retry on its recommended fallback model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.AuthenticationError as exc:
            raise HealerError("Anthropic API key missing or invalid (set ANTHROPIC_API_KEY)") from exc
        except anthropic.RateLimitError as exc:
            raise HealerError("Anthropic rate limit reached") from exc
        except anthropic.APIStatusError as exc:
            raise HealerError(f"Anthropic API error {exc.status_code}: {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise HealerError("could not reach the Anthropic API") from exc
        except anthropic.AnthropicError as exc:
            raise HealerError(str(exc)) from exc
        except TypeError as exc:
            # The SDK raises TypeError when no credential is configured at all.
            if "authentication" not in str(exc):
                raise
            raise HealerError("no Anthropic credentials: set ANTHROPIC_API_KEY in backend/.env") from exc
        latency_ms = (time.perf_counter() - t0) * 1000

        usage = response.usage
        input_tokens = (
            usage.input_tokens
            + (usage.cache_creation_input_tokens or 0)
            + (usage.cache_read_input_tokens or 0)
        )
        if response.stop_reason == "refusal":
            category = response.stop_details.category if response.stop_details else None
            raise HealerError(f"model declined the request (category: {category})")
        if response.stop_reason == "max_tokens":
            raise HealerError("model output was cut off (max_tokens)")
        text = next((b.text for b in response.content if b.type == "text"), None)
        if text is None:
            raise HealerError("model returned no text block")

        answer = parse_answer(text, set(request.tree.refs))
        return HealDecision(
            ref_id=answer.ref_id,
            reasoning=answer.reasoning,
            input_tokens=input_tokens,
            output_tokens=usage.output_tokens,
            model=response.model,
            latency_ms=latency_ms,
        )
