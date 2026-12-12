import second from "@/mocks/second-case.json";
import secondEvents from "@/mocks/second-events.json";
import sequence from "@/mocks/agent-events.json";
import type {
  MailSendRequest,
  MailSendResponse,
  PacketRequest,
  PacketResponse,
  SledgeRequest,
  StreamEvent,
  Step,
} from "./types";
import sample from "@/mocks/sample-result.json";
import type { SledgeResult } from "./types";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");
export const USE_MOCK = process.env.NEXT_PUBLIC_USE_MOCK === "1";

type Handler = (e: StreamEvent) => void;

const sleep = (ms: number, signal?: AbortSignal) =>
  new Promise<void>((res, rej) => {
    const t = setTimeout(() => { signal?.removeEventListener("abort", abort); res(); }, ms);
    function abort() {
      clearTimeout(t);
      rej(new DOMException("Aborted", "AbortError"));
    }
    signal?.addEventListener("abort", abort, {once:true});
  });

const MOCK_STEPS: [Step, string, number][] = [
  ["subject", "Looking up the property on Travis Central Appraisal District", 1200],
  ["subject", "Found 1,620 sqft, built 1954, 3 bed / 2 bath", 900],
  ["comps", "Searching recent sales within 1 mile", 1400],
  ["comps", "Found 6 comparable sales from Redfin and Zillow", 1000],
  ["math", "Computing $/sqft and median for 6 comps", 1100],
  ["verify", "Recomputing every number and checking source links", 1300],
  ["draft", "Writing your protest letter with citations", 1500],
];

async function playMock(req: SledgeRequest, onEvent: Handler, signal?: AbortSignal) {
  if (req.address.trim().toLowerCase() === "error") {
    await sleep(800, signal);
    onEvent({ type: "progress", step: "subject", message: "Looking up the property" });
    await sleep(800, signal);
    onEvent({ type: "error", message: "We couldn't find that address in Travis County records." });
    return;
  }
  if(req.mode==="agent"){
    for(const event of req.demo==="2"?secondEvents:sequence){
      onEvent(event as StreamEvent);
      await sleep(event.action==="attack"?400:270,signal);
    }
  } else for (const [step, message, ms] of MOCK_STEPS) {
    onEvent({ type: "progress", step, message });
    await sleep(ms, signal);
  }
  const data = JSON.parse(JSON.stringify(req.demo==="2"?second:sample)) as SledgeResult;
  if(req.mode!=="agent") delete data.war_room;
  onEvent({ type: "result", data });
}

/** Parse an NDJSON stream. Buffers partial lines across chunks. */
async function readNdjson(body: ReadableStream<Uint8Array>, onEvent: Handler) {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  const flush = (line: string) => {
    const t = line.trim();
    if (!t) return;
    try {
      onEvent(JSON.parse(t) as StreamEvent);
    } catch {
      console.warn("Skipping bad NDJSON line", t);
    }
  };
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let i: number;
    while ((i = buf.indexOf("\n")) >= 0) {
      flush(buf.slice(0, i));
      buf = buf.slice(i + 1);
    }
  }
  buf += decoder.decode();
  flush(buf);
}

