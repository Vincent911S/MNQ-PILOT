"""Frozen Practice candidate set and deterministic, account-wide arbitration."""
from dataclasses import dataclass

from .forward_paper import ForwardMarket
from .research_strategies import Variant, observe


TEAM = (
    Variant('band_reversion', 10, .25, .5, 2.5, 'short'),
    Variant('ema_pullback', 30, .25, 1., 3., 'both'),
    Variant('channel_breakout', 10, .25, .75, 2., 'short'),
)
NAMES = ('Band 2.5R', 'EMA30 pullback', 'Channel10 breakout')
TEAM_IDS = tuple(s.identity for s in TEAM)


def required_minutes(spec):
    return max(16, spec.lookback + 1, 2 * spec.lookback if spec.family == 'ema_pullback' else 0)


@dataclass(frozen=True)
class Selection:
    candidate_id: str | None
    reason: str


def select_candidate(plans):
    """All eligible observations in this closed-bar batch participate."""
    if not plans:
        return Selection(None, 'NO_ELIGIBLE_SIGNAL')
    if len({p['side'] for p in plans.values()}) != 1:
        return Selection(None, 'OPPOSING_ELIGIBLE_SIGNALS')
    return Selection(next(cid for cid in TEAM_IDS if cid in plans), 'FIXED_PRIORITY')


class TeamMarket(ForwardMarket):
    """One live bar builder and feature store; unchanged shared signal functions."""
    def __init__(self, cfg, specs, start):
        self.specs = tuple(specs)
        super().__init__(cfg, self.specs[0], start)
        self.observations = {}
        self.closed_batch = False
        self.seeded_minutes = 0

    def update(self, p):
        closed = super().update(p)
        self.closed_batch = bool(closed and self.features.bars and self.features.bars[-1] is closed)
        self.observations = {}
        if self.closed_batch:
            self.observations = {s.identity: (self.observation if s == self.spec else
                observe(self.features, *s.entry_key)) for s in self.specs}
        return closed

    def signals(self, cfg):
        # Reuse exactly the receipt-aware signal wrapper used by forward paper.
        primary, observation = self.spec, self.observation
        result = []
        try:
            for spec in self.specs:
                self.spec, self.observation = spec, self.observations.get(spec.identity)
                signals = super().signals(cfg)
                for signal in signals:
                    signal.setup_context['practice_history_seeded_minutes'] = self.seeded_minutes
                    if self.seeded_minutes:
                        signal.setup_context['provenance_status'] = 'provider_ohlcv_warm_start_plus_live_trades'
                result.extend(signals)
        finally:
            self.spec, self.observation = primary, observation
        return result
