from __future__ import annotations

import base64
from datetime import datetime, timezone
import html
import io
import re
from pathlib import Path
from typing import Optional

from pypdf import PdfReader, PdfWriter
from pypdf.generic import BooleanObject, NameObject
from weasyprint import HTML

from config import BACKEND_DIR
from schemas import PacketRequest, PacketResponse, PacketSection, Value

FORMS_DIR = BACKEND_DIR / "forms"
FORM_50_132_PATH = FORMS_DIR / "50-132.pdf"
FORM_50_283_PATH = FORMS_DIR / "50-283.pdf"

HEARING_PREF_MAP_50_132 = {
    "in_person": "/In person",
    "phone": (
        "/ By telephone conference call and will submit evidence with a written affidavit "
        "delivered to the ARB before the hearing begins.** (may use Comptroller Form 50-283, "
        "Property Owner Affidavit of Evidence)"
    ),
    "affidavit": "/ On written affidavit submitted with evidence and delivered to the ARB before the hearing begins",
}


def _fmt_money(val: Value | float | int | None) -> str:
    raw = val.value if isinstance(val, Value) else val
    if isinstance(raw, (int, float)):
        return f"${raw:,.0f}"
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return "Not available"


def _fmt_money_cents(val: Value | float | int | None) -> str:
    raw = val.value if isinstance(val, Value) else val
    if isinstance(raw, (int, float)):
        return f"${raw:,.2f}"
    return "Not available"


def _fmt_val(val: Value) -> str:
    if val.value is None:
        return "Not found"
    if isinstance(val.value, float) and val.value.is_integer():
        return f"{int(val.value):,}"
    if isinstance(val.value, (int, float)):
        return f"{val.value:,.2f}"
    return str(val.value)


def _esc(text: object) -> str:
    return html.escape(str(text or ""))


def _base_css() -> str:
    return """
    @page {
      size: letter;
      margin: 0.65in 0.7in 0.7in 0.7in;
      @bottom-right {
        content: "Page " counter(page);
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        font-size: 8.5pt;
        color: #64748b;
      }
      @bottom-left {
        content: "SLEDGE — Travis County Property Tax Protest Packet";
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        font-size: 8.5pt;
        color: #64748b;
      }
    }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      color: #0f172a;
      font-size: 10pt;
      line-height: 1.45;
      margin: 0;
    }
    .header-bar {
      background: #0f2744;
      color: #ffffff;
      padding: 16px 20px;
      border-radius: 6px;
      margin-bottom: 18px;
    }
    .header-bar h1 {
      margin: 0 0 4px 0;
      font-size: 16pt;
      letter-spacing: 0.4px;
    }
    .header-bar .sub {
      font-size: 9.5pt;
      color: #cbd5e1;
      margin: 0;
    }
    h2 {
      color: #0f2744;
      font-size: 12.5pt;
      border-bottom: 1.5px solid #cbd5e1;
      padding-bottom: 4px;
      margin: 18px 0 10px 0;
      page-break-after: avoid;
    }
    h3 {
      color: #1e3a5f;
      font-size: 10.5pt;
      margin: 12px 0 6px 0;
      page-break-after: avoid;
    }
    .grid {
      display: table;
      width: 100%;
      border-collapse: separate;
      border-spacing: 8px 0;
      margin: 0 -8px 14px -8px;
    }
    .kpi {
      display: table-cell;
      width: 25%;
      background: #f8fafc;
      border: 1px solid #cbd5e1;
      border-radius: 6px;
      padding: 10px 12px;
      vertical-align: top;
    }
    .kpi .label {
      font-size: 8pt;
      text-transform: uppercase;
      color: #475569;
      letter-spacing: 0.4px;
    }
    .kpi .num {
      font-size: 13.5pt;
      font-weight: 700;
      color: #0f2744;
      margin-top: 3px;
    }
    .kpi.savings .num {
      color: #15803d;
    }
    .banner {
      background: #fef3c7;
      border-left: 4px solid #d97706;
      padding: 10px 12px;
      margin: 12px 0;
      font-size: 9.5pt;
    }
    .sign-note {
      background: #eff6ff;
      border-left: 4px solid #1d4ed8;
      padding: 10px 12px;
      margin: 14px 0;
      font-size: 9.5pt;
    }
    table.data {
      width: 100%;
      border-collapse: collapse;
      margin: 8px 0 14px 0;
      font-size: 8.8pt;
    }
    table.data th {
      background: #0f2744;
      color: #ffffff;
      text-align: left;
      padding: 6px 8px;
      font-weight: 600;
    }
    table.data td {
      border-bottom: 1px solid #e2e8f0;
      padding: 6px 8px;
      vertical-align: top;
    }
    table.data tr:nth-child(even) td {
      background: #f8fafc;
    }
    .tag {
      display: inline-block;
      font-size: 7.5pt;
      font-weight: 600;
      padding: 1px 5px;
      border-radius: 3px;
      background: #e2e8f0;
      color: #334155;
    }
    .tag-weak {
      background: #fee2e2;
      color: #991b1b;
    }
    .url {
      font-size: 7.5pt;
      color: #475569;
      word-break: break-all;
    }
    ul, ol {
      margin: 6px 0 12px 18px;
      padding: 0;
    }
    li {
      margin-bottom: 5px;
    }
    .page-break {
      page-break-before: always;
    }
    pre.letter {
      white-space: pre-wrap;
      font-family: Georgia, "Times New Roman", serif;
      font-size: 9.5pt;
      line-height: 1.5;
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      padding: 14px;
      border-radius: 4px;
    }
    """


