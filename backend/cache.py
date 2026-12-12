from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from config import DATA_DIR
from pipeline.runner import run_live_pipeline
from schemas import (
    AgentEvent,
    ErrorEvent,
    NoticeInput,
    ProgressEvent,
    ResultEvent,
    RunMode,
    SledgeRequest,
)
from war_room.orchestrator import run_war_room_pipeline


async def _run_and_cache(
    address: str,
    slot: int,
    mode: RunMode = "linear",
    proposed_market_value: float | None = None,
    proposed_appraised_value: float | None = None,
    last_year_appraised_value: float | None = None,
    homestead: bool | None = None,
    tax_rate: float | None = None,
) -> Path:
    notice = None
    if any(
        v is not None
        for v in (proposed_market_value, proposed_appraised_value, last_year_appraised_value, homestead)
    ):
        notice = NoticeInput(
            proposed_market_value=proposed_market_value,
            proposed_appraised_value=proposed_appraised_value,
            last_year_appraised_value=last_year_appraised_value,
            homestead=homestead,
        )

    req = SledgeRequest(address=address, notice=notice, tax_rate=tax_rate, mode=mode)
    final_result = None
    stream = run_war_room_pipeline(req) if mode == "agent" else run_live_pipeline(req)

    async for event in stream:
        if isinstance(event, ProgressEvent):
            print(f"[{event.step}] {event.message}", flush=True)
        elif isinstance(event, AgentEvent):
            print(f"[{event.agent}:{event.action}] {event.detail}", flush=True)
        elif isinstance(event, ErrorEvent):
            raise RuntimeError(f"Pipeline error: {event.message}")
        elif isinstance(event, ResultEvent):
            final_result = event.data

    if final_result is None:
        raise RuntimeError("Pipeline finished without a result.")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    out_path = DATA_DIR / f"demo-{slot}.json"
    out_path.write_text(
        json.dumps(final_result.model_dump(), indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"Wrote {out_path} (mode={mode}, {len(final_result.comps)} comps, "
        f"worth_filing={final_result.analysis.worth_filing})"
    )
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the SLEDGE pipeline for an Austin address and cache it to backend/data/demo-<slot>.json."
    )
    parser.add_argument("address", help="Travis County, TX property address")
    parser.add_argument("--slot", type=int, choices=[1, 2], default=1, help="Demo slot (1 or 2)")
    parser.add_argument(
        "--mode",
        choices=["linear", "agent"],
        default="linear",
        help="Pipeline mode: linear (default) or agent (War Room)",
    )
    parser.add_argument("--proposed-market-value", type=float, default=None)
    parser.add_argument("--proposed-appraised-value", type=float, default=None)
    parser.add_argument("--last-year-appraised-value", type=float, default=None)
    parser.add_argument("--homestead", action="store_true", default=None)
    parser.add_argument("--tax-rate", type=float, default=None)
    args = parser.parse_args()

    asyncio.run(
        _run_and_cache(
            address=args.address,
            slot=args.slot,
            mode=args.mode,
            proposed_market_value=args.proposed_market_value,
            proposed_appraised_value=args.proposed_appraised_value,
            last_year_appraised_value=args.last_year_appraised_value,
            homestead=args.homestead,
            tax_rate=args.tax_rate,
        )
    )


if __name__ == "__main__":
    main()
