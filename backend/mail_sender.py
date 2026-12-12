from __future__ import annotations

from datetime import datetime, timedelta, timezone
import os
import re
import uuid
from typing import Any

import httpx

from packet import build_filing_packet
from schemas import (
    FilingDeskItem,
    MailSendRequest,
    MailSendResponse,
    PacketRequest,
)

DEFAULT_TCAD_MAILING_ADDRESS = (
    "Travis Central Appraisal District, P.O. Box 149012, Austin, TX 78714-9012"
)
LOB_LETTERS_URL = "https://api.lob.com/v1/letters"


def _resolve_recipient_address(req: MailSendRequest) -> str:
    if req.recipient_address and req.recipient_address.strip():
        return req.recipient_address.strip()
    fd = req.result.filing_desk
    if fd and fd.mailing_address:
        if isinstance(fd.mailing_address, str) and fd.mailing_address.strip():
            return fd.mailing_address.strip()
        if isinstance(fd.mailing_address, FilingDeskItem) and fd.mailing_address.value:
            return fd.mailing_address.value.strip()
    return DEFAULT_TCAD_MAILING_ADDRESS


def _parse_us_address(raw: str, default_name: str) -> dict[str, str]:
    """Parse a single-line US address into Lob-compatible structured fields."""
    text = re.sub(r"\s+", " ", raw.strip())
    parts = [p.strip() for p in text.split(",") if p.strip()]

    name = default_name.strip()[:40] or "Property Owner"
    line1 = text[:64]
    city = "Austin"
    state = "TX"
    zip_code = "78701"

    if len(parts) >= 3:
        # Handle "Recipient Name, Street/PO Box, City, TX 78714-9012" vs "Street, City, TX 78704"
        if len(parts) >= 4:
            name = parts[0][:40]
            line1 = parts[1][:64]
            city = parts[2][:50]
            state_zip = parts[3]
        else:
            line1 = parts[0][:64]
            city = parts[1][:50]
            state_zip = parts[2]
        m = re.search(r"\b([A-Za-z]{2})\s+(\d{5}(?:-\d{4})?)\b", state_zip)
        if m:
            state = m.group(1).upper()
            zip_code = m.group(2)
    else:
        m = re.search(r"\b([A-Za-z]{2})\s+(\d{5}(?:-\d{4})?)\b", text)
        if m:
            state = m.group(1).upper()
            zip_code = m.group(2)

    return {
        "name": name,
        "address_line1": line1,
        "address_city": city,
        "address_state": state,
        "address_zip": zip_code,
        "address_country": "US",
    }


def _expected_delivery_iso(business_days: int = 4) -> str:
    dt = datetime.now(timezone.utc).date()
    added = 0
    while added < business_days:
        dt += timedelta(days=1)
        if dt.weekday() < 5:
            added += 1
    return dt.isoformat()


def send_protest_mail(req: MailSendRequest) -> MailSendResponse:
    """Build the filing packet PDF and mail it via Lob (USPS Certified Mail) or run a validated dry run."""
    if not req.signature_confirmed:
        raise ValueError("Please confirm authorization before mailing your protest packet.")

    owner_name = (req.owner.full_name or "").strip()
    if not owner_name:
        raise ValueError("Owner full name is required to send mail.")

    return_addr_raw = (req.owner.mailing_address or req.result.subject.address or "").strip()
    if not return_addr_raw:
        raise ValueError("Owner return mailing address is required to send mail.")

    recipient_raw = _resolve_recipient_address(req)

    # Always build the real merged PDF so we verify packet integrity & exact page count.
    pdf_bytes, packet_meta = build_filing_packet(
        PacketRequest(
            property_id=req.property_id,
            owner=req.owner,
            result=req.result,
        )
    )

    lob_api_key = os.getenv("LOB_API_KEY", "").strip()
    if not lob_api_key:
        short_id = uuid.uuid4().hex[:10].upper()
        tracking = f"DRYRUN-USPS-{short_id}"
        return MailSendResponse(
            status="dry_run",
            provider="dry_run",
            letter_id=f"ltr_dryrun_{short_id.lower()}",
            tracking_number=tracking,
            mail_class=req.mail_class,
            recipient_address=recipient_raw,
            return_address=return_addr_raw,
            total_pages=packet_meta.total_pages,
            expected_delivery_date=_expected_delivery_iso(4),
            preview_url=None,
            note=(
                "Preview mode (LOB_API_KEY not configured on server). "
                "Packet PDF validated; set LOB_API_KEY in backend/.env to dispatch physical USPS Certified Mail via Lob."
            ),
        )

    to_addr = _parse_us_address(recipient_raw, "Travis Central Appraisal District")
    from_addr = _parse_us_address(return_addr_raw, owner_name)

    data: dict[str, Any] = {
        "description": f"TCAD Property Tax Protest - {req.property_id or req.result.subject.address}"[:255],
        "color": "false",
        "double_sided": "true",
        "mail_type": "usps_first_class",
        "use_type": "operational",
    }
    if req.mail_class in ("certified", "certified_return_receipt"):
        data["extra_service"] = req.mail_class

    for prefix, addr in (("to", to_addr), ("from", from_addr)):
        for k, v in addr.items():
            data[f"{prefix}[{k}]"] = v

    files = {
        "file": (packet_meta.filename, pdf_bytes, "application/pdf"),
    }

    with httpx.Client(timeout=30.0) as client:
        resp = client.post(
            LOB_LETTERS_URL,
            auth=(lob_api_key, ""),
            data=data,
            files=files,
        )

    if resp.status_code >= 400:
        detail = resp.text[:300]
        raise RuntimeError(f"Lob API rejected mail request ({resp.status_code}): {detail}")

    payload = resp.json()
    provider = "lob_test" if lob_api_key.startswith("test_") else "lob_live"
    letter_id = str(payload.get("id") or f"ltr_{uuid.uuid4().hex[:10]}")
    tracking = str(payload.get("tracking_number") or letter_id)
    expected = str(payload.get("expected_delivery_date") or _expected_delivery_iso(4))
    preview_url = payload.get("url")

    return MailSendResponse(
        status="queued",
        provider=provider,
        letter_id=letter_id,
        tracking_number=tracking,
        mail_class=req.mail_class,
        recipient_address=recipient_raw,
        return_address=return_addr_raw,
        total_pages=packet_meta.total_pages,
        expected_delivery_date=expected,
        preview_url=preview_url,
        note=(
            "Queued via Lob Test API (sandbox — no physical letter mailed)."
            if provider == "lob_test"
            else "Queued for physical USPS printing and mailing via Lob."
        ),
    )