def _render_cover_letter_pdf(req: PacketRequest, include_affidavit: bool) -> bytes:
    res = req.result
    analysis = res.analysis
    owner = req.owner
    today_str = datetime.now(timezone.utc).strftime("%B %d, %Y")
    hearing_label = {
        "in_person": "In-person ARB hearing",
        "phone": "Telephone conference hearing",
        "affidavit": "Written affidavit (no attendance required)",
    }.get(owner.hearing_preference, owner.hearing_preference)

    homestead_html = ""
    if analysis.homestead_cap_flag and analysis.homestead_cap_note:
        homestead_html = f'<div class="banner"><strong>10% Homestead Cap Alert:</strong> {_esc(analysis.homestead_cap_note)}</div>'

    win_html = ""
    if res.war_room and res.war_room.verdict:
        v = res.war_room.verdict
        win_html = (
            f"<p><strong>War Room Assessment:</strong> Estimated hearing win probability "
            f"<strong>{v.win_probability_low}%–{v.win_probability_high}%</strong>. {_esc(v.reasoning)}</p>"
        )
    elif analysis.win_probability_band:
        win_html = f"<p><strong>Estimated Win Probability Band:</strong> {_esc(analysis.win_probability_band)}</p>"

    affidavit_row = (
        "<li><strong>Texas Comptroller Form 50-283</strong> — Property Owner's Affidavit of Evidence (editable fields; sign &amp; notarize before filing)</li>"
        if include_affidavit
        else ""
    )

    html_doc = f"""<!doctype html>
<html><head><meta charset="utf-8"><style>{_base_css()}</style></head>
<body>
  <div class="header-bar">
    <h1>PROPERTY TAX PROTEST FILING PACKET</h1>
    <p class="sub">Travis Central Appraisal District (TCAD) &bull; Prepared {today_str} &bull; Texas Tax Code Sec. 41.41 &amp; 41.43(b)(3)</p>
  </div>

  <table class="data">
    <tbody>
      <tr><td><strong>Property Address</strong></td><td>{_esc(res.subject.address)}</td><td><strong>TCAD Property ID</strong></td><td>{_esc(req.property_id or "See TCAD Notice")}</td></tr>
      <tr><td><strong>Property Owner</strong></td><td>{_esc(owner.full_name or "Property Owner")}</td><td><strong>Hearing Preference</strong></td><td>{_esc(hearing_label)}</td></tr>
      <tr><td><strong>Mailing Address</strong></td><td>{_esc(owner.mailing_address or res.subject.address)}</td><td><strong>Contact</strong></td><td>{_esc(owner.phone)} {_esc(owner.email)}</td></tr>
    </tbody>
  </table>

  <div class="grid">
    <div class="kpi"><div class="label">Proposed Value</div><div class="num">{_esc(_fmt_money(analysis.proposed_value))}</div></div>
    <div class="kpi"><div class="label">Indicated Value</div><div class="num">{_esc(_fmt_money(analysis.indicated_value))}</div></div>
    <div class="kpi"><div class="label">Requested Value</div><div class="num">{_esc(_fmt_money(analysis.requested_value))}</div></div>
    <div class="kpi savings"><div class="label">Est. Annual Savings</div><div class="num">{_esc(_fmt_money_cents(analysis.est_annual_savings))}</div></div>
  </div>

  {homestead_html}

  <h2>Cover Letter &amp; Executive Summary</h2>
  <p>To the Travis Central Appraisal District and Appraisal Review Board:</p>
  <p>{_esc(res.protest.summary)}</p>
  <p><strong>Statutory Grounds:</strong> {_esc(res.protest.grounds)}</p>
  {win_html}

  <h2>Packet Contents</h2>
  <ol>
    <li><strong>Cover Letter &amp; Executive Summary</strong> — Valuation summary and filing checklist</li>
    <li><strong>Official Texas Comptroller Form 50-132</strong> — Property Owner's Notice of Protest (editable PDF fields; signature intentionally left blank)</li>
    {affidavit_row}
    <li><strong>Evidence Exhibits A–F</strong> — Subject profile, comparable sales grid, deterministic math ledger, War Room / defect findings, hearing talking points, formal protest letter, and verified source index</li>
  </ol>

  <div class="sign-note">
    <strong>Before Filing:</strong> Review all pre-filled fields on Form 50-132, attach a copy of your official TCAD Notice of Appraised Value, and <strong>sign and date Form 50-132</strong> before submitting via the TCAD online portal or by mail.
  </div>
</body></html>"""
    return HTML(string=html_doc).write_pdf()


