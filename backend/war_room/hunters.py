from __future__ import annotations

import asyncio
import logging
from typing import Optional, Union

from pydantic import BaseModel, Field

from config import HUNTER, PARSER
from pipeline.sales import sale_claim, sale_excerpt
from pipeline.comps import _normalize_address, RawComp, filter_and_rank_comps, run_comps_step
from schemas import AgentEvent, AgentName, Comp, SubjectProperty, ValueImpact, WarRoomEvidence
from war_room.agent_loop import parse_agent_json, run_agent
from war_room.tools import TAVILY_TOOL_SCHEMAS, WarRoomContext


class RawEvidenceItem(BaseModel):
    claim: str
    value_impact: ValueImpact
    number: Optional[Union[int, float, str]] = None
    source_url: str
    quote: str


class RawHunterComp(BaseModel):
    address: str
    price: Optional[float] = None
    sold_date: Optional[str] = None
    sqft: Optional[float] = None
    beds: Optional[float] = None
    baths: Optional[float] = None
    source_url: str
    quote: str


class CompsHunterOutput(BaseModel):
    comps: list[RawHunterComp] = Field(default_factory=list)
    evidence: list[RawEvidenceItem] = Field(default_factory=list)


class GenericHunterOutput(BaseModel):
    evidence: list[RawEvidenceItem] = Field(default_factory=list)


COMPS_HUNTER_SYSTEM = """You are comps_hunter in the SLEDGE Travis County property tax protest War Room.
Use web_search and extract_page to find 5-8 comparable sales (closed transactions only, never asking prices) within the last 12 months in the same ZIP or neighborhood and within ~20% sqft of the subject property.

STRICT GROUNDING RULES:
- NEVER invent a URL, number, address, or quote.
- Every item MUST include `source_url` (exact URL returned by your tool calls) and `quote` (<=25 words copied VERBATIM from the tool result text for that URL).
- Exclude the subject property itself from `comps`. Quote the street address, sold price and sale context together.
- When done researching, output ONLY valid JSON matching:
{
  "comps": [
    {"address": str, "price": number, "sold_date": str|null, "sqft": number, "beds": number|null, "baths": number|null, "source_url": str, "quote": str}
  ],
  "evidence": [
    {"claim": str, "value_impact": "lower"|"higher"|"neutral", "number": number|str|null, "source_url": str, "quote": str}
  ]
}
"""

DEFECTS_HUNTER_SYSTEM = """You are defects_hunter in the SLEDGE Travis County property tax protest War Room.
Use web_search, extract_page, and map_site to find verifiable value-lowering facts tied to this address, street, or immediate neighborhood:
- FEMA flood zone / creek proximity / flood risk
- Nearby highway, arterial road, rail, or active construction projects
- City of Austin building permits, code issues, or older-home age/condition signals

STRICT GROUNDING RULES:
- NEVER invent a URL, number, or quote.
- Every evidence item MUST include `source_url` (exact URL from your tool results) and `quote` (<=25 words copied VERBATIM from the tool result text for that URL).
- When done researching, output ONLY valid JSON matching:
{
  "evidence": [
    {"claim": str, "value_impact": "lower"|"higher"|"neutral", "number": number|str|null, "source_url": str, "quote": str}
  ]
}
"""

MARKET_HUNTER_SYSTEM = """You are market_hunter in the SLEDGE Travis County property tax protest War Room.
Use web_search and extract_page to find verifiable Austin and ZIP-level housing market price trends near January 1 of the tax year (median sale price YoY change, $/sqft trend, days on market, price drops, inventory).

STRICT GROUNDING RULES:
- NEVER invent a URL, number, or quote.
- Every evidence item MUST include `source_url` (exact URL from your tool results) and `quote` (<=25 words copied VERBATIM from the tool result text for that URL).
- When done researching, output ONLY valid JSON matching:
{
  "evidence": [
    {"claim": str, "value_impact": "lower"|"higher"|"neutral", "number": number|str|null, "source_url": str, "quote": str}
  ]
}
"""


def filter_verified_evidence(
    agent: AgentName,
    items: list[RawEvidenceItem],
    ctx: WarRoomContext,
) -> list[WarRoomEvidence]:
    verified: list[WarRoomEvidence] = []
    seen: set[tuple[str, str]] = set()
    for item in items:
        if not ctx.verify_quote(item.source_url, item.quote):
            continue
        key = (item.source_url.strip(), item.claim.strip().lower())
        if key in seen:
            continue
        seen.add(key)
        ev = WarRoomEvidence(
            agent=agent,
            claim=item.claim.strip(),
            value_impact=item.value_impact,
            number=item.number,
            source_url=item.source_url.strip(),
            quote=item.quote.strip(),
            judge_score=None,
        )
        verified.append(ev)
        ctx.emit(
            AgentEvent(
                agent=agent,
                action="found",
                detail=ev.claim[:240],
                url=ev.source_url,
            )
        )
    return verified


