from __future__ import annotations

import asyncio
import math
from datetime import datetime
import re
from typing import Optional

from pydantic import BaseModel, Field

from pipeline.llm import call_claude_json
from pipeline.search import PageDocument, merge_search_and_extracts, tavily_extract, tavily_search
from schemas import Comp, SubjectProperty, Value

COMP_DOMAINS = ["redfin.com", "zillow.com", "realtor.com"]


class RawComp(BaseModel):
    address: str
    price: Optional[float] = None
    sold_date: Optional[str] = None
    sqft: Optional[float] = None
    beds: Optional[float] = None
    baths: Optional[float] = None
    source_url: Optional[str] = None


class RawCompsResponse(BaseModel):
    comps: list[RawComp] = Field(default_factory=list)


COMPS_SYSTEM_PROMPT = """You extract recently sold residential comparable properties in Travis County / Austin, Texas from web search results and extracted pages.
RULES:
1. Return ONLY valid JSON matching {"comps": [{"address": string, "price": number, "sold_date": string|null, "sqft": number, "beds": number|null, "baths": number|null, "source_url": string}]}.
2. NEVER invent, estimate, or hallucinate any address, sold price, sqft, date, or URL.
3. Include ONLY properties that have an explicit SOLD price (not active listing price or Zestimate unless clearly marked sold), an explicit sqft number, and an exact source_url from the provided documents.
4. Exclude the subject property itself.
5. Format sold_date as YYYY-MM-DD when full date is given, or YYYY-MM if only month/year is given, or null if not stated.
6. price and sqft MUST be plain JSON numbers (no commas or dollar signs).
7. Extract up to 10 verified sold comps that appear in the documents (prefer the most recent and closest in size).
"""


def _extract_zip(address: str) -> str:
    match = re.search(r"\b(78\d{3})\b", address)
    return match.group(1) if match else ""


def _extract_street(address: str) -> str:
    first_part = address.split(",")[0].strip()
    # Drop leading house number to get street name
    parts = first_part.split()
    if len(parts) >= 2 and re.match(r"^\d+[A-Za-z]?$", parts[0]):
        return " ".join(parts[1:])
    return first_part


def _normalize_address(addr: str) -> str:
    # Ignore city/ZIP variations, but keep unit identifiers distinct.
    line = re.split(r",(?!\s*(?:apartment\b|apt\b|unit\b|suite\b|#))|\s+austin\s+tx\b", addr.lower(), maxsplit=1)[0]
    line = re.sub(r"\b(?:apartment|apt|unit)\b\.?\s*|#", " unit ", line)
    aliases = {"street": "st", "avenue": "ave", "drive": "dr", "road": "rd",
               "lane": "ln", "boulevard": "blvd", "court": "ct", "place": "pl"}
    return " ".join(aliases.get(w,w) for w in re.findall(r"[a-z0-9]+", line))


def _parse_date_score(sold_date: Optional[str]) -> float:
    if not sold_date:
        return 0.0
    for fmt in ("%Y-%m-%d", "%Y-%m", "%Y"):
        try:
            return datetime.strptime(sold_date.strip(), fmt).toordinal()
        except ValueError:
            continue
    return 0.0


def _format_documents(docs: list[PageDocument]) -> str:
    blocks: list[str] = []
    for idx, doc in enumerate(docs, start=1):
        blocks.append(f"[SOURCE {idx}]\nURL: {doc.url}\nTITLE: {doc.title}\nCONTENT:\n{doc.content}\n")
    return "\n".join(blocks)