def _fill_form_50_132(req: PacketRequest) -> bytes:
    reader = PdfReader(str(FORM_50_132_PATH))
    writer = PdfWriter()
    writer.append(reader)

    res = req.result
    analysis = res.analysis
    owner = req.owner
    tax_year = str(datetime.now(timezone.utc).year)

    facts_parts = [
        f"Requested value: {_fmt_money(analysis.requested_value)} vs proposed {_fmt_money(analysis.proposed_value)}.",
    ]
    if analysis.median_price_per_sqft.value is not None:
        facts_parts.append(
            f"Median comp $/sqft: ${_fmt_val(analysis.median_price_per_sqft)} across {len(res.comps)} comparable sales."
        )
    if analysis.homestead_cap_flag and analysis.homestead_cap_note:
        facts_parts.append("Verify 10% homestead cap (Tex. Tax Code Sec. 23.23).")
    facts_parts.append("See attached SLEDGE Evidence Exhibits A-F.")

    field_values = {
        "Appraisal Districts Name": "Travis",
        "Tax Year": tax_year,
        "Appraisal District Account Number": req.property_id or "",
        "Name of Property Owner or Lessee": owner.full_name or "",
        "Mailing Address City State ZIP Code": owner.mailing_address or res.subject.address,
        "Phone Number area code and number": owner.phone or "",
        "Physical Address": res.subject.address,
        "Email Address": owner.email or "",
        "Mobile Number": owner.phone or "",
        "Reason for protest 1": "/Yes",
        "Opinion of property value": _fmt_money(analysis.requested_value) if analysis.requested_value.value is not None else "",
        "Appraisal districts value assigned to property": _fmt_money(analysis.proposed_value) if analysis.proposed_value.value is not None else "",
        "Facts to resolve protest": " ".join(facts_parts)[:600],
        "Do you request an informal conference": "/Yes",
        "ARB hearing": HEARING_PREF_MAP_50_132.get(owner.hearing_preference, "/In person"),
        "Electronic reminder": "/Yes, by email" if owner.email else "/No",
        "Certification and Signature": "/Property Owner",
        "Print Name of Property Owner or Authorized Representative": owner.full_name or "",
        # Signature and Date of Signature intentionally left blank for owner to sign
        "Date of Signature": "",
    }

    for page in writer.pages:
        writer.update_page_form_field_values(page, field_values, auto_regenerate=False)

    if "/AcroForm" in writer._root_object:
        writer._root_object["/AcroForm"][NameObject("/NeedAppearances")] = BooleanObject(True)

    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _fill_form_50_283(req: PacketRequest, evidence_pages: int) -> bytes:
    reader = PdfReader(str(FORM_50_283_PATH))
    writer = PdfWriter()
    writer.append(reader)

    res = req.result
    owner = req.owner
    tax_year = str(datetime.now(timezone.utc).year)

    field_values = {
        "Appraisal Districts County Name": "Travis",
        "Texas County name": "Travis",
        "Tax Year": tax_year,
        "ADAN": req.property_id or "",
        "Name of Property Owner or Lessee": owner.full_name or "",
        "Affiant Name": owner.full_name or "",
        "Affiant Name_2": owner.full_name or "",
        "Mailing Address City State ZIP Code": owner.mailing_address or res.subject.address,
        "Phone Number area code and number": owner.phone or "",
        "Email Address": owner.email or "",
        "Sect2-1": res.subject.address,
        "Reason for protest 1": "/Yes",
        "Sect4-1": str(evidence_pages),
        "sect7_4": str(evidence_pages),
        "Sect5-1": (
            f"Protesting market value ({_fmt_money(res.analysis.proposed_value)}) and unequal appraisal; "
            f"requesting {_fmt_money(res.analysis.requested_value)} based on attached comparable sales and evidence exhibits."
        ),
    }

    for page in writer.pages:
        writer.update_page_form_field_values(page, field_values, auto_regenerate=False)

    if "/AcroForm" in writer._root_object:
        writer._root_object["/AcroForm"][NameObject("/NeedAppearances")] = BooleanObject(True)

    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _render_evidence_packet_pdf(req: PacketRequest) -> bytes:
    res = req.result
    subj = res.subject
    analysis = res.analysis

    subject_rows = [
        ("Living Area (Sqft)", subj.sqft),
        ("Year Built", subj.year_built),
        ("Bedrooms", subj.beds),
        ("Bathrooms", subj.baths),
        ("Lot Size", subj.lot_size),
        ("TCAD Market Value", subj.tcad_market_value),
        ("TCAD Appraised Value", subj.tcad_appraised_value),
    ]
    subj_html = "".join(
        f"<tr><td><strong>{_esc(label)}</strong></td><td>{_esc(_fmt_val(v))}</td>"
        f'<td><span class="tag">{_esc(v.tag)}</span></td>'
        f'<td class="url">{_esc(v.source_url or v.note or "—")}</td></tr>'
        for label, v in subject_rows
    )

    comp_rows_html = ""
    for c in res.comps:
        weak_badge = (
            f'<span class="tag tag-weak">WEAK</span><div class="url">{_esc(c.weak_reason or "")}</div>'
            if c.weak
            else '<span class="tag">VERIFIED</span>'
        )
        comp_rows_html += (
            f"<tr>"
            f"<td><strong>{_esc(c.address)}</strong><div class='url'>{_esc(c.source_url)}</div></td>"
            f"<td>{_esc(c.sold_date or '—')}</td>"
            f"<td>{c.sqft:,.0f}</td>"
            f"<td>{_esc(c.beds if c.beds is not None else '—')} / {_esc(c.baths if c.baths is not None else '—')}</td>"
            f"<td>{_esc(_fmt_money(c.price))}</td>"
            f"<td>${c.price_per_sqft:,.2f}</td>"
            f"<td>{weak_badge}</td>"
            f"</tr>"
        )
    if not comp_rows_html:
        comp_rows_html = '<tr><td colspan="7">No verified comparable sales were available for this run.</td></tr>'

    math_rows = [
        ("Median Price / Sqft", _fmt_money_cents(analysis.median_price_per_sqft), analysis.median_price_per_sqft),
        ("Indicated Market Value", _fmt_money(analysis.indicated_value), analysis.indicated_value),
        ("Proposed Market Value", _fmt_money(analysis.proposed_value), analysis.proposed_value),
        ("Requested Market Value", _fmt_money(analysis.requested_value), analysis.requested_value),
        ("Combined Tax Rate", f"{float(analysis.tax_rate.value) * 100:.2f}%" if isinstance(analysis.tax_rate.value, (int, float)) else "—", analysis.tax_rate),
        ("Estimated Annual Savings", _fmt_money_cents(analysis.est_annual_savings), analysis.est_annual_savings),
    ]
    math_html = "".join(
        f"<tr><td><strong>{_esc(label)}</strong></td><td>{_esc(display)}</td>"
        f'<td><span class="tag">{_esc(v.tag)}</span></td>'
        f"<td>{_esc(v.formula or v.note or '—')}</td></tr>"
        for label, display, v in math_rows
    )

    war_room_html = ""
    if res.war_room:
        ev_rows = "".join(
            f"<tr><td><span class='tag'>{_esc(e.agent)}</span></td>"
            f"<td>{_esc(e.claim)}<div class='url'>\"{_esc(e.quote)}\" — {_esc(e.source_url)}</div></td>"
            f"<td>{_esc(e.value_impact)}</td>"
            f"<td>{e.judge_score if e.judge_score is not None else '—'}/3</td></tr>"
            for e in res.war_room.evidence
        )
        atk_rows = "".join(
            f"<tr><td><strong>{_esc(a.target_claim)}</strong><br/>{_esc(a.attack)}</td>"
            f"<td>{_esc(a.rebuttal or '—')}</td>"
            f"<td>{'Conceded' if a.conceded else 'Rebutted'}</td></tr>"
            for a in res.war_room.attacks
        )
        war_room_html = f"""
        <h2 class="page-break">Exhibit D — War Room Evidence, Defects &amp; TCAD Rebuttals</h2>
        <p><strong>Case Strategy:</strong> {_esc(res.war_room.plan)}</p>
        <p><strong>Judge Verdict:</strong> Win probability {res.war_room.verdict.win_probability_low}%–{res.war_room.verdict.win_probability_high}%. {_esc(res.war_room.verdict.reasoning)}</p>
        <h3>Verified Evidence Log</h3>
        <table class="data">
          <thead><tr><th>Agent</th><th>Claim &amp; Verbatim Quote</th><th>Impact</th><th>Score</th></tr></thead>
          <tbody>{ev_rows or '<tr><td colspan="4">No War Room evidence items logged.</td></tr>'}</tbody>
        </table>
        <h3>TCAD Red-Team Attacks &amp; Rebuttals</h3>
        <table class="data">
          <thead><tr><th>TCAD Attack</th><th>Homeowner Rebuttal</th><th>Outcome</th></tr></thead>
          <tbody>{atk_rows or '<tr><td colspan="3">No attacks recorded.</td></tr>'}</tbody>
        </table>
        """
    elif res.defects:
        defects_li = "".join(f"<li>{_esc(d)}</li>" for d in res.defects)
        war_room_html = f"<h2>Exhibit D — Property Defects &amp; Market Factors</h2><ul>{defects_li}</ul>"

    talking_points_html = "".join(f"<li>{_esc(tp)}</li>" for tp in res.protest.talking_points)
    verifier_html = (
        "".join(f"<li>{_esc(i)}</li>" for i in res.verifier_issues)
        if res.verifier_issues
        else "<li>No verifier discrepancies flagged.</li>"
    )
    sources_html = "".join(
        f"<li><strong>{_esc(s.title)}</strong> — <span class='url'>{_esc(s.url)}</span></li>"
        for s in res.sources
    )

    html_doc = f"""<!doctype html>
<html><head><meta charset="utf-8"><style>{_base_css()}</style></head>
<body>
  <div class="header-bar">
    <h1>EVIDENCE PACKET — EXHIBITS A–F</h1>
    <p class="sub">{_esc(res.subject.address)} &bull; TCAD Property ID: {_esc(req.property_id or "See Notice")}</p>
  </div>

  <h2>Exhibit A — Subject Property Profile</h2>
  <table class="data">
    <thead><tr><th>Attribute</th><th>Value</th><th>Tag</th><th>Source / Note</th></tr></thead>
    <tbody>{subj_html}</tbody>
  </table>

  <h2>Exhibit B — Comparable Sales Grid</h2>
  <table class="data">
    <thead><tr><th>Address &amp; Source</th><th>Sold Date</th><th>Sqft</th><th>Bed/Bath</th><th>Sale Price</th><th>$/Sqft</th><th>Status</th></tr></thead>
    <tbody>{comp_rows_html}</tbody>
  </table>

  <h2>Exhibit C — Deterministic Valuation &amp; Savings Ledger</h2>
  <table class="data">
    <thead><tr><th>Metric</th><th>Value</th><th>Tag</th><th>Formula / Source</th></tr></thead>
    <tbody>{math_html}</tbody>
  </table>

  {war_room_html}

  <h2 class="page-break">Exhibit E — Informal Hearing Talking Points &amp; Protest Letter</h2>
  <h3>5 Hearing Talking Points</h3>
  <ol>{talking_points_html}</ol>
  <h3>Formal Protest Letter</h3>
  <pre class="letter">{_esc(res.protest.full_text_markdown)}</pre>

  <h2>Exhibit F — Verification Notes &amp; Source Index</h2>
  <h3>Verifier Notes</h3>
  <ul>{verifier_html}</ul>
  <h3>Filing Instructions</h3>
  <p>{_esc(res.protest.how_to_file)}</p>
  <h3>Cited Sources</h3>
  <ol>{sources_html}</ol>
</body></html>"""
    return HTML(string=html_doc).write_pdf()


