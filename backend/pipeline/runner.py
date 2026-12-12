from __future__ import annotations

import logging
from typing import AsyncIterator

from pipeline.comps import run_comps_step
from pipeline.draft import run_draft_step
from pipeline.laws import LawCitation, fetch_texas_protest_laws
from pipeline.math_engine import compute_math
from pipeline.search import PageDocument
from pipeline.subject import run_subject_step
from pipeline.verify import run_verify_step
from schemas import (
    ErrorEvent,
    ProgressEvent,
    ResultEvent,
    SledgeRequest,
    SledgeResult,
    SourceItem,
    SubjectProperty,
    Comp,
)


def _collect_sources(
    subject: SubjectProperty,
    comps: list[Comp],
    docs: list[PageDocument],
) -> list[SourceItem]:
    title_by_url = {d.url: d.title for d in docs if d.url}
    ordered_urls: list[str] = []
    seen: set[str] = set()

    def add_url(url: str | None) -> None:
        if url and url.strip() and url.strip() not in seen:
            u = url.strip()
            seen.add(u)
            ordered_urls.append(u)

    for field_name in (
        "sqft",
        "year_built",
        "beds",
        "baths",
        "lot_size",
        "tcad_market_value",
        "tcad_appraised_value",
    ):
        add_url(getattr(subject, field_name).source_url)

    for comp in comps:
        add_url(comp.source_url)
        add_url(comp.price.source_url)

    # Also include any additional fetched docs up to a reasonable cap
    for doc in docs:
        if len(ordered_urls) >= 15:
            break
        add_url(doc.url)

    return [SourceItem(title=title_by_url.get(u, u), url=u) for u in ordered_urls]


async def run_live_pipeline(
    req: SledgeRequest,
) -> AsyncIterator[ProgressEvent | ResultEvent | ErrorEvent]:
    try:
        address = req.address.strip()
        if not address:
            yield ErrorEvent(message="Address is required.")
            return

        # Step 1: Subject
        yield ProgressEvent(
            step="subject",
            message=f"Searching TCAD and real estate portals for {address}...",
        )
        subject, subject_docs = await run_subject_step(address, notice=req.notice)

        # Step 2: Comps
        yield ProgressEvent(
            step="comps",
            message="Searching recent comparable sales within 20% sqft in the same area...",
        )
        comps, comp_docs = await run_comps_step(subject)

        # Step 3: Math
        yield ProgressEvent(
            step="math",
            message="Calculating median $/sqft, indicated value, and estimated annual savings...",
        )
        comps, analysis = compute_math(
            subject,
            comps,
            notice=req.notice,
            tax_rate_input=req.tax_rate,
        )

        # Step 4: Verify + Recompute Math
        yield ProgressEvent(
            step="verify",
            message="Verifying sourced figures against extracted pages and recomputing math...",
        )
        all_docs = subject_docs + comp_docs
        subject, comps, analysis, verifier_issues = await run_verify_step(
            subject,
            comps,
            analysis,
            all_docs,
            notice=req.notice,
            tax_rate_input=req.tax_rate,
        )

        # Step 5: Pull live Texas Tax Code & TCAD rules via Tavily, then Draft
        yield ProgressEvent(
            step="draft",
            message="Fetching live Texas Tax Code statutes & TCAD rules and drafting protest letter...",
        )
        law_citations, law_docs = await fetch_texas_protest_laws(
            homestead_cap_flag=analysis.homestead_cap_flag,
        )
        protest = await run_draft_step(
            subject,
            comps,
            analysis,
            verifier_issues,
            legal_authorities=law_citations,
        )

        sources = _collect_sources(subject, comps, all_docs + law_docs)
        # Ensure live statutory/TCAD law citations are always included in sources
        seen_src = {s.url for s in sources}
        for c in law_citations:
            if c.url not in seen_src:
                seen_src.add(c.url)
                sources.append(SourceItem(title=f"{c.section} — {c.title}", url=c.url))
        result = SledgeResult(
            subject=subject,
            comps=comps,
            analysis=analysis,
            verifier_issues=verifier_issues,
            protest=protest,
            sources=sources,
        )
        yield ResultEvent(data=result)
    except Exception as exc:
        logging.getLogger(__name__).warning("Case review failed: %s", type(exc).__name__)
        yield ErrorEvent(message="Case review failed. Check the address and retry.")


async def run_pipeline_full(req: SledgeRequest) -> SledgeResult:
    """Run the full pipeline and return the final SledgeResult (used by cache.py)."""
    final_result: SledgeResult | None = None
    async for event in run_live_pipeline(req):
        if isinstance(event, ErrorEvent):
            raise RuntimeError(event.message)
        if isinstance(event, ResultEvent):
            final_result = event.data
    if final_result is None:
        raise RuntimeError("Pipeline completed without emitting a result.")
    return final_result
