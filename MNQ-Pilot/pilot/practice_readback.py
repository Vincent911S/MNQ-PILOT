"""One cancellable read-only snapshot worker; caller owns all trading state."""
from dataclasses import dataclass
from datetime import datetime, timezone
from queue import Queue, Empty
from threading import Event, Thread
import time

from .practice_policy import PracticeFault
from .practice_smoke import read_snapshot
from .practice_readback_diagnostics import ReadbackValidationError


def read_candidate_snapshot(api, policy, since, clock):
    return read_snapshot(api, policy, since, clock, allow_average_prices=True)


class ReadOnlySnapshotClient:
    ROUTES = {'Order/search', 'Trade/search', 'Position/searchOpen',
              'Order/searchOpen', 'Account/search'}

    def __init__(self, api, cancelled):
        self.api, self.cancelled = api, cancelled

    def call(self, path, payload):
        if self.cancelled.is_set():
            raise PracticeFault('Readback cancelled')
        if path not in self.ROUTES:
            raise PracticeFault('Readback worker is read-only')
        result = self.api.call(path, payload)
        if self.cancelled.is_set():
            raise PracticeFault('Readback cancelled')
        return result

    def accounts(self):
        return self.call('Account/search', {'onlyActiveAccounts': True})['accounts']


@dataclass(frozen=True)
class ReadbackResult:
    sequence: int
    started_at: datetime
    completed_at: datetime
    elapsed: float
    snapshot: dict | None
    error: str | None
    diagnostic: dict | None = None


class ReadbackWorker:
    """At most one requested/unconsumed result. No journals, state or writes."""

    def __init__(self, api, policy, since, *, clock=None, monotonic=time.monotonic,
                 reader=read_candidate_snapshot):
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.monotonic, self.reader = monotonic, reader
        self.cancelled = Event()
        self.client = ReadOnlySnapshotClient(api, self.cancelled)
        self.policy, self.since = policy, since
        self.jobs, self.results = Queue(maxsize=1), Queue(maxsize=1)
        self.pending, self.sequence, self.requested_at = False, 0, None
        self.thread = Thread(target=self._work, name='practice-readback', daemon=True)
        self.thread.start()

    def request(self):
        if self.cancelled.is_set() or self.pending:
            raise PracticeFault('Readback already pending or stopped')
        self.sequence += 1
        self.pending, self.requested_at = True, self.monotonic()
        self.jobs.put_nowait(self.sequence)

    def take(self):
        try:
            result = self.results.get_nowait()
        except Empty:
            return None
        if not self.pending or result.sequence != self.sequence:
            raise PracticeFault('Readback result sequence mismatch')
        self.pending = False
        return result

    def _work(self):
        while not self.cancelled.is_set():
            try:
                sequence = self.jobs.get(timeout=.1)
            except Empty:
                continue
            if self.cancelled.is_set():
                break
            started_at, start = self.clock(), self.monotonic()
            snapshot, error, diagnostic = None, None, None
            try:
                snapshot = self.reader(self.client, self.policy, self.since, self.clock)
            except ReadbackValidationError as exc:
                diagnostic = exc.diagnostic
                error = diagnostic['endpoint'] + ' / ' + diagnostic['stage'] + ': ' + diagnostic['reason']
            except Exception as exc:
                error = str(exc) if type(exc) is PracticeFault else type(exc).__name__
            self.results.put_nowait(ReadbackResult(sequence, started_at, self.clock(),
                self.monotonic() - start, snapshot, error, diagnostic))

    def close(self, timeout=9.):
        # Cancellation prevents subsequent endpoints. An in-flight HTTP request
        # retains the existing eight-second transport timeout; never detach writes.
        self.cancelled.set()
        self.thread.join(timeout)
        return not self.thread.is_alive()
