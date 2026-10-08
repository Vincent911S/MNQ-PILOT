"""Fixed entry rejection labels; never retain arbitrary exception prose."""

REASONS = {
    'Signal expired': 'SIGNAL_TIME_NOT_ELIGIBLE',
    'Session changed; settle the run first': 'SESSION_CHANGED',
    'Daily entry or loss count reached': 'DAILY_ENTRY_OR_LOSS_COUNT',
    'Daily account limit reached': 'DAILY_ACCOUNT_LIMIT',
    'Signal geometry or quote distance invalid': 'SIGNAL_GEOMETRY_OR_QUOTE_DISTANCE',
    'Signal differs from frozen target geometry': 'FROZEN_TARGET_GEOMETRY',
    'Target does not cover the pinned transaction costs': 'TARGET_COST_COVERAGE',
    'Five contracts exceed available risk or daily target headroom': 'QUANTITY_RISK_OR_TARGET_HEADROOM',
    'Configured entry window or blackout': 'CONFIGURED_ENTRY_WINDOW',
    'Stale or future market observation': 'MARKET_TIME_NOT_FRESH',
    'Fresh quote/trade evidence unavailable': 'MARKET_EVIDENCE_UNAVAILABLE',
    'Crossed or wide quote': 'QUOTE_CROSSED_OR_WIDE',
    'Trade and quote disagree': 'TRADE_QUOTE_DISAGREEMENT',
    'Invalid MNQ price': 'INVALID_PRICE',
}


def gate_reason(error):
    return REASONS.get(str(error), 'ENTRY_VALIDATION_REJECTED')
