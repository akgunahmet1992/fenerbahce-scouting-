"""FM export'larında ve Transfermarkt/FBref sayfalarında geçen para/tutar
metinlerini (€1.2M, £950K, €5.00m, Th., vb.) sayıya çevirir."""
from __future__ import annotations

import re

_MONEY_RE = re.compile(r"([\d.,]+)\s*(mio|th\.?|[kmb])?", re.IGNORECASE)
_MULTIPLIER = {
    "": 1, "k": 1_000, "th": 1_000, "th.": 1_000,
    "m": 1_000_000, "mio": 1_000_000, "b": 1_000_000_000,
}
_UNKNOWN_TOKENS = {"not for sale", "unknown", "-", "n/a", "?"}


def parse_money(value) -> float | None:
    if value is None:
        return None
    text_value = str(value).strip()
    if not text_value or text_value.lower() in _UNKNOWN_TOKENS:
        return None
    match = _MONEY_RE.search(text_value)
    if not match:
        return None
    amount_str, suffix = match.groups()
    try:
        amount = float(amount_str.replace(",", ""))
    except ValueError:
        return None
    return amount * _MULTIPLIER.get((suffix or "").lower(), 1)
