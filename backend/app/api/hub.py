"""In-memory pub/sub of run events, one channel per run.

Two delivery policies, because the two kinds of event have different needs:

* Step / run events are few and must never be lost. Each channel keeps the
  full history and replays it to late subscribers, so a dashboard that opens
  the WebSocket *after* `POST /run` returned still sees every step.
* Screencast frames are many and only the newest one matters. Each subscriber
  holds at most one pending frame; a slow client skips frames instead of
  building an ever-growing backlog (which would also delay step events).
"""

import asyncio
from collections import OrderedDict, deque

from app.models.events import RunEvent, RunFinished, ScreencastFrame


class Subscription:
    def __init__(self, history: list[RunEvent], latest_frame: ScreencastFrame | None) -> None:
        self._events: deque[RunEvent] = deque(history)
        self._frame = latest_frame
        self._closed = False
        self._wake = asyncio.Event()

    def push(self, event: RunEvent) -> None:
        if isinstance(event, ScreencastFrame):
            self._frame = event  # overwrite: drop any frame the client has not taken yet
        else:
            self._events.append(event)
        self._wake.set()

    def close(self) -> None:
        self._closed = True
        self._wake.set()

    def __aiter__(self) -> "Subscription":
        return self

    async def __anext__(self) -> RunEvent:
        while True:
            # Ordered events first, so a frame never overtakes the step it shows.
            if self._events:
                return self._events.popleft()
            if self._frame is not None:
                frame, self._frame = self._frame, None
                return frame
            if self._closed:
                raise StopAsyncIteration
            self._wake.clear()
            await self._wake.wait()


class RunChannel:
    def __init__(self) -> None:
        self.history: list[RunEvent] = []
        self.latest_frame: ScreencastFrame | None = None
        self.finished = False
        self._subs: set[Subscription] = set()

    def publish(self, event: RunEvent) -> None:
        if isinstance(event, ScreencastFrame):
            self.latest_frame = event
        else:
            self.history.append(event)
        for sub in self._subs:
            sub.push(event)
        if isinstance(event, RunFinished):
            self.finished = True
            for sub in self._subs:
                sub.close()

    def subscribe(self) -> Subscription:
        sub = Subscription(self.history, self.latest_frame)
        if self.finished:
            sub.close()  # replay history, then end
        else:
            self._subs.add(sub)
        return sub

    def unsubscribe(self, sub: Subscription) -> None:
        self._subs.discard(sub)


class RunHub:
    """Registry of run channels. Keeps the most recent `max_runs` for replay."""

    def __init__(self, max_runs: int = 100) -> None:
        self._channels: OrderedDict[str, RunChannel] = OrderedDict()
        self._max_runs = max_runs

    def create(self, run_id: str) -> RunChannel:
        channel = RunChannel()
        self._channels[run_id] = channel
        while len(self._channels) > self._max_runs:
            self._channels.popitem(last=False)
        return channel

    def get(self, run_id: str) -> RunChannel | None:
        return self._channels.get(run_id)
