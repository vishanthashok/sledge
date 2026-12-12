from __future__ import annotations

import asyncio
import json
import time
from typing import AsyncIterator

import anthropic

from config import API_TIMEOUT_SECONDS, MODEL, PARSER, get_anthropic_api_key
from pipeline.draft import DRAFT_SYSTEM_PROMPT
from pipeline.laws import LawCitation, fetch_texas_protest_laws
from pipeline.math_engine import compute_math
from pipeline.runner import run_live_pipeline
from pipeline.subject import run_subject_step
from schemas import (
    AgentEvent,
    Analysis,
    Comp,
    ErrorEvent,
    ProgressEvent,
    ProtestDraft,
    ResultEvent,
    SledgeRequest,
    SledgeResult,
    SubjectProperty,
    WarRoomAttack,
    WarRoomEvidence,
    WarRoomResult,
    WarRoomStats,
    WarRoomVerdict,
)
from war_room.agent_loop import build_cached_system, extract_json_text, parse_agent_json
from war_room.hunters import run_parallel_hunters
from war_room.judge import run_judge
from war_room.planner import run_planner
from war_room.redteam import run_rebuttal, run_redteam
from war_room.tools import WarRoomContext

_SENTINEL = object()

WAR_ROOM_DRAFT_ADDENDUM = (
    "\n8. In addition to comparable sales, cite relevant verified defects/condition evidence "
    "(e.g., FEMA flood zone, arterial/construction impact, permits) and Austin/ZIP market trend "
    "evidence from the cached War Room evidence bundle where applicable — using ONLY verified "
    "numbers, quotes, and URLs present in the bundle."
)


def build_shared_evidence_bundle(
    subject: SubjectProperty,
    comps: list[Comp],
    evidence: list[WarRoomEvidence],
    ctx: WarRoomContext,
) -> str:
    """Build the shared evidence bundle placed in an ephemeral cached system block."""
    cited_urls: list[str] = []
    seen: set[str] = set()
    for c in comps:
        if c.source_url and c.source_url not in seen:
            seen.add(c.source_url)
            cited_urls.append(c.source_url)
    for ev in evidence:
        if ev.source_url and ev.source_url not in seen:
            seen.add(ev.source_url)
            cited_urls.append(ev.source_url)

    excerpts: list[dict[str, str]] = []
    for u in cited_urls[:12]:
        text = ctx.corpus.get(u, "")
        if text:
            excerpts.append({"url": u, "title": ctx.titles.get(u, u), "excerpt": text[:1800]})

    bundle = {
        "subject": subject.model_dump(),
        "candidate_comps": [c.model_dump() for c in comps],
        "evidence": [e.model_dump() for e in evidence],
        "source_excerpts": excerpts,
    }
    return "SHARED WAR ROOM EVIDENCE BUNDLE:\n" + json.dumps(bundle, indent=2)


async def _run_war_room_draft(
    subject: SubjectProperty,
    comps: list[Comp],
    analysis: Analysis,
    verifier_issues: list[str],
    evidence: list[WarRoomEvidence],
    attacks: list[WarRoomAttack],
    verdict: WarRoomVerdict,
    cached_bundle: str,
    legal_authorities: list[LawCitation] | None = None,
) -> ProtestDraft:
    system = build_cached_system(DRAFT_SYSTEM_PROMPT + WAR_ROOM_DRAFT_ADDENDUM, cached_bundle)
    payload = {
        "subject": subject.model_dump(),
        "comps": [c.model_dump() for c in comps],
        "analysis": analysis.model_dump(),
        "verifier_issues": verifier_issues,
        "legal_authorities": [c.model_dump() for c in (legal_authorities or [])],
        "war_room_evidence": [e.model_dump() for e in evidence],
        "war_room_attacks": [a.model_dump() for a in attacks],
        "war_room_verdict": verdict.model_dump(),
    }
    user_prompt = (
        "Draft the Travis County property tax protest JSON using ONLY the verified data below "
        "and the cached War Room evidence bundle (incorporating verified comps, property defects, "
        "and market trends).\n\n"
        f"VERIFIED DATA JSON:\n{json.dumps(payload, indent=2)}"
    )

    def _call_sync() -> str:
        client = anthropic.Anthropic(api_key=get_anthropic_api_key(), timeout=API_TIMEOUT_SECONDS + 15.0)
        resp = client.messages.create(
            model=MODEL,
            max_tokens=6144,
            system=system,
            messages=[{"role": "user", "content": user_prompt}],
        )
        return "\n".join(b.text for b in resp.content if getattr(b, "type", None) == "text").strip()

    raw = await asyncio.wait_for(asyncio.to_thread(_call_sync), timeout=API_TIMEOUT_SECONDS + 20.0)
    return await parse_agent_json(
        raw,
        ProtestDraft,
        fallback_model=PARSER,
        schema_hint='{"summary": str, "grounds": str, "talking_points": [str], "how_to_file": str, "full_text_markdown": str}',
    )


