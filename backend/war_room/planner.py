from __future__ import annotations

import json
from typing import Optional

from pydantic import BaseModel

from config import PARSER, PLANNER
from schemas import AgentEvent, NoticeInput, SubjectProperty
from war_room.agent_loop import parse_agent_json, run_agent
from war_room.tools import WarRoomContext


class CasePlan(BaseModel):
    plan_summary: str
    comps_brief: str
    defects_brief: str
    market_brief: str


PLANNER_SYSTEM = """You are the Lead Tax Protest Strategist (Planner) in the SLEDGE War Room for Travis County, Texas property tax protests.
Given the subject property details and optional appraisal notice values, produce a tight JSON case plan with one specific search brief for each of the three parallel hunter agents:
1. comps_hunter: targeting 5-8 comparable sales/listings within the last 12 months in the same ZIP/neighborhood and within ~20% sqft.
2. defects_hunter: targeting value-lowering facts tied to the address/block (FEMA flood zone, highway/arterial noise, nearby construction, permits, age/condition signals).
3. market_hunter: targeting Austin and ZIP-level home price trends around Jan 1 of the tax year.

Return ONLY valid JSON matching:
{
  "plan_summary": "Concise 2-3 sentence case strategy",
  "comps_brief": "Specific search brief for comps_hunter",
  "defects_brief": "Specific search brief for defects_hunter",
  "market_brief": "Specific search brief for market_hunter"
}
"""


async def run_planner(
    subject: SubjectProperty,
    notice: Optional[NoticeInput],
    ctx: WarRoomContext,
) -> CasePlan:
    task = (
        f"Subject Property:\n{json.dumps(subject.model_dump(), indent=2)}\n\n"
        f"User Appraisal Notice:\n{json.dumps(notice.model_dump() if notice else None, indent=2)}\n\n"
        "Create the War Room JSON case plan."
    )

    run_res = await run_agent(
        name="planner",
        model=PLANNER,
        system=PLANNER_SYSTEM,
        tools=[],
        task=task,
        ctx=ctx,
        max_turns=1,
        max_tool_calls=0,
        max_tokens=8192,
        thinking_budget=4000,
    )

    plan = await parse_agent_json(
        run_res.text,
        CasePlan,
        fallback_model=PARSER,
        schema_hint='{"plan_summary": str, "comps_brief": str, "defects_brief": str, "market_brief": str}',
    )
    ctx.emit(
        AgentEvent(
            agent="planner",
            action="found",
            detail=plan.plan_summary[:240],
            url=None,
        )
    )
    return plan
