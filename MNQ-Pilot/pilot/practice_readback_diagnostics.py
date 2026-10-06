"""Bounded, credential-free evidence from local readback validation failures."""
import math

from .domain import stamp
from .practice_smoke_readback import _FIELDS


class ReadbackValidationError(ValueError):
    """Only constructed around local validation, never provider exception prose."""

    def __init__(self, endpoint, stage, reason, rows=None):
        super().__init__(reason)
        self.diagnostic = {'endpoint': endpoint, 'stage': stage,
                           'reason': reason, 'rows': rows}


def safe_rows(rows, kind, policy, owned_tags):
    """Only typed market/account fields; never unknown strings or response bodies."""
    if not isinstance(rows, list) or len(rows) > 2000:
        return None
    result = []
    for row in rows:
        if not isinstance(row, dict):
            result.append({'invalid_row_type': type(row).__name__})
            continue
        kept = {}
        for key in _FIELDS[kind]:
            if key not in row:
                continue
            value = row[key]
            if value is None or type(value) is bool or type(value) is int:
                kept[key] = value
            elif type(value) is float:
                kept[key] = value if math.isfinite(value) else {'invalid_number': True}
            elif isinstance(value, str):
                if key == 'contractId' and value == policy.contract_id:
                    kept[key] = value
                elif key == 'symbolId' and value == 'F.US.MNQ':
                    kept[key] = value
                elif key == 'customTag' and value in owned_tags:
                    kept[key] = value
                elif key in ('creationTimestamp', 'updateTimestamp') and len(value) <= 64:
                    try:
                        stamp(value)
                        kept[key] = value
                    except (TypeError, ValueError):
                        kept[key] = '[invalid_timestamp]'
                else:
                    kept[key] = '[redacted_string]'
            else:
                kept[key] = {'invalid_type': type(value).__name__}
        result.append(kept)
    return result
