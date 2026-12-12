from __future__ import annotations

import json
import re
from typing import Optional

from pydantic import BaseModel, Field

from pipeline.llm import call_claude_json
from pipeline.math_engine import compute_math
from pipeline.search import PageDocument
from schemas import Analysis, Comp, NoticeInput, SubjectProperty, Value

VALID_SUBJECT_FIELDS = {
    "sqft",
    "year_built",
    "beds",
    "baths",
    "lot_size",
    "tcad_market_value",
    "tcad_appraised_value",
}


class WeakCompFlag(BaseModel):
    address: str
    weak_reason: str


class VerifyOutput(BaseModel):
    null_subject_fields: list[str] = Field(default_factory=list)
    null_comp_price_addresses: list[str] = Field(default_factory=list)
    weak_comps: list[WeakCompFlag] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


VERIFY_SYSTEM_PROMPT = """You are a strict real estate data verifier for Travis County property tax protests.
You receive:
1. A JSON summary of the extracted subject property, comparable sales, and preliminary analysis.
2. The raw source documents (URL + content) that those values were extracted from.

Your job:
1. Check every field tagged "SOURCED" in subject and every comp's "price" against the exact content of its cited source_url.
   - If a SOURCED number does NOT appear in its cited source document, add the subject field name to `null_subject_fields` or the comp address to `null_comp_price_addresses`, and explain it in `issues`.
   - NEVER flag USER_PROVIDED, CALCULATED, ASSUMED, or NOT_FOUND fields for nulling.
2. Identify weak comps and add them to `weak_comps` with a concise `weak_reason`:
   - Sale older than 12 months (if sold_date is known)
   - Sqft differs by more than 20% from subject sqft
   - Price appears to be an active list price or estimate rather than a closed sale
   - Obviously different property type (e.g., commercial, land-only, duplex vs single-family)
3. List ONLY actual discrepancies, nulled fields, or data-quality warnings in `issues` (keep each to one short sentence; empty list if no issues).

Return ONLY valid JSON matching:
{
  "null_subject_fields": ["sqft"],
  "null_comp_price_addresses": ["123 Example St, Austin, TX 78704"],
  "weak_comps": [{"address": "456 Example St, Austin, TX 78704", "weak_reason": "..."}],
  "issues": ["..."]
}
"""


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _build_cited_docs_text(
    subject: SubjectProperty,
    comps: list[Comp],
    docs: list[PageDocument],
) -> str:
    cited_urls: set[str] = set()
    for field_name in VALID_SUBJECT_FIELDS:
        val: Value = getattr(subject, field_name)
        if val.source_url:
            cited_urls.add(val.source_url)
    for comp in comps:
        if comp.source_url:
            cited_urls.add(comp.source_url)
        if comp.price.source_url:
            cited_urls.add(comp.price.source_url)

    by_url = {d.url: d for d in docs}
    selected = [by_url[u] for u in cited_urls if u in by_url]
    if not selected:
        selected = docs[:6]

    blocks: list[str] = []
    for idx, doc in enumerate(selected, start=1):
        blocks.append(
            f"[SOURCE {idx}]\nURL: {doc.url}\nTITLE: {doc.title}\nCONTENT:\n{doc.content[:2500]}\n"
        )
    return "\n".join(blocks)


async def run_verify_step(
    subject: SubjectProperty,
    comps: list[Comp],
    analysis: Analysis,
    docs: list[PageDocument],
    notice: Optional[NoticeInput] = None,
    tax_rate_input: Optional[float] = None,
) -> tuple[SubjectProperty, list[Comp], Analysis, list[str]]:
    if not docs:
        return subject, comps, analysis, ["No web source documents were available to verify."]

    payload = {
        "subject": subject.model_dump(),
        "comps": [c.model_dump() for c in comps],
        "analysis": analysis.model_dump(),
    }

    user_prompt = (
        f"EXTRACTED RESULT JSON:\n{json.dumps(payload, indent=2)}\n\n"
        f"RAW SOURCE EXTRACTS:\n{_build_cited_docs_text(subject, comps, docs)}"
    )

    verification = await call_claude_json(
        system_prompt=VERIFY_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_model=VerifyOutput,
        max_tokens=2048,
    )

    updated_subject = subject.model_copy(deep=True)
    for field_name in verification.null_subject_fields:
        if field_name in VALID_SUBJECT_FIELDS:
            val: Value = getattr(updated_subject, field_name)
            if val.tag == "SOURCED":
                setattr(
                    updated_subject,
                    field_name,
                    Value.not_found("Nulled by verifier: value not confirmed in cited source"),
                )

    null_comp_norms = {_norm(a) for a in verification.null_comp_price_addresses if a}
    weak_by_norm = {_norm(w.address): w.weak_reason for w in verification.weak_comps if w.address}

    updated_comps: list[Comp] = []
    for comp in comps:
        c = comp.model_copy(deep=True)
        c_norm = _norm(c.address)
        if c_norm in null_comp_norms and c.price.tag == "SOURCED":
            c.price = Value.not_found("Nulled by verifier: sale price not confirmed in cited source")
            c.weak = True
            c.weak_reason = c.weak_reason or "Sale price could not be verified in cited source"
        if c_norm in weak_by_norm:
            c.weak = True
            c.weak_reason = weak_by_norm[c_norm]
        updated_comps.append(c)

    # Recompute all math deterministically after verification
    recomputed_comps, recomputed_analysis = compute_math(
        updated_subject,
        updated_comps,
        notice=notice,
        tax_rate_input=tax_rate_input,
    )

    issues = [issue.strip() for issue in verification.issues if issue and issue.strip()]
    return updated_subject, recomputed_comps, recomputed_analysis, issues
