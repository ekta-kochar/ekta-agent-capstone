"""Per-run controls. Never cache personal data across runs or sessions."""
import asyncio
import fcntl
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import Event
from time import monotonic

ACTIVE = ContextVar("analysis_control", default=None)


class BusyError(ValueError):
    pass


@dataclass
class Control:
    timeout: float = 180
    started: float = field(default_factory=monotonic)
    cancel: Event = field(default_factory=Event)
    calls: int = 0
    stage: str = "Connecting to tools"
    partial: str = ""
    metrics: object = None
    retries: dict = field(default_factory=dict)
    requests: dict = field(default_factory=dict)

    @property
    def elapsed(self):
        return monotonic()-self.started

    def stopped(self):
        if not self.partial:
            if self.cancel.is_set():
                self.partial = "Cancelled"
            elif self.elapsed >= self.timeout:
                self.partial = "Timed out"
        return bool(self.partial)

    async def invoke(self, key, operation):
        if self.stopped():
            return None
        if key in self.requests:
            return self.requests[key]
        self.calls += 1
        task = asyncio.create_task(operation())
        try:
            while not self.stopped():
                done, _ = await asyncio.wait([task], timeout=0.2)
                if done:
                    self.requests[key] = task.result()
                    return self.requests[key]
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        return None


@contextmanager
def exclusive(control):
    # Advisory lock on a stable read-only project file, shared by local CLI and UI processes.
    with open(__file__, "rb") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise BusyError("Another analysis is running. Wait for it to finish or cancel it first.") from None
        token = ACTIVE.set(control)
        try:
            yield
        finally:
            ACTIVE.reset(token)
            control.requests.clear()


class AnalysisJob:
    """The worker owns the event loop. Only the Streamlit script renders progress."""

    def __init__(self, operation, timeout=180):
        from concurrent.futures import Future
        from threading import Thread
        self.control = Control(timeout=timeout)
        self.result = Future()

        def work():
            try:
                self.result.set_result(asyncio.run(operation(self.control)))
            except Exception as error:
                self.result.set_exception(error)

        Thread(target=work, name="skillalign-analysis", daemon=True).start()

    def cancel(self):
        self.control.cancel.set()
