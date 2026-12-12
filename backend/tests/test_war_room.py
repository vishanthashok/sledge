from __future__ import annotations

import asyncio
import json
from pathlib import Path
import sys

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from config import HUNTER, JUDGE, MODEL, PARSER, PLANNER
from schemas import (
    AgentEvent,
    ProgressEvent,
    ResultEvent,
    SledgeRequest,
    SledgeResult,
    WarRoomAttack,
    WarRoomEvidence,
    WarRoomResult,
    WarRoomStats,
    WarRoomVerdict,
)
from war_room.agent_loop import build_cached_system
from war_room.hunters import RawEvidenceItem, filter_verified_evidence
from war_room.orchestrator import run_war_room_pipeline
from war_room.tools import TAVILY_TOOL_SCHEMAS, WarRoomContext


def test_model_constants() -> None:
    assert MODEL == "claude-sonnet-5-5"
    assert PLANNER == "claude-opus-5-5"
    assert JUDGE == "claude-opus-5-5"
    assert HUNTER == "claude-sonnet-5-5"
    assert PARSER == "claude-haiku-5-5"


def test_tavily_tool_schemas() -> None:
    names = [t["name"] for t in TAVILY_TOOL_SCHEMAS]
    assert names == ["web_search", "extract_page", "map_site", "crawl_site"]


def test_quote_verification_drops_unmatched() -> None:
    q: asyncio.Queue = asyncio.Queue()
    ctx = WarRoomContext(event_queue=q)
    url = "https://www.fema.gov/flood-zone-example"
    ctx.record_source(
        url,
        "Property lies partially inside FEMA Flood Zone AE along Williamson Creek.",
        title="FEMA Map",
        counted_page=True,
    )

    items = [
        RawEvidenceItem(
            claim="Property is in FEMA Flood Zone AE",
            value_impact="lower",
            number="AE",
            source_url=url,
            quote="FEMA Flood Zone AE along Williamson Creek",
        ),
        RawEvidenceItem(
            claim="Fabricated quote",
            value_impact="lower",
            number=None,
            source_url=url,
            quote="this text does not exist anywhere in the extract",
        ),
        RawEvidenceItem(
            claim="Unfetched URL",
            value_impact="lower",
            number=None,
            source_url="https://example.com/never-fetched",
            quote="FEMA Flood Zone AE",
        ),
    ]
    verified = filter_verified_evidence("defects_hunter", items, ctx)
    assert len(verified) == 1
    assert verified[0].claim == "Property is in FEMA Flood Zone AE"
    assert q.qsize() == 1
    ev = q.get_nowait()
    assert isinstance(ev, AgentEvent)
    assert ev.agent == "defects_hunter"
    assert ev.action == "found"


def test_cached_system_block_format() -> None:
    blocks = build_cached_system("Role prompt", "SHARED EVIDENCE")
    assert isinstance(blocks, list)
    assert len(blocks) == 2
    assert blocks[1]["cache_control"] == {"type": "ephemeral"}


def test_request_defaults_linear_and_accepts_agent() -> None:
    r_default = SledgeRequest(address="1507 Alameda Dr, Austin, TX 78704")
    assert r_default.mode == "linear"
    r_agent = SledgeRequest(address="1507 Alameda Dr, Austin, TX 78704", mode="agent")
    assert r_agent.mode == "agent"


def test_war_room_fallback_to_linear_on_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    async def boom(*args, **kwargs):
        raise RuntimeError("Simulated War Room failure")

    async def fake_linear(req):
        yield ProgressEvent(step="subject", message="Linear fallback running")
        demo = json.loads((BACKEND_DIR / "data" / "demo-1.json").read_text(encoding="utf-8"))
        demo.pop("war_room", None)
        yield ResultEvent(data=SledgeResult.model_validate(demo))

    monkeypatch.setattr("war_room.orchestrator._execute_war_room", boom)
    monkeypatch.setattr("war_room.orchestrator.run_live_pipeline", fake_linear)

    async def _collect():
        req = SledgeRequest(address="1507 Alameda Dr, Austin, TX 78704", mode="agent")
        return [ev async for ev in run_war_room_pipeline(req)]

    events = asyncio.run(_collect())
    assert any(
        isinstance(e, ProgressEvent) and "falling back to linear" in e.message.lower()
        for e in events
    )
    assert isinstance(events[-1], ResultEvent)
    assert events[-1].data.war_room is None


def test_war_room_result_schema_roundtrip() -> None:
    demo = json.loads((BACKEND_DIR / "data" / "demo-1.json").read_text(encoding="utf-8"))
    demo["war_room"] = WarRoomResult(
        plan="Test plan",
        evidence=[
            WarRoomEvidence(
                agent="defects_hunter",
                claim="Near I-35",
                value_impact="lower",
                number=None,
                source_url="https://example.com",
                quote="adjacent to I-35",
                judge_score=3,
            )
        ],
        attacks=[
            WarRoomAttack(
                target_claim="Near I-35",
                attack="Already priced in",
                source_url=None,
                rebuttal="Comps are further from highway",
                conceded=False,
            )
        ],
        verdict=WarRoomVerdict(
            kept_comp_addresses=["1105 Upland Dr, Austin, TX 78741"],
            win_probability_low=60,
            win_probability_high=80,
            reasoning="Strong comp + defect support",
        ),
        stats=WarRoomStats(tool_calls=9, pages_read=12, agents=6, seconds=42.5),
    ).model_dump()
    validated = SledgeResult.model_validate(demo)
    assert validated.war_room is not None
    assert validated.war_room.stats.agents == 6
