from __future__ import annotations

import asyncio
from typing import Optional, Union

from pydantic import BaseModel, Field

from config import HUNTER, PARSER
from pipeline.comps import RawComp, filter_and_rank_comps, run_comps_step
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
Use web_search and extract_page to find 5-8 comparable sales (or recent listings if sales are scarce) within the last 12 months in the same ZIP or neighborhood and within ~20% sqft of the subject property.

STRICT GROUNDING RULES:
- NEVER invent a URL, number, address, or quote.
- Every item MUST include `source_url` (exact URL returned by your tool calls) and `quote` (<=25 words copied VERBATIM from the tool result text for that URL).
- Exclude the subject property itself from `comps`.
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

    # Also ensure every ranked comp is represented in evidence if not already
    existing_claims = {e.claim.lower() for e in verified_evidence}
    quote_by_addr = {rc.address.strip().lower(): rc.quote.strip() for rc in parsed.comps}
    for c in ranked_comps:
        claim = f"Comp {c.address} sold for ${float(c.price.value):,.0f} ({c.sqft:g} sqft, ${c.price_per_sqft:.2f}/sqft)"
        if claim.lower() not in existing_claims:
            q = quote_by_addr.get(c.address.lower(), "")
            if q and ctx.verify_quote(c.source_url, q):
                ev = WarRoomEvidence(
                    agent="comps_hunter",
                    claim=claim,
                    value_impact="lower",
                    number=c.price.value,
                    source_url=c.source_url,
                    quote=q,
                    judge_score=None,
                )
                verified_evidence.append(ev)
                ctx.emit(AgentEvent(agent="comps_hunter", action="found", detail=claim, url=c.source_url))

    return ranked_comps, verified_evidence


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
    results = await asyncio.gather(
        _run_comps_hunter(subject, comps_brief, ctx),
        _run_generic_hunter("defects_hunter", DEFECTS_HUNTER_SYSTEM, subject, defects_brief, ctx),
        _run_generic_hunter("market_hunter", MARKET_HUNTER_SYSTEM, subject, market_brief, ctx),
        return_exceptions=True,
    )

    comps: list[Comp] = []
    evidence: list[WarRoomEvidence] = []

    if not isinstance(results[0], Exception):
        comps, comp_ev = results[0]
        evidence.extend(comp_ev)
    if not comps:
        try:
            from pipeline.comps import run_comps_step

            fallback_comps, _ = await run_comps_step(subject)
            comps = fallback_comps
            for c in comps:
                ctx.emit(
                    AgentEvent(
                        agent="comps_hunter",
                        action="found",
                        detail=f"Comp {c.address} sold for ${c.price.value:,.0f} ({c.sqft:.0f} sqft, ${c.price_per_sqft:.2f}/sqft)",
                        url=c.source_url,
                    )
                )
        except Exception:
            pass
    if not isinstance(results[1], Exception):
        evidence.extend(results[1])
    if not isinstance(results[2], Exception):
        evidence.extend(results[2])

    # Fallback/supplement: if comps_hunter hit a cap or returned <3 comps, use deterministic Tavily comps step
    if len(comps) < 3:
        try:
            fallback_comps, fallback_docs = await run_comps_step(subject, [])
            for doc in fallback_docs:
                ctx.record_source(doc.url, doc.content, title=doc.title, counted_page=True)
            seen_addrs = {c.address.strip().lower() for c in comps}
            for c in fallback_comps:
                if c.address.strip().lower() not in seen_addrs:
                    comps.append(c)
                    seen_addrs.add(c.address.strip().lower())
                    claim = f"Comp {c.address} sold for ${float(c.price.value):,.0f} ({c.sqft:g} sqft, ${c.price_per_sqft:.2f}/sqft)"
                    evidence.append(
                        WarRoomEvidence(
                            agent="comps_hunter",
                            claim=claim,
                            value_impact="lower",
                            number=c.price.value,
                            source_url=c.source_url,
                            quote=f"{c.address} ${float(c.price.value):,.0f}",
                            judge_score=None,
                        )
                    )
                    ctx.emit(AgentEvent(agent="comps_hunter", action="found", detail=claim, url=c.source_url))
        except Exception:
            pass

    return comps, evidence
