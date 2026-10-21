"""Shared shadow/replay quote classification; never fabricates prices or clocks."""
from .learned_data import utc
from .orderflow_service import record_availability

TIMING_POLICY = 'shadow-quote-gap-v1'


def quote_observation(row):
    at = record_availability(row)
    keys = ('bid_timestamp','ask_timestamp','bid_received_at','ask_received_at')
    ages = {k:(at-utc(row[k])).total_seconds() for k in keys if k in row}
    if len(ages) != len(keys) or any(age < 0 for age in ages.values()):
        raise ValueError('Quote side timing missing or future')
    stale = {k:'stale' for k,age in ages.items() if age > 2}
    if stale:
        return {'available_at':at.isoformat(),'kind':'quote_gap',
            'timing_policy':TIMING_POLICY,'maximum_side_age_seconds':2,
            'side_age_seconds':ages,'invalid_sides':stale,
            'quote_forwarded_to_simulator':False}
    return {'available_at':at.isoformat(),'bid':row['bid'],'ask':row['ask']}
