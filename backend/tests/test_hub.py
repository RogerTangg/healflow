import asyncio

from app.api.hub import RunHub
from app.models.events import RunFinished, ScreencastFrame, StepCompleted, StepStarted


def frame(n: int) -> ScreencastFrame:
    return ScreencastFrame(data=str(n), width=1, height=1)


async def drain(sub) -> list:
    return [e async for e in sub]


async def test_late_subscriber_gets_full_history() -> None:
    ch = RunHub().create("r1")
    ch.publish(StepStarted(step_id="s1", action="click", description="x", selector="#a"))
    ch.publish(StepCompleted(step_id="s1", status="success", duration_ms=1))
    ch.publish(RunFinished(status="completed", total_duration_ms=2))

    events = await drain(ch.subscribe())
    assert [e.type for e in events] == ["step_started", "step_completed", "run_finished"]


async def test_slow_subscriber_only_gets_latest_frame() -> None:
    ch = RunHub().create("r1")
    sub = ch.subscribe()
    for n in range(5):
        ch.publish(frame(n))
    ch.publish(RunFinished(status="completed", total_duration_ms=1))

    events = await drain(sub)
    # Ordered events first, then only the newest frame; frames 0-3 are dropped.
    assert [e.type for e in events] == ["run_finished", "screencast_frame"]
    assert events[1].data == "4"


async def test_live_subscriber_receives_events_as_published() -> None:
    ch = RunHub().create("r1")
    sub = ch.subscribe()
    received = asyncio.create_task(drain(sub))
    await asyncio.sleep(0)
    ch.publish(StepStarted(step_id="s1", action="click", description="x", selector="#a"))
    await asyncio.sleep(0)
    ch.publish(RunFinished(status="completed", total_duration_ms=1))

    events = await asyncio.wait_for(received, timeout=1)
    assert [e.type for e in events] == ["step_started", "run_finished"]


def test_hub_evicts_oldest_runs() -> None:
    hub = RunHub(max_runs=2)
    for rid in ("a", "b", "c"):
        hub.create(rid)
    assert hub.get("a") is None
    assert hub.get("c") is not None
