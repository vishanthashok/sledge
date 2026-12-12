from __future__ import annotations

import json
from typing import Optional

from pydantic import BaseModel, Field

from config import JUDGE, PARSER
from pipeline.comps import _normalize_address
from pipeline.sales import sale_claim
from schemas import (
    AgentEvent,
    Comp,
    SubjectProperty,
    WarRoomAttack,
    WarRoomEvidence,
    WarRoomVerdict,
)
from war_room.agent_loop import build_cached_system, parse_agent_json, run_agent
from war_room.tools import WarRoomContext


class EvidenceScore(BaseModel):
    index: int
    score: int = Field(ge=0, le=3)
    drop: bool = False


class JudgeOutput(BaseModel):
    evidence_scores: list[EvidenceScore] = Field(default_factory=list)
    kept_comp_addresses: list[str] = Field(default_factory=list)
    win_probability_low: int = Field(ge=0, le=100)
    win_probability_high: int = Field(ge=0, le=100)
    reasoning: str = ""
    verifier_issues: list[str] = Field(default_factory=list)


JUDGE_SYSTEM = """You are the independent Appraisal Review Board Judge in the SLEDGE War Room.
You have the shared evidence bundle (subject property, all hunter + red-team evidence items, TCAD attacks and homeowner rebuttals, and source excerpts).

Your tasks:
1. Score EVERY evidence item by its 0-based `index` from 0 to 3 for relevance and sourcing quality (0 = irrelevant/unsupported, 1 = weak, 2 = solid, 3 = strong direct evidence). Set `drop: true` if an item is contradicted, irrelevant, or its quote is unsupported.
2. Decide which comparable sales survive scrutiny and list their exact addresses in `kept_comp_addresses`. Keep all defensible comps (ideally 4-8 if available; never invent addresses not in the candidate comps list).
3. Estimate realistic `win_probability_low` and `win_probability_high` (0-100 integers, low <= high) for a Travis County informal hearing / ARB protest, with concise `reasoning`.
4. List any remaining data-quality warnings in `verifier_issues`.

Return ONLY valid JSON matching:
{
  "evidence_scores": [{"index": 0, "score": 3, "drop": false}],
  "kept_comp_addresses": ["123 Example St, Austin, TX 78704"],
  "win_probability_low": 55,
  "win_probability_high": 75,
  "reasoning": "...",
  "verifier_issues": ["..."]
}
"""


def _norm_addr(addr: str) -> str:
    return _normalize_address(addr)


async def run_judge(
    subject: SubjectProperty,
    comps: list[Comp],
    evidence: list[WarRoomEvidence],
    attacks: list[WarRoomAttack],
    cached_bundle: str,
    ctx: WarRoomContext,
) -> tuple[list[Comp], list[WarRoomEvidence], WarRoomVerdict, list[str]]:
    indexed_evidence = [
        {"index": i, **ev.model_dump()} for i, ev in enumerate(evidence)
    ]
    comp_candidates = [
        {
            "address": c.address,
            "price": c.price.value,
            "sqft": c.sqft,
            "price_per_sqft": c.price_per_sqft,
            "sold_date": c.sold_date,
            "source_url": c.source_url,
        }
        for c in comps
    ]
    task = (
        f"Subject: {subject.address} (sqft={subject.sqft.value}, tcad_market_value={subject.tcad_market_value.value})\n\n"
        f"CANDIDATE COMPS:\n{json.dumps(comp_candidates, indent=2)}\n\n"
        f"INDEXED EVIDENCE ITEMS:\n{json.dumps(indexed_evidence, indent=2)}\n\n"
        f"ATTACKS & REBUTTALS:\n{json.dumps([a.model_dump() for a in attacks], indent=2)}\n\n"
        "Score all evidence items, select kept_comp_addresses, and return the verdict JSON."
    )

    system = build_cached_system(JUDGE_SYSTEM, cached_bundle)
    run_res = await run_agent(
        name="judge",
        model=JUDGE,
        system=system,
        tools=[],
        task=task,
        ctx=ctx,
        max_turns=1,
        max_tool_calls=0,
        max_tokens=10240,
        thinking_budget=6000,
    )

    judged = await parse_agent_json(
        run_res.text,
        JudgeOutput,
        fallback_model=PARSER,
        schema_hint='{"evidence_scores": [{"index": 0, "score": 2, "drop": false}], "kept_comp_addresses": [str], "win_probability_low": int, "win_probability_high": int, "reasoning": str, "verifier_issues": [str]}',
    )

    score_by_idx = {s.index: s for s in judged.evidence_scores}
    surviving_evidence: list[WarRoomEvidence] = []
    for i, ev in enumerate(evidence):
        # Always enforce programmatic quote verification
        if not ctx.verify_quote(ev.source_url, ev.quote):
            continue
        sc = score_by_idx.get(i)
        if sc is None or sc.drop or sc.score == 0:
            continue
        scored = ev.model_copy(update={"judge_score": sc.score})
        surviving_evidence.append(scored)

    kept_norms = {_norm_addr(a) for a in judged.kept_comp_addresses if a}
    # A kept address alone cannot override a dropped citation.
    supported = {(e.source_url, e.number, e.claim) for e in surviving_evidence if e.agent == "comps_hunter"}
    kept_comps = [
        c for c in comps if _norm_addr(c.address) in kept_norms
        and (c.source_url, c.price.value, sale_claim(c)) in supported
    ]
    issues = [i.strip() for i in judged.verifier_issues if i and i.strip()]
    rejected_claims = {sale_claim(c) for c in comps if c not in kept_comps}
    surviving_evidence = [e for e in surviving_evidence if e.claim not in rejected_claims]
    if not kept_comps:
        issues.append("No sales passed both address selection and citation review. No valuation was inferred.")

    low = min(judged.win_probability_low, judged.win_probability_high)
    high = max(judged.win_probability_low, judged.win_probability_high)
    verdict = WarRoomVerdict(
        kept_comp_addresses=[c.address for c in kept_comps],
        win_probability_low=low,
        win_probability_high=high,
        reasoning=judged.reasoning.strip(),
    )

    ctx.emit(
        AgentEvent(
            agent="judge",
            action="verdict",
            detail=f"Kept {len(kept_comps)}/{len(comps)} comps; win probability {low}-{high}%. {verdict.reasoning[:180]}",
            url=None,
        )
    )
    return kept_comps, surviving_evidence, verdict, issues
