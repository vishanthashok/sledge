from __future__ import annotations

import base64
import io
import json
from pathlib import Path

from fastapi.testclient import TestClient
from pypdf import PdfReader

from config import DATA_DIR
from main import app

client = TestClient(app)


def _load_demo_result() -> dict:
    path = Path(DATA_DIR) / "demo-1.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_post_packet_returns_valid_merged_pdf_with_editable_50_132():
    payload = {
        "property_id": "R-041205",
        "owner": {
            "full_name": "Alex Rivera",
            "mailing_address": "1507 Alameda Dr, Austin, TX 78704",
            "phone": "512-555-0199",
            "email": "alex@example.com",
            "hearing_preference": "in_person",
        },
        "result": _load_demo_result(),
    }
    resp = client.post("/api/packet", json=payload)
    assert resp.status_code == 200
    body = resp.json()
    assert body["filename"].endswith(".pdf")
    assert body["total_pages"] >= 5
    assert len(body["sections"]) == 3
    assert body["pdf_base64"]

    pdf_bytes = base64.b64decode(body["pdf_base64"])
    assert pdf_bytes.startswith(b"%PDF-")

    reader = PdfReader(io.BytesIO(pdf_bytes))
    assert len(reader.pages) == body["total_pages"]
    fields = reader.get_fields() or {}
    assert "Name of Property Owner or Lessee" in fields
    assert fields["Name of Property Owner or Lessee"].get("/V") == "Alex Rivera"
    assert fields["Appraisal Districts Name"].get("/V") == "Travis"
    assert fields["Appraisal District Account Number"].get("/V") == "R-041205"
    assert fields["Reason for protest 1"].get("/V") == "/Yes"
    # Signature and Date of Signature must remain blank
    assert not fields["Signature of Authorized Individual"].get("/V")
    assert not fields["Date of Signature"].get("/V")


def test_post_packet_affidavit_includes_form_50_283():
    payload = {
        "property_id": "R-041205",
        "owner": {
            "full_name": "Alex Rivera",
            "mailing_address": "1507 Alameda Dr, Austin, TX 78704",
            "phone": "512-555-0199",
            "email": "alex@example.com",
            "hearing_preference": "affidavit",
        },
        "result": _load_demo_result(),
    }
    resp = client.post("/api/packet", json=payload)
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["sections"]) == 4
    assert any("50-283" in s["title"] for s in body["sections"])


def test_get_packet_ics():
    resp = client.get(
        "/api/packet/ics",
        params={
            "address": "1507 Alameda Dr, Austin, TX 78704",
            "deadline": "2026-05-15",
            "property_id": "R-041205",
        },
    )
    assert resp.status_code == 200
    assert "text/calendar" in resp.headers["content-type"]
    text = resp.text
    assert "BEGIN:VCALENDAR" in text
    assert "DTSTART;VALUE=DATE:20260515" in text
    assert "1507 Alameda Dr" in text
    assert "R-041205" in text
