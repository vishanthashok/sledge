"""Associate candidate sale prices with short excerpts from the cited document."""
from __future__ import annotations

import re
from schemas import Comp


def sale_claim(comp: Comp) -> str:
    return (f"Comp {comp.address} sold for ${comp.price.value:,.2f} "
            f"({comp.sqft:g} sqft, ${comp.price_per_sqft:.2f}/sqft)")


def sale_excerpt(comp: Comp, text: str) -> str | None:
    """Require a sold-price signal near this house, not an asking price on a list page."""
    if not isinstance(comp.price.value, (int, float)):
        return None
    street = comp.address.lower().split(",")[0]
    tokens = re.findall(r"[a-z0-9]+", street)
    if len(tokens) < 2:
        return None
    if tokens[-1] in {"st", "street", "ave", "avenue", "dr", "drive", "rd", "road", "ln", "lane"}:
        tokens.pop()
    location = r"\b" + r"[\s.-]+".join(re.escape(t) for t in tokens) + r"\b"
    amount = float(comp.price.value)
    prices = {f"{amount:,.2f}", f"{amount:.2f}"}
    if amount.is_integer():
        prices.update({str(int(amount)), f"{amount:,.0f}"})
    price = r"(?<![\d,])(?:\$\s*)?(?:" + "|".join(map(re.escape, prices)) + r")(?!\d|[.,]\d)"
    sale_before = re.compile(r"\b(?:sold|sale price|closed)\b", re.I)
    sale_after = re.compile(r"^[\s|·,-]*(?:sold|closed)\b", re.I)
    non_sale = re.compile(r"\b(?:list(?:ed)?|asking|estimate|zestimate|pending|for sale)\b", re.I)
    for match in re.finditer(price, text):
        fragment = text[max(0, match.start()-160):match.end()+100]
        if not re.search(location, fragment, re.I):
            continue
        before = text[max(0, match.start()-90):match.start()]
        after = text[match.end():match.end()+52]
        markers = list(sale_before.finditer(before))
        if markers and not non_sale.search(before[markers[-1].end():]):
            return fragment.strip()
        if sale_after.search(after) and not non_sale.search(before):
            return fragment.strip()
    return None
