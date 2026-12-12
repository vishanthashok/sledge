from __future__ import annotations

import asyncio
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
7. Extract as many verified sold comps as appear in the documents (up to 15).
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
    return re.sub(r"[^a-z0-9]", "", addr.lower())


def _parse_date_score(sold_date: Optional[str]) -> float:
    if not sold_date:
        return 0.0
    for fmt in ("%Y-%m-%d", "%Y-%m", "%Y"):
        try:
            return datetime.strptime(sold_date.strip()[: len(fmt) + 2], fmt).timestamp()
        except ValueError:
            continue
    match = re.search(r"(20\d{2})", sold_date)
    if match:
        return float(int(match.group(1)) * 10000)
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

    for rc in raw_comps:
        if not rc.address or not rc.source_url:
            continue
        url = rc.source_url.strip()
        if valid_urls and url not in valid_urls:
            continue
        if rc.sqft is None or rc.sqft <= 0:
            continue
        if rc.price is None or rc.price <= 0:
            continue

        norm = _normalize_address(rc.address)
        if not norm or norm == subject_norm or norm in seen_addresses:
            continue
        seen_addresses.add(norm)

        price_val = round(float(rc.price), 2)
        sqft_val = float(rc.sqft)
        ppsf = round(price_val / sqft_val, 2)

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
                weak=False,
                weak_reason=None,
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

    sqft_hint = ""
    if subject_sqft:
        low = int(round(subject_sqft * 0.8))
        high = int(round(subject_sqft * 1.2))
        sqft_hint = f"{low} to {high} sqft"

    location = f"Austin TX {zip_code}".strip() if zip_code else subject.address
    queries = [
        f"recently sold homes {location} {sqft_hint} sold price sqft".strip(),
        f"homes sold last 12 months near {street} {location} sold price".strip(),
        f"recently sold houses {location} beds baths sqft sold".strip(),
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

    top_urls = [r["url"] for r in combined_results if r.get("url")][:6]
    extracted = await tavily_extract(top_urls)
    docs = merge_search_and_extracts(combined_results, extracted, max_chars_per_doc=4500)

    sqft_desc = f"{subject_sqft:g} sqft (target within 20%: {subject_sqft*0.8:.0f}-{subject_sqft*1.2:.0f} sqft)" if subject_sqft else "unknown sqft"
    user_prompt = (
        f"Subject Property: {subject.address}\n"
        f"Subject Sqft: {sqft_desc}\n\n"
        f"Extract all verified recently sold comparable homes from the source documents below.\n\n"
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
