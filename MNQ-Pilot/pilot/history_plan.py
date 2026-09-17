"""Bounded history acquisition policy; never a trading/readiness gate."""
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta

from .coverage_calendar import default_calendar
from .domain import NY, stamp, trading_day


@dataclass(frozen=True)
class HistoryLimits:
    baseline_days: int = 14
    lookback_days: int = 28
    requests: int = 32
    rows: int = 30000
    cache_bytes: int = 8 * 1024 * 1024

    def __post_init__(self):
        if any(type(v) is not int or v <= 0 for v in asdict(self).values()):
            raise ValueError('History budgets must be positive integers')
        if not self.baseline_days <= self.lookback_days <= 28 or self.requests < 2:
            raise ValueError('Invalid history lookback/request budget')


@dataclass(frozen=True)
class FeatureWindow:
    feature: str
    start: datetime
    end: datetime
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class HistoryPlan:
    contract_id: str
    start: datetime
    cutoff: datetime
    end: datetime
    windows: tuple[FeatureWindow, ...]
    limits: HistoryLimits
    calendar_version: str
    calendar_sha256: str

    def report(self, rows, calendar):
        if calendar.digest != self.calendar_sha256:
            raise ValueError('History calendar changed during acquisition')
        present = {int(stamp(b.timestamp).timestamp() // 60) for b in rows}
        windows = []
        for window in self.windows:
            required, unknown = calendar.expected(min(max(window.start, self.start), window.end), window.end)
            reasons = list(window.reasons) + list(unknown)
            if window.start >= window.end:
                reasons.append('WINDOW_NOT_STARTED')
            if window.start < self.start:
                reasons.append('LOOKBACK_BUDGET')
            missing = required - present
            outside = {m for m in present if window.start.timestamp() <= m*60 < window.end.timestamp()} - required
            if outside and not unknown:
                reasons.append('OBSERVATION_OUTSIDE_SCHEDULE')
            if missing:
                reasons.append('MISSING_MARKET_INTERVAL')
            windows.append(dict(feature=window.feature, start=window.start.isoformat(),
                end=window.end.isoformat(), counted_from=max(window.start,self.start).isoformat(),
                scheduled_minutes=len(required),
                observed_minutes=len(required & present), missing_minutes=len(missing),
                reasons=sorted(set(reasons)),
                coverage='unverified' if unknown or window.reasons else
                         'incomplete' if reasons else 'observed' if required else 'no_scheduled_minutes'))
        return dict(schema_version=1, policy='coverage-history-v1', contract_id=self.contract_id,
                    start=self.start.isoformat(), cutoff=self.cutoff.isoformat(), end=self.end.isoformat(),
                    calendar_version=self.calendar_version, calendar_sha256=self.calendar_sha256,
                    limits=asdict(self.limits), windows=windows, controls_trading=False)


def plan_history(cfg, contract_id, cutoff, calendar=None, limits=None):
    calendar = calendar or default_calendar()
    limits = limits or HistoryLimits()
    cutoff = stamp(cutoff)
    if not contract_id or cutoff.second or cutoff.microsecond:
        raise ValueError('History planning requires contract identity and a whole-minute cutoff')
    end = cutoff + timedelta(minutes=1)
    day = date.fromisoformat(trading_day(end))
    def evening(d):
        return stamp(datetime.combine(d, time(18), NY))
    monday = day - timedelta(days=day.weekday())
    windows = [FeatureWindow('session_vwap', cfg.vwap_anchor(end), end),
               FeatureWindow('current_profile', evening(day - timedelta(days=1)), end),
               FeatureWindow('previous_week_profile', evening(monday - timedelta(days=8)),
                             evening(monday - timedelta(days=1))),
               FeatureWindow('week_to_date_profile', evening(monday - timedelta(days=1)), end)]
    previous = calendar.previous_session(day)
    windows.append(FeatureWindow('previous_day_profile',
        previous.intervals[0][0] if previous.intervals else evening(date.fromisoformat(previous.day)-timedelta(days=1)),
        evening(date.fromisoformat(previous.day)), () if previous.verified else (previous.reason,)))
    floor = cutoff - timedelta(days=limits.lookback_days)
    # Retrieve the retained indicator input span, not an assertion of readiness.
    minutes, _ = calendar.expected(floor, end)
    recent = sorted(minutes)[-600:]
    indicator_start = datetime.fromtimestamp(recent[0]*60, cutoff.tzinfo) if recent else cutoff
    _, unknown = calendar.expected(indicator_start, end)
    reasons = ('INDICATOR_SCHEDULE_UNVERIFIED',) if unknown else ()
    if len(recent) < 600:
        reasons += ('INSUFFICIENT_SCHEDULED_CONTEXT',)
    windows.append(FeatureWindow('indicator_inputs', indicator_start, end, reasons))
    desired = min(cutoff-timedelta(days=limits.baseline_days), *(w.start for w in windows))
    return HistoryPlan(contract_id, max(floor, desired), cutoff, end, tuple(windows), limits,
                       calendar.version, calendar.digest)


class HistoryBudgetExceeded(ValueError):
    pass


class BudgetedHistoryClient:
    """Counts logical history requests, including failures, before delegation.

    Provider authentication/internal transport retries remain owned by that client.
    One request is reserved for the final complete minute at the live seam.
    """
    def __init__(self, client, contract_id, limits, cancel):
        self.client, self.contract_id, self.limits, self.cancel = client, contract_id, limits, cancel
        self.requests = self.downloaded_rows = self.cached_rows = 0
        self.tail = False

    def check_rows(self, count):
        if count > self.limits.rows:
            raise HistoryBudgetExceeded('ROW_BUDGET')

    def reuse(self, count):
        self.check_rows(count + self.downloaded_rows)
        self.cached_rows = count

    def call(self, endpoint, payload):
        if self.cancel.is_set():
            raise InterruptedError('Cancelled')
        if endpoint != 'History/retrieveBars' or payload.get('contractId') != self.contract_id:
            raise ValueError('History budget client only permits the selected contract history')
        maximum = self.limits.requests if self.tail else self.limits.requests - 1
        if self.requests >= maximum:
            raise HistoryBudgetExceeded('REQUEST_BUDGET')
        self.requests += 1
        result = self.client.call(endpoint, payload)
        bars = result.get('bars') if isinstance(result, dict) else None
        if isinstance(bars, list):
            self.downloaded_rows += len(bars)
            self.check_rows(self.cached_rows + self.downloaded_rows)
        return result

    def report(self):
        return dict(requests=self.requests, downloaded_rows=self.downloaded_rows,
                    cached_rows=self.cached_rows)
