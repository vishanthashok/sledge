from __future__ import annotations

from typing import Optional

from pipeline.llm import call_claude_json
from pipeline.search import PageDocument, merge_search_and_extracts, tavily_extract, tavily_search
from schemas import NoticeInput, SubjectProperty, Value

SUBJECT_DOMAINS = ["traviscad.org", "redfin.com", "zillow.com", "realtor.com"]

SUBJECT_SYSTEM_PROMPT = """You extract Travis County, Texas residential property attributes from web search snippets and extracted pages.
RULES:
1. Return ONLY valid JSON matching the exact schema. No markdown fences or extra text.
2. NEVER invent, estimate, or guess any number or URL.
3. Every numeric/string field is a Value object:
   {"value": number|string|null, "tag": "SOURCED"|"NOT_FOUND", "source_url": string|null, "formula": null, "note": string|null}
4. Only use tag "SOURCED" when the exact value is explicitly stated in the provided text for that specific property, and set source_url to the exact URL of the source document where it appeared.
5. If a field is missing or ambiguous, set value=null, tag="NOT_FOUND", source_url=null.
6. For numeric fields (sqft, year_built, beds, baths, tcad_market_value, tcad_appraised_value), value MUST be a plain JSON number (no commas, no dollar signs) or null.
7. Prefer traviscad.org for tcad_market_value, tcad_appraised_value, sqft, year_built, and lot_size when available.
"""


def _format_documents(docs: list[PageDocument]) -> str:
    blocks: list[str] = []
    for idx, doc in enumerate(docs, start=1):
        blocks.append(f"[SOURCE {idx}]\nURL: {doc.url}\nTITLE: {doc.title}\nCONTENT:\n{doc.content}\n")
    return "\n".join(blocks)


def _sanitize_subject_values(subject: SubjectProperty, valid_urls: set[str]) -> SubjectProperty:
    for field_name in (
        "sqft",
        "year_built",
        "beds",
        "baths",
        "lot_size",
        "tcad_market_value",
        "tcad_appraised_value",
    ):
        val: Value = getattr(subject, field_name)
        if val.value is None:
            setattr(subject, field_name, Value.not_found(val.note))
            continue
        if val.tag == "SOURCED":
            if not val.source_url or (valid_urls and val.source_url not in valid_urls):
                setattr(
                    subject,
                    field_name,
                    Value.not_found("Dropped unverified source_url during subject extraction"),
                )
    return subject


def apply_notice_overrides(subject: SubjectProperty, notice: Optional[NoticeInput]) -> SubjectProperty:
    if notice is None:
        return subject

    if notice.sqft is not None:
        subject.sqft = Value.user_provided(notice.sqft, note="From user appraisal notice")
    if notice.year_built is not None:
        subject.year_built = Value.user_provided(notice.year_built, note="From user appraisal notice")
    if notice.beds is not None:
        subject.beds = Value.user_provided(notice.beds, note="From user appraisal notice")
    if notice.baths is not None:
        subject.baths = Value.user_provided(notice.baths, note="From user appraisal notice")
    if notice.proposed_market_value is not None:
        subject.tcad_market_value = Value.user_provided(
            notice.proposed_market_value, note="Proposed market value from user appraisal notice"
        )
    if notice.proposed_appraised_value is not None:
        subject.tcad_appraised_value = Value.user_provided(
            notice.proposed_appraised_value, note="Proposed appraised value from user appraisal notice"
        )
    return subject


async def run_subject_step(
    address: str,
    notice: Optional[NoticeInput] = None,
) -> tuple[SubjectProperty, list[PageDocument]]:
    clean_address = address.strip()
    search_results = await tavily_search(
        query=f"{clean_address} property details sqft beds baths market value appraisal",
        search_depth="advanced",
        max_results=8,
        include_domains=SUBJECT_DOMAINS,
    )

    top_urls = [r["url"] for r in search_results if r.get("url")][:5]
    extracted = await tavily_extract(top_urls)
    docs = merge_search_and_extracts(search_results, extracted, max_chars_per_doc=5000)

    if not docs:
        subject = SubjectProperty(address=clean_address)
        subject = apply_notice_overrides(subject, notice)
        return subject, []

    user_prompt = (
        f"Target Property Address: {clean_address}\n\n"
        f"Extract the JSON object matching this schema:\n"
        f"{{\n"
        f'  "address": "{clean_address}",\n'
        f'  "sqft": Value,\n'
        f'  "year_built": Value,\n'
        f'  "beds": Value,\n'
        f'  "baths": Value,\n'
        f'  "lot_size": Value,\n'
        f'  "tcad_market_value": Value,\n'
        f'  "tcad_appraised_value": Value\n'
        f"}}\n\n"
        f"SOURCE DOCUMENTS:\n{_format_documents(docs)}"
    )

    subject = await call_claude_json(
        system_prompt=SUBJECT_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_model=SubjectProperty,
        max_tokens=2048,
    )
    subject.address = clean_address
    valid_urls = {d.url for d in docs}
    subject = _sanitize_subject_values(subject, valid_urls)
    subject = apply_notice_overrides(subject, notice)
    return subject, docs