async def _execute_war_room(req: SledgeRequest, ctx: WarRoomContext) -> SledgeResult:
    started = time.monotonic()
    address = req.address.strip()
    if not address:
        raise ValueError("Address is required.")

    # Step 0: Subject lookup (reuses existing subject step + notice overrides)
    ctx.emit(
        ProgressEvent(
            step="subject",
            message=f"War Room: looking up subject property records for {address}...",
        )
    )
    subject, subject_docs = await run_subject_step(address, notice=req.notice)
    for doc in subject_docs:
        ctx.record_source(doc.url, doc.content, title=doc.title, counted_page=True)

    # Step 1: Plan (Opus + extended thinking)
    plan = await run_planner(subject, req.notice, ctx)

    # Step 2: Parallel Hunt (3 Sonnet hunters)
    ctx.emit(
        ProgressEvent(
            step="comps",
            message="War Room: deploying comps, defects, and market hunters in parallel...",
        )
    )
    comps, evidence = await run_parallel_hunters(
        subject,
        plan.comps_brief,
        plan.defects_brief,
        plan.market_brief,
        ctx,
    )

    # Shared cached evidence bundle for redteam, rebuttal, judge, draft
    shared_bundle = build_shared_evidence_bundle(subject, comps, evidence, ctx)

    # Step 3: Red Team (TCAD Appraiser)
    redteam_evidence, attacks = await run_redteam(subject, shared_bundle, ctx)
    evidence.extend(redteam_evidence)

    # Step 4: Rebuttal (comps_hunter, 1 round, max 4 tool calls)
    attacks, rebuttal_evidence = await run_rebuttal(subject, attacks, shared_bundle, ctx)
    evidence.extend(rebuttal_evidence)

    # Refresh cached bundle with redteam + rebuttal findings for judge & draft
    full_bundle = build_shared_evidence_bundle(subject, comps, evidence, ctx)

    # Step 5: Judge (Opus + extended thinking)
    ctx.emit(
        ProgressEvent(
            step="verify",
            message="War Room: Opus judge scoring evidence and selecting surviving comps...",
        )
    )
    kept_comps, scored_evidence, verdict, verifier_issues = await run_judge(
        subject,
        comps,
        evidence,
        attacks,
        full_bundle,
        ctx,
    )

    # Step 6: Pure-Python Math using ONLY judge-kept comps
    ctx.emit(
        ProgressEvent(
            step="math",
            message="Computing median $/sqft, indicated value, and estimated savings from judge-kept comps...",
        )
    )
    final_comps, analysis = compute_math(
        subject,
        kept_comps,
        notice=req.notice,
        tax_rate_input=req.tax_rate,
    )

    # Step 7: Fetch live Texas Tax Code & TCAD rules via Tavily, then draft protest letter
    ctx.emit(
        ProgressEvent(
            step="draft",
            message="Fetching live Texas Tax Code statutes & TCAD rules and drafting War Room protest letter...",
        )
    )
    law_citations, law_docs = await fetch_texas_protest_laws(
        homestead_cap_flag=analysis.homestead_cap_flag,
    )
    for doc in law_docs:
        ctx.record_source(doc.url, doc.content, title=doc.title, counted_page=True)
    protest = await _run_war_room_draft(
        subject,
        final_comps,
        analysis,
        verifier_issues,
        scored_evidence,
        attacks,
        verdict,
        full_bundle,
        legal_authorities=law_citations,
    )

    cited_urls: list[str] = []
    for field_name in (
        "sqft",
        "year_built",
        "beds",
        "baths",
        "lot_size",
        "tcad_market_value",
        "tcad_appraised_value",
    ):
        u = getattr(subject, field_name).source_url
        if u:
            cited_urls.append(u)
    for c in final_comps:
        cited_urls.append(c.source_url)
    for ev in scored_evidence:
        cited_urls.append(ev.source_url)
    for atk in attacks:
        if atk.source_url:
            cited_urls.append(atk.source_url)
    for c in law_citations:
        cited_urls.append(c.url)

    sources = ctx.build_sources(cited_urls)
    elapsed = round(time.monotonic() - started, 2)
    stats = WarRoomStats(
        tool_calls=ctx.total_tool_calls,
        pages_read=len(ctx.pages_read_urls),
        agents=len(ctx.agents_run),
        seconds=elapsed,
    )
    war_room_result = WarRoomResult(
        plan=plan.plan_summary,
        evidence=scored_evidence,
        attacks=attacks,
        verdict=verdict,
        stats=stats,
    )
    return SledgeResult(
        subject=subject,
        comps=final_comps,
        analysis=analysis,
        verifier_issues=verifier_issues,
        protest=protest,
        sources=sources,
        war_room=war_room_result,
    )


async def run_war_room_pipeline(
    req: SledgeRequest,
) -> AsyncIterator[ProgressEvent | AgentEvent | ResultEvent | ErrorEvent]:
    """Stream War Room events live; automatically fall back to linear pipeline on any failure."""
    queue: asyncio.Queue = asyncio.Queue()
    ctx = WarRoomContext(event_queue=queue)
    error_holder: list[Exception] = []
    result_holder: list[SledgeResult] = []

    async def _worker() -> None:
        try:
            res = await _execute_war_room(req, ctx)
            result_holder.append(res)
        except Exception as exc:
            error_holder.append(exc)
        finally:
            await queue.put(_SENTINEL)

    task = asyncio.create_task(_worker())
    try:
        while True:
            item = await queue.get()
            if item is _SENTINEL:
                break
            yield item
    finally:
        if not task.done():
            task.cancel()

    if result_holder:
        yield ResultEvent(data=result_holder[0])
        return

    # Automatic fallback to untouched linear pipeline with an error-type progress note
    err_msg = str(error_holder[0]) if error_holder else "Unknown War Room error"
    yield ProgressEvent(
        step="subject",
        message=f"War Room error ({err_msg}); falling back to linear pipeline...",
    )
    async for event in run_live_pipeline(req):
        yield event
