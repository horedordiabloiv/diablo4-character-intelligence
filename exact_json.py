"""JSON for editable inputs, retaining decimals that cannot round-trip via float."""

import json
from decimal import Decimal, InvalidOperation


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field: " + key[:100])
        result[key] = value
    return result


def _invalid(token):
    raise ValueError("Invalid or nonfinite JSON number")


def _fraction(token):
    try:
        exact = Decimal(token)
    except InvalidOperation:
        return _invalid(token)
    approx = float(token)
    return approx if Decimal(str(approx)) == exact else exact


def ordered_range(bounds):
    """Compare the same decimal text used by the calculation graph."""
    if (not isinstance(bounds, list) or len(bounds) != 2
            or not all(type(n) in (int, float, Decimal) for n in bounds)):
        return False
    low, high = (Decimal(str(n)) for n in bounds)
    return low.is_finite() and high.is_finite() and 0 <= low <= high


def loads(text):
    return json.loads(text, parse_constant=_invalid, parse_float=_fraction,
                      object_pairs_hook=_object)


def dumps(value, *, sort_keys=False):
    # Keep the same separators and escaping as json.dumps for existing digests.
    try:
        return json.dumps(value, sort_keys=sort_keys, allow_nan=False)
    except TypeError:
        # Only take the slower path for inputs with high-precision decimals.
        pass

    def encode(v):
        if isinstance(v, Decimal):
            if not v.is_finite():
                return _invalid(v)
            return str(v)
        if isinstance(v, dict):
            keys = sorted(v) if sort_keys else v
            return "{" + ", ".join(json.dumps(str(k)) + ": " + encode(v[k]) for k in keys) + "}"
        if isinstance(v, (list, tuple)):
            return "[" + ", ".join(map(encode, v)) + "]"
        return json.dumps(v, allow_nan=False)
    return encode(value)