def build_filing_packet(req: PacketRequest) -> tuple[bytes, PacketResponse]:
    """Build merged filing packet PDF: Cover Letter + editable Form 50-132 (+ Form 50-283 if affidavit) + Evidence Exhibits."""
    include_affidavit = req.owner.hearing_preference == "affidavit"

    cover_bytes = _render_cover_letter_pdf(req, include_affidavit=include_affidavit)
    evidence_bytes = _render_evidence_packet_pdf(req)

    cover_reader = PdfReader(io.BytesIO(cover_bytes))
    evidence_reader = PdfReader(io.BytesIO(evidence_bytes))

    form_132_bytes = _fill_form_50_132(req)
    form_132_reader = PdfReader(io.BytesIO(form_132_bytes))

    form_283_reader: Optional[PdfReader] = None
    if include_affidavit and FORM_50_283_PATH.exists():
        form_283_bytes = _fill_form_50_283(req, evidence_pages=len(evidence_reader.pages))
        form_283_reader = PdfReader(io.BytesIO(form_283_bytes))

    writer = PdfWriter()
    # Append Form 50-132 with full AcroForm preservation; place Cover Letter first
    writer.append(cover_reader)
    writer.append(form_132_reader)
    if form_283_reader is not None:
        writer.append(form_283_reader)
    writer.append(evidence_reader)

    if "/AcroForm" in writer._root_object:
        writer._root_object["/AcroForm"][NameObject("/NeedAppearances")] = BooleanObject(True)

    merged_buf = io.BytesIO()
    writer.write(merged_buf)
    merged_bytes = merged_buf.getvalue()

    sections: list[PacketSection] = [
        PacketSection(
            title="Cover letter & executive summary",
            pages=len(cover_reader.pages),
            description="Addressed to Travis Central Appraisal District",
        ),
        PacketSection(
            title="Form 50-132 (Notice of Protest)",
            pages=len(form_132_reader.pages),
            description="Official Texas Comptroller form with editable fields (signature left blank)",
        ),
    ]
    if form_283_reader is not None:
        sections.append(
            PacketSection(
                title="Form 50-283 (Property Owner's Affidavit of Evidence)",
                pages=len(form_283_reader.pages),
                description="Official Texas Comptroller affidavit for hearing-free submission",
            )
        )
    sections.append(
        PacketSection(
            title="Evidence Exhibits A-F",
            pages=len(evidence_reader.pages),
            description="Subject profile, comparable sales grid, math ledger, War Room evidence, talking points & citations",
        )
    )

    total_pages = sum(s.pages for s in sections)
    slug = re.sub(r"[^a-z0-9]+", "-", (req.property_id or req.result.subject.address or "tcad").lower()).strip("-")[:40]
    filename = f"sledge-protest-packet-{slug or 'tcad'}.pdf"

    response = PacketResponse(
        filename=filename,
        total_pages=total_pages,
        sections=sections,
        pdf_url=None,
        pdf_base64=base64.b64encode(merged_bytes).decode("ascii"),
        note="Sign and date Form 50-132 before filing.",
    )
    return merged_bytes, response


