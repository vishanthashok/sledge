from __future__ import annotations

import json
from pathlib import Path
import sys

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from main import app
from pipeline.comps import RawComp, filter_and_rank_comps
from pipeline.math_engine import compute_math
from pipeline.subject import apply_notice_overrides
from schemas import Comp, NoticeInput, SledgeResult, SubjectProperty, Value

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


def test_invalid_demo_returns_error_event() -> None:
    resp = client.post("/api/sledge", json={"address": "", "demo": "9"})
    assert resp.status_code == 200
    lines = [json.loads(line) for line in resp.text.strip().splitlines() if line.strip()]
    assert lines[-1]["type"] == "error"


def test_notice_overrides() -> None:
    subject = SubjectProperty(
        address="100 Test St, Austin, TX 78704",
        sqft=Value.sourced(1800, "https://www.redfin.com/test"),
        tcad_market_value=Value.sourced(600000, "https://www.traviscad.org/test"),
    )
    notice = NoticeInput(sqft=1900, proposed_market_value=650000, beds=3)
    updated = apply_notice_overrides(subject, notice)
    assert updated.sqft.value == 1900
    assert updated.sqft.tag == "USER_PROVIDED"
    assert updated.tcad_market_value.value == 650000
    assert updated.tcad_market_value.tag == "USER_PROVIDED"
    assert updated.beds.value == 3
    assert updated.beds.tag == "USER_PROVIDED"


def test_filter_and_rank_comps() -> None:
    subject = SubjectProperty(
        address="100 Main St, Austin, TX 78704",
        sqft=Value.sourced(2000, "https://www.redfin.com/subject"),
    )
    valid_urls = {"https://www.redfin.com/c1", "https://www.redfin.com/c2", "https://www.redfin.com/c3"}
    raw = [
        RawComp(address="100 Main St, Austin, TX 78704", price=700000, sqft=2000, source_url="https://www.redfin.com/c1"),
        RawComp(address="101 Oak St", price=600000, sqft=None, source_url="https://www.redfin.com/c1"),
        RawComp(address="102 Oak St", price=600000, sqft=2000, source_url=None),
        RawComp(address="103 Oak St", price=700000, sqft=2050, sold_date="2026-01-10", source_url="https://www.redfin.com/c1"),
        RawComp(address="104 Oak St", price=720000, sqft=2050, sold_date="2026-02-10", source_url="https://www.redfin.com/c2"),
        RawComp(address="105 Oak St", price=900000, sqft=3000, sold_date="2026-03-01", source_url="https://www.redfin.com/c3"),
    ]
    ranked = filter_and_rank_comps(raw, subject, valid_urls)
    assert [c.address for c in ranked] == ["104 Oak St", "103 Oak St", "105 Oak St"]
    assert ranked[0].price_per_sqft == round(720000 / 2050, 2)


def test_compute_math_and_homestead_cap() -> None:
    subject = SubjectProperty(
        address="100 Test St, Austin, TX 78704",
        sqft=Value.sourced(2000, "https://www.traviscad.org/test"),
        tcad_market_value=Value.sourced(800000, "https://www.traviscad.org/test"),
    )
    comps = [
        Comp(
            address="101 Test St",
            price=Value.sourced(600000, "https://www.redfin.com/1"),
            sold_date="2026-02-01",
            sqft=2000,
            price_per_sqft=0,
            source_url="https://www.redfin.com/1",
        ),
        Comp(
            address="102 Test St",
            price=Value.sourced(640000, "https://www.redfin.com/2"),
            sold_date="2026-01-15",
            sqft=2000,
            price_per_sqft=0,
            source_url="https://www.redfin.com/2",
        ),
        Comp(
            address="103 Test St",
            price=Value.sourced(680000, "https://www.redfin.com/3"),
            sold_date="2026-01-01",
            sqft=2000,
            price_per_sqft=0,
            source_url="https://www.redfin.com/3",
        ),
    ]
    notice = NoticeInput(
        proposed_market_value=800000,
        proposed_appraised_value=780000,
        last_year_appraised_value=700000,
        homestead=True,
    )
    updated_comps, analysis = compute_math(subject, comps, notice=notice)
    assert [c.price_per_sqft for c in updated_comps] == [300.0, 320.0, 340.0]
    assert analysis.median_price_per_sqft.value == 320.0
    assert analysis.median_price_per_sqft.tag == "CALCULATED"
    assert analysis.median_price_per_sqft.formula is not None
    assert analysis.indicated_value.value == 640000.0
    assert analysis.requested_value.value == 640000.0
    assert analysis.tax_rate.value == 0.02
    assert analysis.tax_rate.tag == "ASSUMED"
    assert analysis.est_annual_savings.value == 3200.0
    assert analysis.worth_filing is True
    assert analysis.homestead_cap_flag is True
    assert analysis.homestead_cap_note is not None