def filter_and_rank_comps(
    raw_comps: list[RawComp],
    subject: SubjectProperty,
    valid_urls: set[str],
    max_comps: int = 8,
) -> list[Comp]:
    subject_norm = _normalize_address(subject.address)
    subject_sqft: Optional[float] = (
        float(subject.sqft.value)
        if isinstance(subject.sqft.value, (int, float)) and subject.sqft.value > 0
        else None
    )

    seen_addresses: set[str] = set()
    cleaned: list[Comp] = []

    for rc in sorted(raw_comps, key=lambda row: _parse_date_score(row.sold_date), reverse=True):
        if not rc.address or not rc.source_url:
            continue
        url = rc.source_url.strip()
        if url not in valid_urls or not url.startswith(("https://", "http://")):
            continue
        if rc.sqft is None or not math.isfinite(rc.sqft) or rc.sqft <= 0:
            continue
        if rc.price is None or not math.isfinite(rc.price) or rc.price <= 0:
            continue

        norm = _normalize_address(rc.address)
        if not norm or norm == subject_norm or norm in seen_addresses:
            continue

        price_val = round(float(rc.price), 2)
        sqft_val = float(rc.sqft)
        ppsf = round(price_val / sqft_val, 2)

        if price_val <= 0 or not math.isfinite(ppsf) or ppsf <= 0:
            continue
        seen_addresses.add(norm)
        outside = bool(subject_sqft and abs(sqft_val - subject_sqft) / subject_sqft > 0.20)
        cleaned.append(
            Comp(
                address=rc.address.strip(),
                price=Value.sourced(value=price_val, source_url=url),
                sold_date=rc.sold_date.strip() if rc.sold_date else None,
                sqft=sqft_val,
                beds=rc.beds,
                baths=rc.baths,
                price_per_sqft=ppsf,
                source_url=url,
                weak=outside,
                weak_reason="Living area differs by more than 20% from the subject." if outside else None,
            )
        )

    def sort_key(comp: Comp) -> tuple[int, float, float]:
        if subject_sqft:
            diff_ratio = abs(comp.sqft - subject_sqft) / subject_sqft
            within_20 = 0 if diff_ratio <= 0.20 else 1
        else:
            diff_ratio = 0.0
            within_20 = 0
        # Rank by: within 20% sqft first, then smallest sqft diff, then most recent sale
        return (within_20, round(diff_ratio, 3), -_parse_date_score(comp.sold_date))

    cleaned.sort(key=sort_key)
    return cleaned[:max_comps]


async def run_comps_step(subject: SubjectProperty) -> tuple[list[Comp], list[PageDocument]]:
    zip_code = _extract_zip(subject.address)
    street = _extract_street(subject.address)
    subject_sqft = (
        float(subject.sqft.value)
        if isinstance(subject.sqft.value, (int, float)) and subject.sqft.value > 0
        else None
    )

    location = f"Austin TX {zip_code}".strip() if zip_code else subject.address
    queries = [
        f"recently sold homes {location} sold price sqft".strip(),
        f"recently sold single family homes {location} 2025 2026 sold price".strip(),
        f"homes sold near {street} {location} beds baths sqft sold".strip(),
    ]

    search_lists = await asyncio.gather(
        *[
            tavily_search(
                query=q,
                search_depth="advanced",
                max_results=6,
                include_domains=COMP_DOMAINS,
            )
            for q in queries
        ],
        return_exceptions=True,
    )

    combined_results: list[dict] = []
    seen_urls: set[str] = set()
    for res in search_lists:
        if isinstance(res, Exception):
            continue
        for item in res:
            url = (item.get("url") or "").strip()
            if url and url not in seen_urls:
                seen_urls.add(url)
                combined_results.append(item)

    if not combined_results:
        return [], []

    top_urls = [r["url"] for r in combined_results if r.get("url")][:5]
    extracted = await tavily_extract(top_urls)
    docs = merge_search_and_extracts(combined_results, extracted, max_chars_per_doc=5000)

    user_prompt = (
        f"Subject Property (exclude this address from comps): {subject.address}\n\n"
        f"Extract ALL verified recently sold comparable homes from the source documents below. "
        f"Do NOT drop comps based on sqft or ZIP — extract every verified sold home with price, sqft, and source_url; our Python code will rank and filter them.\n\n"
        f"SOURCE DOCUMENTS:\n{_format_documents(docs)}"
    )

    parsed = await call_claude_json(
        system_prompt=COMPS_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_model=RawCompsResponse,
        max_tokens=4096,
    )

    valid_urls = {d.url for d in docs}
    comps = filter_and_rank_comps(parsed.comps, subject, valid_urls, max_comps=8)
    return comps, docs
