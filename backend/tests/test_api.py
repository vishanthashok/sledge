from __future__ import annotations

import json
from pathlib import Path
import sys

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from main import app
from schemas import SledgeResult

client = TestClient(app)


def test_health() -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}


def test_cors_localhost_and_vercel() -> None:
    for origin in ["http://localhost:3000", "https://sledge-app.vercel.app"]:
        resp = client.options(
            "/api/sledge",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
            },
        )
        assert resp.status_code == 200
        assert resp.headers.get("access-control-allow-origin") == origin


def test_demo_1_and_2_streaming() -> None:
    for slot in ("1", "2"):
        resp = client.post("/api/sledge", json={"address": "", "demo": slot})
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("application/x-ndjson")
        lines = [json.loads(line) for line in resp.text.strip().splitlines() if line.strip()]
        steps = [e["step"] for e in lines if e["type"] == "progress"]
        assert steps == ["subject", "comps", "math", "verify", "draft"]
        assert lines[-1]["type"] == "result"
        result = SledgeResult.model_validate(lines[-1]["data"])
        assert len(result.comps) >= 4
        assert result.protest.full_text_markdown
        assert len(result.protest.talking_points) == 5
