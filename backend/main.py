from __future__ import annotations

import asyncio
import json
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from config import DATA_DIR
from pipeline.runner import run_live_pipeline
from schemas import (
    ErrorEvent,
    ProgressEvent,
    ProgressStep,
    ResultEvent,
    SledgeRequest,
    SledgeResult,
)
from war_room.orchestrator import run_war_room_pipeline

app = FastAPI(title="SLEDGE Backend", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_origin_regex=r"^https://.*\.vercel\.app$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DEMO_STEPS: list[tuple[ProgressStep, str]] = [
    ("subject", "Looking up subject property records on TCAD and real estate portals..."),
    ("comps", "Searching recent comparable sales within 20% sqft in the same area..."),
    ("math", "Computing median $/sqft, indicated value, and estimated tax savings..."),
    ("verify", "Verifying every sourced figure against extracted web pages..."),
    ("draft", "Drafting Texas Tax Code Sec. 41.41 & 41.43(b)(3) protest letter..."),
]


def _ndjson(payload: dict) -> str:
    return json.dumps(payload, separators=(",", ":")) + "\n"


async def _stream_demo(slot: str) -> AsyncIterator[str]:
    demo_path = DATA_DIR / f"demo-{slot}.json"
    if not demo_path.exists():
        yield _ndjson(ErrorEvent(message=f"Demo slot '{slot}' not found.").model_dump())
        return

    try:
        raw = json.loads(demo_path.read_text(encoding="utf-8"))
        result = SledgeResult.model_validate(raw)
    except Exception as exc:
        yield _ndjson(ErrorEvent(message=f"Failed to load demo-{slot}.json: {exc}").model_dump())
        return

    for step, message in DEMO_STEPS:
        yield _ndjson(ProgressEvent(step=step, message=message).model_dump())
        await asyncio.sleep(0.6)

    yield _ndjson(ResultEvent(data=result).model_dump())


async def _stream_sledge(req: SledgeRequest) -> AsyncIterator[str]:
    try:
        if req.demo in ("1", "2"):
            async for line in _stream_demo(req.demo):
                yield line
            return

        if req.demo is not None:
            yield _ndjson(
                ErrorEvent(message=f"Invalid demo slot '{req.demo}'. Expected '1' or '2'.").model_dump()
            )
            return

        if not req.address or not req.address.strip():
            yield _ndjson(ErrorEvent(message="Address is required.").model_dump())
            return

        if req.mode == "agent":
            async for event in run_war_room_pipeline(req):
                yield _ndjson(event.model_dump())
            return

        async for event in run_live_pipeline(req):
            yield _ndjson(event.model_dump())
    except Exception as exc:
        yield _ndjson(ErrorEvent(message=f"Unexpected pipeline error: {exc}").model_dump())


@app.get("/health")
async def health() -> dict[str, bool]:
    return {"ok": True}


@app.post("/api/sledge")
async def run_sledge(req: SledgeRequest) -> StreamingResponse:
    return StreamingResponse(
        _stream_sledge(req),
        media_type="application/x-ndjson",
    )
