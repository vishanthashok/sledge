from __future__ import annotations

import json
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import httpx
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from main import app

client = TestClient(app)


def _demo_payload(**overrides) -> dict:
    demo = json.loads((BACKEND_DIR / "data" / "demo-1.json").read_text(encoding="utf-8"))
    payload = {
        "property_id": "234567",
        "owner": {
            "full_name": "Jordan Rivera",
            "mailing_address": "1507 Alameda Dr, Austin, TX 78704",
            "phone": "512-555-0194",
            "email": "jordan@example.com",
            "hearing_preference": "in_person",
        },
        "result": demo,
        "mail_class": "certified_return_receipt",
        "signature_confirmed": True,
    }
    payload.update(overrides)
    return payload


def test_mail_packet_requires_signature_confirmation() -> None:
    resp = client.post("/api/packet/mail", json=_demo_payload(signature_confirmed=False))
    assert resp.status_code == 400
    assert "confirm" in resp.json()["detail"].lower()


def test_mail_packet_dry_run_without_lob_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LOB_API_KEY", raising=False)
    resp = client.post("/api/packet/mail", json=_demo_payload())
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "dry_run"
    assert data["provider"] == "dry_run"
    assert data["tracking_number"].startswith("DRYRUN-USPS-")
    assert data["total_pages"] >= 4
    assert "Travis Central Appraisal District" in data["recipient_address"]


def test_mail_packet_dispatches_to_lob_when_key_present(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOB_API_KEY", "test_fake_key_123")
    captured: dict = {}

    def fake_post(self, url, **kwargs):
        captured["url"] = url
        captured["data"] = kwargs.get("data")
        captured["files"] = kwargs.get("files")
        return httpx.Response(
            200,
            json={
                "id": "ltr_abc123",
                "tracking_number": "9407111899560000123456",
                "expected_delivery_date": "2026-12-18",
                "url": "https://lob-assets.com/letters/ltr_abc123.pdf",
            },
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    resp = client.post("/api/packet/mail", json=_demo_payload())
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "queued"
    assert data["provider"] == "lob_test"
    assert data["letter_id"] == "ltr_abc123"
    assert data["tracking_number"] == "9407111899560000123456"
    assert data["preview_url"] == "https://lob-assets.com/letters/ltr_abc123.pdf"
    assert captured["data"]["extra_service"] == "certified_return_receipt"
    assert "file" in captured["files"]
