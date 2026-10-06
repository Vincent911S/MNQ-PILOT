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


def safe_diagnostic(value):
    """Fixed enums and numeric codes only, including locally raised errors."""
    if type(value) is not dict:
        return {}
    result = {}
    allowed = {
        'stage': {'provider_rejection', 'authentication', 'http', 'transport'},
        'endpoint': {'Auth/loginKey', 'Account/search', 'Contract/available', 'Contract/search',
                     'History/retrieveBars', 'Order/search', 'Order/searchOpen', 'Trade/search',
                     'Position/searchOpen', 'Order/place', 'Order/modify', 'Order/cancel', 'Position/closeContract'},
        'reason': {'SHORT_TARGET_OFFSET_MUST_BE_NEGATIVE', 'LONG_STOP_OFFSET_MUST_BE_NEGATIVE',
                   'UNCLASSIFIED_PROVIDER_REJECTION', 'AUTH_INVALID_CREDENTIALS',
                   'AUTH_AGREEMENTS_REQUIRED', 'AUTH_SUBSCRIPTION_NOT_FOUND',
                   'AUTH_API_KEY_DISABLED', 'AUTH_REJECTED', 'HTTP_REQUEST_FAILED', 'TRANSPORT_UNAVAILABLE'},
    }
    for key, values in allowed.items():
        if type(value.get(key)) is str and value[key] in values:
            result[key] = value[key]
    for key in ('errorCode', 'orderId', 'http_status'):
        if type(value.get(key)) is int and 0 <= value[key] < 2**63:
            result[key] = value[key]
    return result
