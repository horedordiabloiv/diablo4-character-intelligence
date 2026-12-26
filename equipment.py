"""Optional exact matching for a single synthetic stat line per stat."""
import re
from decimal import Decimal

NUMBER = r'[0-9]+(?:\.[0-9]+)?'


def match_line(raw, label, unit):
    suffix = '%' if unit == 'percentage-points' else ''
    number = f'({NUMBER}){suffix}'
    pattern = rf'\+{number} {re.escape(label)}(?: \[{number} ?[–-] ?{number}\])?'
    match = re.fullmatch(pattern, raw)
    if not match:
        return None
    value, low, high = match.groups()
    if low is not None and not Decimal(low) <= Decimal(value) <= Decimal(high):
        return None
    return value
