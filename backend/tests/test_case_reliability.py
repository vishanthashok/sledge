import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

import main
from pipeline.comps import RawComp, filter_and_rank_comps
from pipeline.sales import sale_excerpt
from pipeline.search import PageDocument
from schemas import ResultEvent, SledgeRequest, SubjectProperty, Value
from war_room import hunters, judge, orchestrator, tools

URL = "https://example.org/sale"
TEXT = "42 Oak Street sold for $600,000 on July 24, 2026. 2,000 sqft."


def candidate(address="42 Oak St", day="2026-07-24", area=2000):
    return RawComp(address=address, price=600000, sqft=area, sold_date=day, source_url=URL)


class Reliability(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.home = SubjectProperty(address="10 Oak Street, Austin, TX 78701",
                                    sqft=Value.user_provided(2000),
                                    tcad_market_value=Value.user_provided(750000))
        self.ctx = tools.WarRoomContext(asyncio.Queue())
        self.comp = filter_and_rank_comps([candidate()], self.home, {URL})[0]
        self.ctx.record_source(URL, TEXT)
        self.item = hunters._sale_evidence(self.comp, self.home, self.ctx)

    def test_candidates(self):
        raw = [candidate("10 Oak St"), candidate("42 Oak Street", "2026-07-21"),
               candidate(), candidate("43 Oak St", area=3100), candidate("50 Oak St", area=float("nan"))]
        result = filter_and_rank_comps(raw, self.home, {URL})
        self.assertEqual([c.address for c in result], ["42 Oak St", "43 Oak St"])
        self.assertTrue(result[1].weak)
        self.assertEqual(filter_and_rank_comps(raw, self.home, set()), [])

    def test_quote(self):
        self.assertEqual(self.item.quote, TEXT)
        for text in ["42 Oak St listed for $600,000", "43 Oak St sold for $600,000",
                     "42 Oak St sold for $600,000,000", "42 Oak St sold in May, listed for $600,000"]:
            self.assertIsNone(sale_excerpt(self.comp, text))

    async def test_single_flight(self):
        async def lookup(ctx):
            return await tools.execute_tavily_tool(ctx, "market_hunter", "web_search", {"query":"Austin"})
        with patch.object(tools, "_exec_web_search_sync", return_value={
                "results":[{"url":URL, "content":TEXT}]}) as fetch:
            responses = await asyncio.gather(*(lookup(self.ctx) for _ in range(10)))
            self.assertEqual(len(set(responses)), 1)
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual(self.ctx.total_tool_calls, 1)
            self.assertEqual(len(self.ctx.pages_read_urls), 1)
            await lookup(tools.WarRoomContext(asyncio.Queue()))
            self.assertEqual(fetch.call_count, 2)

    async def test_transient_failure(self):
        with patch.object(tools, "_exec_web_search_sync", side_effect=[
                RuntimeError("PRIVATE"), {"results":[{"url":URL,"content":TEXT}]}]):
            args = (self.ctx, "market_hunter", "web_search", {"query":"Austin"})
            self.assertNotIn("PRIVATE", await tools.execute_tavily_tool(*args))
            self.assertIn(TEXT, await tools.execute_tavily_tool(*args))
            self.assertFalse(self.ctx.pending)

    async def test_supplement(self):
        with patch.object(hunters, "_run_comps_hunter", return_value=([], [])), \
             patch.object(hunters, "run_comps_step", return_value=(
                 [self.comp, self.comp], [PageDocument(URL, "Sale", TEXT)])) as fallback:
            comps, items = await hunters._collect_sales(self.home, "brief", self.ctx)
            fallback.assert_awaited_once_with(self.home)
            self.assertEqual(len(comps), 1)
            self.assertEqual(items[0].quote, TEXT)

    async def test_judge_never_restores_dropped_sales(self):
        for keep, score, drop, expected in [(False,3,False,0),(True,0,False,0),
                                             (True,3,True,0),(True,3,False,1)]:
            output = judge.JudgeOutput(
                evidence_scores=[judge.EvidenceScore(index=0, score=score, drop=drop)],
                kept_comp_addresses=[self.comp.address] if keep else [],
                win_probability_low=40,win_probability_high=60)
            with patch.object(judge,"run_agent",return_value=SimpleNamespace(text="")), \
                 patch.object(judge,"parse_agent_json",return_value=output):
                sales, _, verdict, _ = await judge.run_judge(
                    self.home,[self.comp],[self.item],[],"bundle",self.ctx)
                self.assertEqual(len(sales), expected)
                self.assertEqual(len(verdict.kept_comp_addresses), expected)

    async def test_interrupted_stream(self):
        started, closed = asyncio.Event(), asyncio.Event()

        async def stalled(req, queue):
            try:
                started.set()
                await asyncio.Event().wait()
            finally:
                closed.set()

        with patch.object(main, "_produce_sledge_events", stalled):
            stream = main._stream_sledge(SledgeRequest(address="Austin"))
            self.assertEqual(await anext(stream), "\n")
            await asyncio.wait_for(started.wait(), 1)
            await stream.aclose()
            self.assertTrue(closed.is_set())

    async def test_empty_hunt_stops_without_restarting_or_drafting(self):
        with patch.multiple(orchestrator,
                run_subject_step=AsyncMock(return_value=(self.home, [])),
                run_planner=AsyncMock(side_effect=TimeoutError()),
                run_parallel_hunters=AsyncMock(return_value=([], [])),
                run_live_pipeline=AsyncMock(), run_redteam=AsyncMock()):
            req = SledgeRequest(address=self.home.address, mode="agent")
            events = [e async for e in orchestrator.run_war_room_pipeline(req)]
            self.assertEqual(events[-1].type, "error")
            self.assertEqual(sum(e.type=="error" for e in events), 1)
            orchestrator.run_live_pipeline.assert_not_called()
            orchestrator.run_redteam.assert_not_called()

    def test_distinct_units_and_subject_exclusion(self):
        rows = [candidate("10 Oak St"), candidate("10 Oak St, Unit 2"),
                candidate("10 Oak Street #2"), candidate("10 Oak St #3")]
        self.assertEqual(len(filter_and_rank_comps(rows,self.home,{URL})), 2)

    async def test_draft_failure_keeps_review_and_blocks_packet(self):
        plan = SimpleNamespace(plan_summary="review", comps_brief="", defects_brief="", market_brief="")
        verdict = orchestrator.WarRoomVerdict(kept_comp_addresses=[self.comp.address],
                                              win_probability_low=48,win_probability_high=62)
        with patch.multiple(orchestrator,
                run_subject_step=AsyncMock(return_value=(self.home,[])),
                run_planner=AsyncMock(return_value=plan),
                run_parallel_hunters=AsyncMock(return_value=([self.comp],[self.item])),
                run_redteam=AsyncMock(side_effect=TimeoutError()),
                run_judge=AsyncMock(return_value=([self.comp],[self.item],verdict,[])),
                fetch_texas_protest_laws=AsyncMock(return_value=([],[])),
                _run_war_room_draft=AsyncMock(side_effect=TimeoutError()),
                run_draft_step=AsyncMock(side_effect=TimeoutError()),
                run_live_pipeline=AsyncMock()) as _:
            req = SledgeRequest(address=self.home.address, mode="agent")
            events = [e async for e in orchestrator.run_war_room_pipeline(req)]
            orchestrator.run_live_pipeline.assert_not_called()
            self.assertIsInstance(events[-1], ResultEvent)
            result = events[-1].data
            self.assertEqual(result.analysis.gap_percent,20)
            self.assertEqual(result.analysis.win_probability_band,"48–62%")
            with self.assertRaises(main.HTTPException):
                main._require_letter(SimpleNamespace(result=result))


class Demo(unittest.TestCase):
    def test_cached_replays(self):
        client = TestClient(main.app)
        real_sleep = asyncio.sleep

        async def fast(delay):
            await real_sleep(0)

        for slot in ("1","2"):
            with patch.object(main.asyncio, "sleep", fast):
                response = client.post("/api/sledge", json={"demo":slot,"mode":"agent"})
            events = [json.loads(line) for line in response.text.splitlines() if line.strip()]
            self.assertEqual(events[0]["agent"],"planner")
            self.assertEqual(events[-2]["action"],"verdict")
            self.assertEqual(events[-1]["type"],"result")
            self.assertEqual(sum(e["type"]=="result" for e in events),1)
            self.assertEqual(events[-2]["stats"]["pages_read"],
                             events[-1]["data"]["war_room"]["stats"]["pages_read"])