async def _run_comps_hunter(
    subject: SubjectProperty,
    brief: str,
    ctx: WarRoomContext,
) -> tuple[list[Comp], list[WarRoomEvidence]]:
    task = (
        f"Subject Property: {subject.address}\n"
        f"Subject Sqft: {subject.sqft.value}\n"
        f"Planner Brief: {brief}\n\n"
        "Use at most 3-4 search/extract turns to find 5-8 sold comparable homes with price, sqft, and sold_date, then immediately return strict JSON with `comps` and `evidence`."
    )
    run_res = await run_agent(
        name="comps_hunter",
        model=HUNTER,
        system=COMPS_HUNTER_SYSTEM,
        tools=TAVILY_TOOL_SCHEMAS,
        task=task,
        ctx=ctx,
        max_turns=7,
    )
    parsed = await parse_agent_json(
        run_res.text,
        CompsHunterOutput,
        fallback_model=PARSER,
        schema_hint='{"comps": [...], "evidence": [...]}',
    )

    verified_evidence = filter_verified_evidence("comps_hunter", parsed.evidence, ctx)

    # Filter comps by quote verification and rank using existing pure-Python filter_and_rank_comps
    raw_comps: list[RawComp] = []
    for rc in parsed.comps:
        if not ctx.verify_quote(rc.source_url, rc.quote):
            continue
        raw_comps.append(
            RawComp(
                address=rc.address,
                price=rc.price,
                sold_date=rc.sold_date,
                sqft=rc.sqft,
                beds=rc.beds,
                baths=rc.baths,
                source_url=rc.source_url,
            )
        )

    valid_urls = set(ctx.corpus.keys())
    ranked_comps = filter_and_rank_comps(raw_comps, subject, valid_urls, max_comps=8)

    return ranked_comps, verified_evidence


def _sale_evidence(comp: Comp, subject: SubjectProperty, ctx: WarRoomContext) -> WarRoomEvidence | None:
    quote = sale_excerpt(comp, ctx.corpus.get(comp.source_url, ""))
    if not quote:
        return None
    market, area = subject.tcad_market_value.value, subject.sqft.value
    impact: ValueImpact = "neutral"
    if isinstance(market, (float, int)) and isinstance(area, (float, int)) and market > 0 and area > 0:
        benchmark = round(market / area, 2)
        if comp.price_per_sqft != benchmark:
            impact = "lower" if comp.price_per_sqft < benchmark else "higher"
    return WarRoomEvidence(
        agent="comps_hunter", claim=sale_claim(comp),
        value_impact=impact, number=comp.price.value, source_url=comp.source_url, quote=quote,
    )


async def _run_generic_hunter(
    name: AgentName,
    system_prompt: str,
    subject: SubjectProperty,
    brief: str,
    ctx: WarRoomContext,
) -> list[WarRoomEvidence]:
    task = (
        f"Subject Property: {subject.address}\n"
        f"Subject Sqft: {subject.sqft.value}, Year Built: {subject.year_built.value}\n"
        f"Planner Brief: {brief}\n\n"
        "Research using your tools and return strict JSON with `evidence`."
    )
    run_res = await run_agent(
        name=name,
        model=HUNTER,
        system=system_prompt,
        tools=TAVILY_TOOL_SCHEMAS,
        task=task,
        ctx=ctx,
        max_turns=5,
    )
    parsed = await parse_agent_json(
        run_res.text,
        GenericHunterOutput,
        fallback_model=PARSER,
        schema_hint='{"evidence": [{"claim": str, "value_impact": "lower"|"higher"|"neutral", "number": null, "source_url": str, "quote": str}]}',
    )
    return filter_verified_evidence(name, parsed.evidence, ctx)


async def run_parallel_hunters(
    subject: SubjectProperty,
    comps_brief: str,
    defects_brief: str,
    market_brief: str,
    ctx: WarRoomContext,
) -> tuple[list[Comp], list[WarRoomEvidence]]:
    # Supplement thin sales results while the other two hunters are still working.
    results = await asyncio.gather(
        _collect_sales(subject, comps_brief, ctx),
        _run_generic_hunter("defects_hunter", DEFECTS_HUNTER_SYSTEM, subject, defects_brief, ctx),
        _run_generic_hunter("market_hunter", MARKET_HUNTER_SYSTEM, subject, market_brief, ctx),
        return_exceptions=True,
    )
    for result in results:
        if isinstance(result, asyncio.CancelledError):
            raise result
    if isinstance(results[0], BaseException):
        raise results[0]
    comps, evidence = results[0]
    for agent, result in zip(("defects_hunter", "market_hunter"), results[1:]):
        if isinstance(result, Exception):
            ctx.emit(AgentEvent(agent=agent, action="thinking", detail="Search unavailable. No findings added."))
        else:
            evidence.extend(result)
    return comps, evidence


async def _collect_sales(
    subject: SubjectProperty, brief: str, ctx: WarRoomContext,
) -> tuple[list[Comp], list[WarRoomEvidence]]:
    try:
        comps, evidence = await _run_comps_hunter(subject, brief, ctx)
    except Exception as exc:
        logging.getLogger(__name__).warning("Sales hunter failed: %s", type(exc).__name__)
        comps, evidence = [], []

    seen: set[str] = set()
    supported: list[Comp] = []

    def include(candidates: list[Comp]) -> None:
        for comp in candidates:
            key = _normalize_address(comp.address)
            if key in seen or len(supported) >= 8:
                continue
            item = _sale_evidence(comp, subject, ctx)
            if item is None:
                continue
            seen.add(key)
            supported.append(comp)
            evidence.append(item)
            ctx.emit(AgentEvent(agent="comps_hunter", action="found",
                                detail=item.claim, url=item.source_url))

    include(comps)
    if sum(not c.weak for c in supported) < 3:
        ctx.emit(AgentEvent(agent="comps_hunter", action="thinking",
                            detail="Checking additional sold listings for matching price excerpts."))
        try:
            extra, docs = await run_comps_step(subject)
        except Exception as exc:
            logging.getLogger(__name__).warning("Supplemental comps unavailable: %s", type(exc).__name__)
            ctx.emit(AgentEvent(agent="comps_hunter", action="thinking",
                                detail="Supplemental search unavailable. Keeping supported sales only."))
        else:
            for doc in docs:
                ctx.record_source(doc.url, doc.content, title=doc.title, counted_page=True)
            include(extra)

    return supported, evidence
