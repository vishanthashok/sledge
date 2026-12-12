from __future__ import annotations

import json
from typing import Optional

from pydantic import BaseModel, Field

from config import HUNTER, PARSER
from schemas import AgentEvent, SubjectProperty, WarRoomAttack, WarRoomEvidence
from war_room.agent_loop import build_cached_system, parse_agent_json, run_agent
from war_room.hunters import RawEvidenceItem, filter_verified_evidence
from war_room.tools import TAVILY_TOOL_SCHEMAS, WarRoomContext


class RawAttack(BaseModel):
    target_claim: str
    attack: str
    source_url: Optional[str] = None


class RedTeamOutput(BaseModel):
    evidence: list[RawEvidenceItem] = Field(default_factory=list)
    attacks: list[RawAttack] = Field(default_factory=list)


class RawRebuttal(BaseModel):
    target_claim: str
    rebuttal: str
    conceded: bool = False


class RebuttalOutput(BaseModel):
    rebuttals: list[RawRebuttal] = Field(default_factory=list)
    evidence: list[RawEvidenceItem] = Field(default_factory=list)


REDTEAM_SYSTEM = """You are a TCAD appraiser defending the proposed value. Find evidence the home is worth MORE: higher comps, upgrades, hot-market data. Use tools. Also attack the weakest items in the homeowner's evidence.

STRICT GROUNDING RULES:
- NEVER invent a URL, number, or quote.
- Every evidence item MUST include `source_url` (exact URL from your tool calls or the shared evidence bundle) and `quote` (<=25 words copied VERBATIM from that source).
- Produce 2-4 sharp, specific attacks on the weakest items in the homeowner's evidence.
- Output ONLY valid JSON matching:
{
  "evidence": [
    {"claim": str, "value_impact": "higher"|"lower"|"neutral", "number": number|str|null, "source_url": str, "quote": str}
  ],
  "attacks": [
    {"target_claim": str, "attack": str, "source_url": str|null}
  ]
}
"""

REBUTTAL_SYSTEM = """You are comps_hunter in the SLEDGE War Room responding to the TCAD appraiser's attacks.
You have ONE round (max 4 tool calls) to answer each attack with grounded evidence or concede it honestly if the TCAD appraiser is right.

STRICT GROUNDING RULES:
- NEVER invent a URL, number, or quote.
- Any new evidence item MUST include `source_url` from your tool results and a verbatim `quote` (<=25 words).
- Answer EVERY attack listed in the task.
- Output ONLY valid JSON matching:
{
  "rebuttals": [
    {"target_claim": str, "rebuttal": str, "conceded": boolean}
  ],
  "evidence": [
    {"claim": str, "value_impact": "lower"|"higher"|"neutral", "number": number|str|null, "source_url": str, "quote": str}
  ]
}
"""


async def run_redteam(
    subject: SubjectProperty,
    cached_bundle: str,
    ctx: WarRoomContext,
) -> tuple[list[WarRoomEvidence], list[WarRoomAttack]]:
    system = build_cached_system(REDTEAM_SYSTEM, cached_bundle)
    task = (
        f"Defend TCAD's proposed value for {subject.address}.\n"
        "Use Tavily tools to find higher-value comps, upgrades, or strong market signals, "
        "and attack the weakest claims in the homeowner's evidence bundle. Return strict JSON."
    )
    run_res = await run_agent(
        name="redteam",
        model=HUNTER,
        system=system,
        tools=TAVILY_TOOL_SCHEMAS,
        task=task,
        ctx=ctx,
        max_turns=4,
        max_tool_calls=6,
    )
    parsed = await parse_agent_json(
        run_res.text,
        RedTeamOutput,
        fallback_model=PARSER,
        schema_hint='{"evidence": [...], "attacks": [{"target_claim": str, "attack": str, "source_url": str|null}]}',
    )

    verified_evidence = filter_verified_evidence("redteam", parsed.evidence, ctx)
    attacks: list[WarRoomAttack] = []
    for atk in parsed.attacks:
        src_url = atk.source_url.strip() if atk.source_url and atk.source_url.strip() in ctx.corpus else None
        item = WarRoomAttack(
            target_claim=atk.target_claim.strip(),
            attack=atk.attack.strip(),
            source_url=src_url,
            rebuttal=None,
            conceded=False,
        )
        attacks.append(item)
        ctx.emit(
            AgentEvent(
                agent="redteam",
                action="attack",
                detail=f"{item.target_claim[:80]}: {item.attack[:160]}",
                url=src_url,
            )
        )
    return verified_evidence, attacks


async def run_rebuttal(
    subject: SubjectProperty,
    attacks: list[WarRoomAttack],
    cached_bundle: str,
    ctx: WarRoomContext,
) -> tuple[list[WarRoomAttack], list[WarRoomEvidence]]:
    if not attacks:
        return [], []

    system = build_cached_system(REBUTTAL_SYSTEM, cached_bundle)
    task = (
        f"Subject Property: {subject.address}\n\n"
        f"TCAD RED-TEAM ATTACKS TO ADDRESS:\n{json.dumps([a.model_dump() for a in attacks], indent=2)}\n\n"
        "Respond to every attack with grounded evidence or concede it. Max 4 tool calls. Return strict JSON."
    )
    run_res = await run_agent(
        name="comps_hunter",
        model=HUNTER,
        system=system,
        tools=TAVILY_TOOL_SCHEMAS,
        task=task,
        ctx=ctx,
        max_turns=3,
        max_tool_calls=4,
    )
    parsed = await parse_agent_json(
        run_res.text,
        RebuttalOutput,
        fallback_model=PARSER,
        schema_hint='{"rebuttals": [{"target_claim": str, "rebuttal": str, "conceded": bool}], "evidence": [...]}',
    )

    new_evidence = filter_verified_evidence("comps_hunter", parsed.evidence, ctx)
    rebuttal_by_target = {r.target_claim.strip().lower(): r for r in parsed.rebuttals}

    updated_attacks: list[WarRoomAttack] = []
    for idx, atk in enumerate(attacks):
        matched = rebuttal_by_target.get(atk.target_claim.strip().lower())
        if matched is None and idx < len(parsed.rebuttals):
            matched = parsed.rebuttals[idx]
        if matched:
            updated = atk.model_copy(
                update={
                    "rebuttal": matched.rebuttal.strip(),
                    "conceded": bool(matched.conceded),
                }
            )
            status_word = "Conceded" if updated.conceded else "Rebutted"
            ctx.emit(
                AgentEvent(
                    agent="comps_hunter",
                    action="rebut",
                    detail=f"{status_word}: {updated.rebuttal[:200]}",
                    url=updated.source_url,
                )
            )
            updated_attacks.append(updated)
        else:
            updated_attacks.append(atk)

    return updated_attacks, new_evidence
