from __future__ import annotations

import asyncio
import json
import os
from typing import AsyncIterator, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse

from config import DATA_DIR
from mail_sender import send_protest_mail
from packet import build_deadline_ics, build_filing_packet
from pipeline.runner import run_live_pipeline
from schemas import (
    ErrorEvent,
    MailSendRequest,
    MailSendResponse,
    PacketRequest,
    PacketResponse,
    ProgressEvent,
    ResultEvent,
    SledgeRequest,
    SledgeResult,
)
from war_room.orchestrator import run_war_room_pipeline

app = FastAPI(title="SLEDGE Backend", version="0.1.0")

_extra_origins = [
    o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", *_extra_origins],
    allow_origin_regex=r"^https://.*\.(vercel\.app|herokuapp\.com)$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _ndjson(payload: dict) -> str:
    return json.dumps(payload, separators=(",", ":")) + "\n"


async def _stream_demo(slot: str) -> AsyncIterator[str]:
    demo_path = DATA_DIR / f"demo-{slot}.json"
    if not demo_path.exists():
        yield _ndjson(
            ErrorEvent(
                message=f"Demo file demo-{slot}.json not found. Run cache.py first."
            ).model_dump()
        )
        return

    raw = json.loads(demo_path.read_text(encoding="utf-8"))
    result = SledgeResult.model_validate(raw)

    steps = [
        ("subject", f"Loaded cached property record for {result.subject.address}."),
        ("comps", f"Loaded {len(result.comps)} verified comparable sales."),
        ("math", "Computed median $/sqft, indicated value, and estimated tax savings."),
        ("verify", "Verified all figures against cited sources."),
        ("draft", "Prepared Travis County protest letter and hearing talking points."),
    ]
    for step, detail in steps:
        yield _ndjson(ProgressEvent(step=step, message=detail).model_dump())
        await asyncio.sleep(0.15)

    yield _ndjson(ResultEvent(data=result).model_dump())


KEEPALIVE_INTERVAL_SECONDS = 10.0


async def _produce_sledge_events(req: SledgeRequest, queue: asyncio.Queue[Optional[str]]) -> None:
    try:
        if req.demo in ("1", "2"):
            async for line in _stream_demo(req.demo):
                await queue.put(line)
            return

        if not req.address or not req.address.strip():
            await queue.put(_ndjson(ErrorEvent(message="Address is required.").model_dump()))
            return

        if req.mode == "agent":
            async for event in run_war_room_pipeline(req):
                await queue.put(_ndjson(event.model_dump()))
            return

        async for event in run_live_pipeline(req):
            await queue.put(_ndjson(event.model_dump()))
    except Exception as exc:
        await queue.put(_ndjson(ErrorEvent(message=f"Unexpected pipeline error: {exc}").model_dump()))
    finally:
        await queue.put(None)


async def _stream_sledge(req: SledgeRequest) -> AsyncIterator[str]:
    queue: asyncio.Queue[Optional[str]] = asyncio.Queue()
    producer = asyncio.create_task(_produce_sledge_events(req, queue))
    # Emit an immediate newline so proxies like Heroku see the first byte immediately,
    # and send periodic blank-line heartbeats to prevent 55s idle-stream disconnects.
    yield "\n"
    try:
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=KEEPALIVE_INTERVAL_SECONDS)
            except asyncio.TimeoutError:
                yield "\n"
                continue
            if item is None:
                break
            yield item
    finally:
        if not producer.done():
            producer.cancel()
            try:
                await producer
            except asyncio.CancelledError:
                pass


@app.get("/health")
async def health() -> dict[str, bool]:
    return {"ok": True}


@app.post("/api/sledge")
async def run_sledge(req: SledgeRequest) -> StreamingResponse:
    return StreamingResponse(
        _stream_sledge(req),
        media_type="application/x-ndjson",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/packet", response_model=PacketResponse)
async def create_packet(req: PacketRequest) -> PacketResponse:
    _, response = await asyncio.to_thread(build_filing_packet, req)
    return response


@app.post("/api/packet/mail", response_model=MailSendResponse)
async def mail_packet(req: MailSendRequest) -> MailSendResponse:
    try:
        return await asyncio.to_thread(send_protest_mail, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/packet/ics")
async def get_packet_ics(
    address: str = Query(default=""),
    deadline: Optional[str] = Query(default=None),
    property_id: Optional[str] = Query(default=None),
) -> Response:
    ics_body = build_deadline_ics(
        address=address,
        deadline=deadline,
        property_id=property_id,
    )
    return Response(
        content=ics_body,
        media_type="text/calendar; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="tcad-protest-deadline.ics"'
        },
    )
