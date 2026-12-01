"""Workflow REST API against a throwaway SQLite database."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("HEALFLOW_DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    get_settings.cache_clear()
    from app.main import app

    with TestClient(app) as c:
        yield c
    get_settings.cache_clear()


def test_seeds_three_workflows(client: TestClient) -> None:
    workflows = client.get("/api/workflows").json()
    assert [w["name"] for w in workflows] == ["Search and add to cart", "Checkout", "Sign in and filter"]
    assert all(s["selector"].startswith("#") for w in workflows for s in w["steps"])


def test_create_get_and_reset(client: TestClient) -> None:
    body = {
        "name": "Demo",
        "steps": [{"step_id": "s1", "action": "click", "selector": "#go", "semantic_intent": "Press go"}],
    }
    created = client.post("/api/workflows", json=body)
    assert created.status_code == 201
    wid = created.json()["id"]
    assert client.get(f"/api/workflows/{wid}").json()["steps"][0]["selector"] == "#go"
    assert client.post(f"/api/workflows/{wid}/reset").json()["steps"][0]["selector"] == "#go"


def test_validation_and_not_found(client: TestClient) -> None:
    assert client.post("/api/workflows", json={"name": "x", "steps": []}).status_code == 422
    assert client.get("/api/workflows/999").status_code == 404
    assert client.post("/api/workflows/999/run", json={}).status_code == 404
    assert client.get("/api/runs/nope/metrics").status_code == 404
    bad = {"target_version": "v9"}
    assert client.post("/api/workflows/1/run", json=bad).status_code == 422


def test_list_runs_is_empty_then_validates_limit(client: TestClient) -> None:
    assert client.get("/api/runs").json() == []
    assert client.get("/api/runs?workflow_id=1&limit=3").status_code == 200
    assert client.get("/api/runs?limit=0").status_code == 422


def test_timestamps_carry_utc_offset(client: TestClient) -> None:
    created = client.get("/api/workflows").json()[0]["created_at"]
    assert created.endswith("Z") or created.endswith("+00:00")
