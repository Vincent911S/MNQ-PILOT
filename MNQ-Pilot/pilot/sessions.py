"""Session overrides for local paper testing; never persisted into broker config."""
from dataclasses import dataclass, asdict
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo
from .domain import Config, NY, stamp, trading_day

LONDON = ZoneInfo('Europe/London')
PRESETS = {
    'ny': 'New York · configured entry hours',
    'all': 'Test now · all available hours',
    'asia': 'Asia · 18:00–02:00 New York',
    'london': 'London · 08:00–16:00 London',
}
STRATEGIES = {'scalp':'Scalp research', 'mixed':'Scalps + continuation', 'continuation':'Original continuation'}

@dataclass
class PaperConfig(Config):
    paper_session: str = 'ny'
    paper_strategy: str = 'continuation'
    scalp_profile: str = 'baseline'

    def available(self, dt):
        local = stamp(dt).astimezone(NY)
        day = trading_day(dt)
        if datetime.fromisoformat(day).weekday() >= 5 or day in self.closed_dates:
            return False
        # Retain the existing conservative 15:55 ET cutoff, reopening at 18:00 ET.
        cutoff = min(time(15,55), time.fromisoformat(self.early_closes.get(day, '15:55')))
        return local.time() >= time(18) or local.time() < cutoff

    def in_window(self, dt):
        local = stamp(dt).astimezone(NY)
        if self.paper_session == 'all': return True
        if self.paper_session == 'asia': return local.time() >= time(18) or local.time() < time(2)
        london = stamp(dt).astimezone(LONDON)
        return london.weekday() < 5 and time(8) <= london.time() < time(16)

    def must_flatten(self, dt):
        if self.paper_session == 'ny': return super().must_flatten(dt)
        return not self.available(dt) or not self.in_window(dt)

    def entry_allowed(self, dt):
        if self.paper_session == 'ny': return super().entry_allowed(dt)
        dt = stamp(dt)
        return not self.must_flatten(dt) and not any(stamp(x['start']) <= dt <= stamp(x['end']) for x in self.blackouts)

    def vwap_anchor(self, dt):
        if self.paper_session == 'ny': return super().vwap_anchor(dt)
        if self.paper_session == 'london':
            local = stamp(dt).astimezone(LONDON)
            anchor = datetime.combine(local.date(), time(8), LONDON)
        else:
            local = stamp(dt).astimezone(NY)
            date = local.date() - timedelta(days=local.time() < time(18))
            anchor = datetime.combine(date, time(18), NY)
        return stamp(anchor)


def paper_config(cfg, session, strategy='continuation'):
    if session not in PRESETS: raise ValueError('Unknown paper session')
    if strategy not in STRATEGIES: raise ValueError('Unknown paper strategy')
    values={k:v for k,v in asdict(cfg).items() if k in Config.__dataclass_fields__}
    return PaperConfig(**values, paper_session=session, paper_strategy=strategy)
