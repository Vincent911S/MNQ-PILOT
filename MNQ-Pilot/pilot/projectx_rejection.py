"""Allowlisted provider rejection metadata; never retain raw error prose."""
import re


def rejection_diagnostic(path, result):
    diagnostic = {'stage': 'provider_rejection', 'endpoint': path}
    for key in ('errorCode', 'orderId'):
        value = result.get(key)
        if type(value) is int and 0 <= value < 2**63:
            diagnostic[key] = value
    message = result.get('errorMessage')
    reasons = (
        (r'Invalid take profit ticks \(-?\d{1,4}\). Ticks should be less than zero when going short\.', 'SHORT_TARGET_OFFSET_MUST_BE_NEGATIVE'),
        (r'Invalid stop loss ticks \(-?\d{1,4}\). Ticks should be less than zero when longing\.', 'LONG_STOP_OFFSET_MUST_BE_NEGATIVE'),
    )
    diagnostic['reason'] = 'UNCLASSIFIED_PROVIDER_REJECTION'
    if isinstance(message, str) and len(message) <= 256:
        for pattern, reason in reasons:
            if re.fullmatch(pattern, message):
                diagnostic['reason'] = reason
                break
    return diagnostic
