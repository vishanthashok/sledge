from __future__ import annotations

import json
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from pipeline.runner import run_live_pipeline
from schemas import ErrorEvent, SledgeRequest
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


def _ndjson(payload: dict) -> str:
    return json.dumps(payload, separators=(",", ":")) + "\n"


async def _stream_sledge(req: SledgeRequest) -> AsyncIterator[str]:
    try:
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