def build_deadline_ics(
    address: str = "",
    deadline: Optional[str] = None,
    property_id: Optional[str] = None,
) -> str:
    """Build RFC 5545 .ics calendar reminder for the Travis County property tax protest deadline."""
    clean_date = ""
    if deadline:
        m = re.search(r"(\d{4})-?(\d{2})-?(\d{2})", deadline)
        if m:
            clean_date = f"{m.group(1)}{m.group(2)}{m.group(3)}"
    if not clean_date:
        now = datetime.now(timezone.utc)
        year = now.year + 1 if (now.month, now.day) > (5, 15) else now.year
        clean_date = f"{year}0515"

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    uid_slug = re.sub(r"[^a-z0-9]", "", (property_id or address or "tcad").lower())[:24] or "tcad"
    summary_addr = address.strip() or "Travis County Property"
    desc_parts = [
        f"File your Travis County property tax protest for {summary_addr}.",
        f"TCAD Property ID: {property_id}." if property_id else "",
        "File online at https://www.traviscad.org/e-file/ or mail Form 50-132 to Travis Central Appraisal District.",
    ]
    description = " ".join(p for p in desc_parts if p).replace("\n", " ")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SLEDGE//Travis County Protest//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:sledge-{uid_slug}-{clean_date}@sledge.local",
        f"DTSTAMP:{stamp}",
        f"DTSTART;VALUE=DATE:{clean_date}",
        f"DTEND;VALUE=DATE:{clean_date}",
        f"SUMMARY:TCAD Property Tax Protest Deadline - {summary_addr}",
        f"DESCRIPTION:{description}",
        "BEGIN:VALARM",
        "TRIGGER:-P7D",
        "ACTION:DISPLAY",
        f"DESCRIPTION:7 days left to file TCAD protest for {summary_addr}",
        "END:VALARM",
        "END:VEVENT",
        "END:VCALENDAR",
        "",
    ]
    return "\r\n".join(lines)