export async function runSledge(req: SledgeRequest, onEvent: Handler, signal?: AbortSignal) {
  if (USE_MOCK) return playMock(req, onEvent, signal);

  let sawTerminal = false;
  const wrapped: Handler = (e) => {
    if (e.type === "result" || e.type === "error") sawTerminal = true;
    onEvent(e);
  };

  let res: Response;
  try {
    res = await fetch(`${API_URL}/api/sledge`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/x-ndjson" },
      body: JSON.stringify(req),
      signal,
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    onEvent({ type: "error", message: `Can't reach the SLEDGE server at ${API_URL}. Is it running?` });
    return;
  }
  if (!res.ok || !res.body) {
    let detail = "";
    try { detail = (await res.text()).slice(0, 200); } catch {}
    onEvent({ type: "error", message: `Server error ${res.status}${detail ? `: ${detail}` : ""}` });
    return;
  }
  await readNdjson(res.body, wrapped);
  if (!sawTerminal) onEvent({ type: "error", message: "The server closed the connection before finishing." });
}

function escapePdfText(s: string): string {
  return s.replace(/\\/g, "\\\\").replace(/\(/g, "\\(").replace(/\)/g, "\\)");
}

/** Build a valid minimal single-page PDF in memory for mock mode preview & download. */
function buildMockPdfBase64(req: PacketRequest, sections: { title: string; pages: number }[]): string {
  const lines = [
    "SLEDGE - OFFICIAL PROTEST FILING PACKET (MOCK PREVIEW)",
    `Property: ${req.result.subject.address}`,
    `TCAD Property ID: ${req.property_id || "Pending entry"}`,
    `Owner: ${req.owner.full_name || "Property Owner"}`,
    `Hearing Preference: ${req.owner.hearing_preference.replace("_", " ")}`,
    "------------------------------------------------------------",
    "INCLUDED DOCUMENTS:",
    ...sections.map((s, i) => `${i + 1}. ${s.title} (${s.pages} ${s.pages === 1 ? "page" : "pages"})`),
    "------------------------------------------------------------",
    "REMINDER: Sign and date Form 50-132 before filing.",
  ];

  const streamOps = [
    "BT",
    "/F1 11 Tf",
    "54 740 Td",
    "16 TL",
    ...lines.map((line, idx) => `${idx === 0 ? "" : "T* "}(${escapePdfText(line)}) Tj`),
    "ET",
  ].join("\n");

  const objs: string[] = [
    "1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
    "2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
    "3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
    "4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    `5 0 obj\n<< /Length ${streamOps.length} >>\nstream\n${streamOps}\nendstream\nendobj\n`,
  ];

  let pdf = "%PDF-1.4\n";
  const offsets: number[] = [0];
  for (const obj of objs) {
    offsets.push(pdf.length);
    pdf += obj;
  }
  const xrefPos = pdf.length;
  pdf += `xref\n0 ${objs.length + 1}\n0000000000 65535 f \n`;
  for (let i = 1; i <= objs.length; i++) {
    pdf += `${String(offsets[i]).padStart(10, "0")} 00000 n \n`;
  }
  pdf += `trailer\n<< /Size ${objs.length + 1} /Root 1 0 R >>\nstartxref\n${xrefPos}\n%%EOF\n`;

  return typeof window !== "undefined" ? window.btoa(pdf) : "";
}

export async function generatePacket(req: PacketRequest): Promise<PacketResponse> {
  if (USE_MOCK) {
    await sleep(600);
    const isAffidavit = req.owner.hearing_preference === "affidavit";
    const sections = [
      { title: "Cover letter & executive summary", pages: 1, description: "Addressed to Travis Central Appraisal District" },
      { title: "Form 50-132 (Notice of Protest)", pages: 2, description: "Pre-filled Texas Comptroller protest form" },
      ...(isAffidavit
        ? [{ title: "Form 50-283 (Property Owner's Affidavit of Evidence)", pages: 2, description: "Sworn affidavit for hearing-free submission" }]
        : []),
      { title: "Evidence Exhibits A-F", pages: 6, description: "Subject profile, comparable sales grid, math ledger, verifier log & citations" },
    ];
    const total_pages = sections.reduce((sum, s) => sum + s.pages, 0);
    return {
      filename: `sledge-protest-packet-${(req.property_id || "tcad").replace(/[^a-z0-9]/gi, "")}.pdf`,
      total_pages,
      sections,
      pdf_base64: buildMockPdfBase64(req, sections),
      note: "Sign and date Form 50-132 before filing.",
    };
  }

  const res = await fetch(`${API_URL}/api/packet`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  if (!res.ok) {
    let detail = "";
    try { detail = (await res.text()).slice(0, 200); } catch {}
    throw new Error(`Packet generation failed (${res.status})${detail ? `: ${detail}` : ""}`);
  }
  const contentType = res.headers.get("content-type") || "";
  if (contentType.includes("application/pdf")) {
    const blob = await res.blob();
    const pdf_url = URL.createObjectURL(blob);
    const isAffidavit = req.owner.hearing_preference === "affidavit";
    const sections = [
      { title: "Cover letter", pages: 1 },
      { title: "Form 50-132", pages: 2 },
      ...(isAffidavit ? [{ title: "Form 50-283", pages: 2 }] : []),
      { title: "Evidence Exhibits A-F", pages: 6 },
    ];
    return {
      filename: `sledge-protest-packet.pdf`,
      total_pages: sections.reduce((s, x) => s + x.pages, 0),
      sections,
      pdf_url,
      note: "Sign and date Form 50-132 before filing.",
    };
  }
  return (await res.json()) as PacketResponse;
}

export async function downloadDeadlineIcs(params: {
  address: string;
  deadlineDate?: string | null;
  propertyId?: string;
}): Promise<void> {
  if (USE_MOCK) {
    const iso = (params.deadlineDate || "2027-05-15").replace(/-/g, "");
    const ics = [
      "BEGIN:VCALENDAR",
      "VERSION:2.0",
      "PRODID:-//SLEDGE//Travis County Protest//EN",
      "BEGIN:VEVENT",
      `DTSTART;VALUE=DATE:${iso}`,
      `DTEND;VALUE=DATE:${iso}`,
      `SUMMARY:TCAD Property Tax Protest Deadline - ${params.address}`,
      `DESCRIPTION:File your Travis County property tax protest for ${params.address}${params.propertyId ? ` (Property ID: ${params.propertyId})` : ""}.`,
      "END:VEVENT",
      "END:VCALENDAR",
    ].join("\r\n");
    const url = URL.createObjectURL(new Blob([ics], { type: "text/calendar;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "tcad-protest-deadline.ics";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    return;
  }

  const qs = new URLSearchParams();
  if (params.address) qs.set("address", params.address);
  if (params.deadlineDate) qs.set("deadline", params.deadlineDate);
  if (params.propertyId) qs.set("property_id", params.propertyId);
  const res = await fetch(`${API_URL}/api/packet/ics?${qs.toString()}`);
  if (!res.ok) {
    throw new Error(`Calendar download failed (${res.status})`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "tcad-protest-deadline.ics";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function sendPacketByMail(req: MailSendRequest): Promise<MailSendResponse> {
  if (USE_MOCK) {
    await sleep(650);
    if (!req.signature_confirmed) {
      throw new Error("Please confirm authorization before mailing your protest packet.");
    }
    const id = Math.random().toString(16).slice(2, 12).toUpperCase();
    const delivery = new Date(Date.now() + 5 * 86_400_000).toISOString().slice(0, 10);
    return {
      status: "dry_run",
      provider: "dry_run",
      letter_id: `ltr_mock_${id.toLowerCase()}`,
      tracking_number: `MOCK-USPS-${id}`,
      mail_class: req.mail_class,
      recipient_address:
        req.recipient_address ||
        "Travis Central Appraisal District, P.O. Box 149012, Austin, TX 78714-9012",
      return_address: req.owner.mailing_address || req.result.subject?.address || "",
      total_pages: req.owner.hearing_preference === "affidavit" ? 13 : 10,
      expected_delivery_date: delivery,
      preview_url: null,
      note: "Mock mode preview. Disable mock mode and set LOB_API_KEY on the backend to dispatch physical USPS Certified Mail.",
    };
  }

  const res = await fetch(`${API_URL}/api/packet/mail`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  if (!res.ok) {
    let detail = "";
    try {
      const errJson = await res.json();
      detail = errJson?.detail || JSON.stringify(errJson);
    } catch {
      try {
        detail = (await res.text()).slice(0, 200);
      } catch {}
    }
    throw new Error(detail || `Mail dispatch failed (${res.status})`);
  }
  return (await res.json()) as MailSendResponse;
}

