"use client";

import { useEffect, useMemo, useState } from "react";
import Card from "./Card";
import { downloadDeadlineIcs, generatePacket, sendPacketByMail } from "@/lib/api";
import { fmtValue, money, num } from "@/lib/format";
import type {
  FilingDeskItem,
  HearingPreference,
  MailClass,
  MailSendResponse,
  PacketResponse,
  PacketSection,
  SledgeResult,
} from "@/lib/types";

const STEPS = [
  { id: 1, short: "Property", title: "Confirm your property" },
  { id: 2, short: "Your info", title: "Your info" },
  { id: 3, short: "Review", title: "Review your case" },
  { id: 4, short: "Packet", title: "Get your filing packet" },
  { id: 5, short: "File it", title: "File it" },
] as const;

const HEARING_OPTIONS: {
  id: HearingPreference;
  title: string;
  desc: string;
}[] = [
  {
    id: "in_person",
    title: "In person",
    desc: "Appear before the Appraisal Review Board panel at the TCAD office.",
  },
  {
    id: "phone",
    title: "Phone",
    desc: "Join your ARB hearing by telephone without traveling to TCAD.",
  },
  {
    id: "affidavit",
    title: "Affidavit only (no hearing attendance)",
    desc: "Submit sworn written evidence via Form 50-283 with no live hearing.",
  },
];

const NEXT_STEPS_TIMELINE = [
  "Protest filed",
  "TCAD may offer a settlement or informal meeting",
  "Hearing notice arrives at least 15 days before",
  "Request the district's evidence",
  "Hearing (practice in Sparring Mode)",
  "Decision letter",
];

function extractDeskField(
  item: FilingDeskItem | string | null | undefined,
  fallbackSource?: string | null
): { value: string | null; sourceUrl: string | null; note: string | null } {
  if (!item) return { value: null, sourceUrl: fallbackSource ?? null, note: null };
  if (typeof item === "string") {
    const trimmed = item.trim();
    return { value: trimmed || null, sourceUrl: fallbackSource ?? null, note: null };
  }
  const trimmed = item.value?.trim() || null;
  return {
    value: trimmed,
    sourceUrl: item.source_url || fallbackSource || null,
    note: item.note || null,
  };
}

function initialPropertyId(result: SledgeResult): string {
  if (result.filing_desk?.property_id) return result.filing_desk.property_id;
  const pid = result.subject?.property_id;
  if (!pid) return "";
  if (typeof pid === "string") return pid;
  return pid.value !== null && pid.value !== undefined ? String(pid.value) : "";
}

function formatDeadlineCountdown(rawDate: string | null): {
  label: string;
  daysLeft: number | null;
} | null {
  if (!rawDate) return null;
  const parsed = new Date(rawDate.length === 10 ? `${rawDate}T12:00:00` : rawDate);
  if (isNaN(parsed.getTime())) {
    return { label: rawDate, daysLeft: null };
  }
  const label = parsed.toLocaleDateString("en-US", {
    month: "long",
    day: "numeric",
    year: "numeric",
  });
  const now = new Date();
  const todayUtc = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  const targetUtc = Date.UTC(parsed.getFullYear(), parsed.getMonth(), parsed.getDate());
  const daysLeft = Math.ceil((targetUtc - todayUtc) / (1000 * 60 * 60 * 24));
  return { label, daysLeft };
}

function base64ToBlobUrl(b64: string): string | null {
  try {
    const bin = window.atob(b64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) {
      bytes[i] = bin.charCodeAt(i);
    }
    return URL.createObjectURL(new Blob([bytes], { type: "application/pdf" }));
  } catch {
    return null;
  }
}

function FallbackTcadLink() {
  return (
    <a
      href="https://traviscad.org"
      target="_blank"
      rel="noreferrer"
      className="font-medium text-steel underline decoration-steel/40 underline-offset-2 hover:text-navy"
    >
      Check traviscad.org ↗
    </a>
  );
}

function SourceCitation({ url }: { url: string | null }) {
  if (!url) return null;
  return (
    <a
      href={url}
      target="_blank"
      rel="noreferrer"
      className="inline-flex items-center gap-1 text-xs text-steel underline decoration-steel/40 underline-offset-2 hover:text-navy"
    >
      Source ↗
    </a>
  );
}

export default function FileItWizard({ result }: { result: SledgeResult }) {
  const [step, setStep] = useState<number>(1);
  const [propertyId, setPropertyId] = useState<string>(() => initialPropertyId(result));
  const [showPidTip, setShowPidTip] = useState(false);

  const [fullName, setFullName] = useState("");
  const [mailingAddress, setMailingAddress] = useState(result.subject?.address ?? "");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [hearingPref, setHearingPref] = useState<HearingPreference>("in_person");

  const [packet, setPacket] = useState<PacketResponse | null>(null);
  const [packetLoading, setPacketLoading] = useState(false);
  const [packetError, setPacketError] = useState<string | null>(null);
  const [pdfBlobUrl, setPdfBlobUrl] = useState<string | null>(null);
  const [icsError, setIcsError] = useState<string | null>(null);

  const [mailClass, setMailClass] = useState<MailClass>("certified_return_receipt");
  const [mailConfirmed, setMailConfirmed] = useState(false);
  const [mailLoading, setMailLoading] = useState(false);
  const [mailError, setMailError] = useState<string | null>(null);
  const [mailReceipt, setMailReceipt] = useState<MailSendResponse | null>(null);

  const storageKey = useMemo(
    () => `sledge:filed:${(result.subject?.address || "property").toLowerCase().trim()}`,
    [result.subject?.address]
  );
  const [confirmationInput, setConfirmationInput] = useState("");
  const [savedConfirmation, setSavedConfirmation] = useState<string | null>(null);

  useEffect(() => {
    try {
      const existing = window.localStorage.getItem(storageKey);
      if (existing) {
        setSavedConfirmation(existing);
        setConfirmationInput(existing);
      }
    } catch {
      // Ignore storage access failures in restricted environments
    }
  }, [storageKey]);

  useEffect(() => {
    if (!packet?.pdf_base64) {
      setPdfBlobUrl(null);
      return;
    }
    const url = base64ToBlobUrl(packet.pdf_base64);
    setPdfBlobUrl(url);
    return () => {
      if (url) URL.revokeObjectURL(url);
    };
  }, [packet?.pdf_base64]);

  const previewPdfUrl = packet?.pdf_url || pdfBlobUrl;

  const desk = result.filing_desk;
  const onlinePortal = extractDeskField(
    desk?.online_protest_url,
    desk?.online_protest_source_url || desk?.source_url
  );
  const mailAddress = extractDeskField(
    desk?.mailing_address,
    desk?.mailing_address_source_url || desk?.source_url
  );
  const deadlineField = extractDeskField(
    desk?.deadline ?? desk?.deadline_date ?? null,
    desk?.deadline_source_url || desk?.source_url
  );
  const deadlineInfo = formatDeadlineCountdown(deadlineField.value);

  const topComps = useMemo(() => {
    const comps = result.comps ?? [];
    const sorted = [...comps].sort((a, b) => Number(a.weak) - Number(b.weak));
    return sorted.slice(0, 3);
  }, [result.comps]);

  const topDefects = useMemo(() => {
    if (result.defects && result.defects.length > 0) return result.defects.slice(0, 3);
    if (result.verifier_issues && result.verifier_issues.length > 0) {
      return result.verifier_issues.slice(0, 3);
    }
    return (result.protest?.talking_points ?? []).slice(0, 3);
  }, [result.defects, result.verifier_issues, result.protest?.talking_points]);

  const winBand = useMemo(() => {
    const verdict = result.war_room?.verdict;
    if (
      verdict &&
      typeof verdict.win_probability_low === "number" &&
      typeof verdict.win_probability_high === "number"
    ) {
      return `${verdict.win_probability_low}%–${verdict.win_probability_high}%`;
    }
    if (result.analysis?.win_probability_band) return result.analysis.win_probability_band;
    const strongCount = (result.comps ?? []).filter((c) => !c.weak).length;
    if (!result.analysis?.worth_filing) return "Low (< 25%)";
    if (strongCount >= 4) return "High (65%–80%)";
    if (strongCount >= 2) return "Moderate (45%–65%)";
    return "Fair (30%–50%)";
  }, [result.war_room?.verdict, result.analysis, result.comps]);

  const defaultPacketSections = useMemo<PacketSection[]>(() => {
    return [
      { title: "Cover letter", pages: 1 },
      { title: "Form 50-132 (Notice of Protest)", pages: 2 },
      ...(hearingPref === "affidavit"
        ? [{ title: "Form 50-283 (Affidavit of Evidence)", pages: 2 }]
        : []),
      { title: "Evidence Exhibits A-F", pages: 6 },
    ];
  }, [hearingPref]);

  async function handleGeneratePacket() {
    setPacketLoading(true);
    setPacketError(null);
    try {
      const resp = await generatePacket({
        property_id: propertyId.trim(),
        owner: {
          full_name: fullName.trim(),
          mailing_address: mailingAddress.trim(),
          phone: phone.trim(),
          email: email.trim(),
          hearing_preference: hearingPref,
        },
        result,
      });
      setPacket(resp);
    } catch (err) {
      setPacketError((err as Error).message || "Could not generate packet.");
    } finally {
      setPacketLoading(false);
    }
  }

  function handleDownloadPdf() {
    if (!previewPdfUrl) return;
    const a = document.createElement("a");
    a.href = previewPdfUrl;
    a.download = packet?.filename || "sledge-protest-packet.pdf";
    a.click();
  }

  async function handleAddToCalendar() {
    setIcsError(null);
    try {
      await downloadDeadlineIcs({
        address: result.subject?.address ?? "",
        deadlineDate: deadlineField.value,
        propertyId: propertyId.trim() || undefined,
      });
    } catch (err) {
      setIcsError((err as Error).message || "Could not download calendar invite.");
    }
  }

  async function handleSendMailDirect() {
    setMailLoading(true);
    setMailError(null);
    try {
      const resp = await sendPacketByMail({
        property_id: propertyId.trim(),
        owner: {
          full_name: fullName.trim(),
          mailing_address: mailingAddress.trim(),
          phone: phone.trim(),
          email: email.trim(),
          hearing_preference: hearingPref,
        },
        result,
        recipient_address: mailAddress.value,
        mail_class: mailClass,
        signature_confirmed: mailConfirmed,
      });
      setMailReceipt(resp);
      if (resp.status === "queued" && resp.tracking_number) {
        setSavedConfirmation(resp.tracking_number);
        setConfirmationInput(resp.tracking_number);
        try {
          window.localStorage.setItem(storageKey, resp.tracking_number);
        } catch {
          // Ignore storage failures
        }
      }
    } catch (err) {
      setMailError(err instanceof Error ? err.message : "Could not send certified mail.");
    } finally {
      setMailLoading(false);
    }
  }

  function handleSaveConfirmation(e: React.FormEvent) {
    e.preventDefault();
    const cleaned = confirmationInput.trim();
    if (!cleaned) return;
    try {
      window.localStorage.setItem(storageKey, cleaned);
    } catch {
      // Ignore storage write errors
    }
    setSavedConfirmation(cleaned);
  }

  function handleClearConfirmation() {
    try {
      window.localStorage.removeItem(storageKey);
    } catch {
      // Ignore storage remove errors
    }
    setSavedConfirmation(null);
  }

  return (
    <div className="no-print" id="file-your-protest">
      <Card
        eyebrow="FILE YOUR PROTEST"
        title="Guided filing workflow"
        actions={
          <span className="rounded-full bg-navy/5 px-3 py-1 text-xs font-semibold text-navy">
            Step {step} of {STEPS.length}
          </span>
        }
      >
        {/* Progress rail */}
        <nav aria-label="Filing steps" className="mb-7">
          <ol className="grid grid-cols-5 gap-2">
            {STEPS.map((s) => {
              const active = s.id === step;
              const done = s.id < step || (s.id === 5 && Boolean(savedConfirmation));
              return (
                <li key={s.id}>
                  <button
                    type="button"
                    onClick={() => setStep(s.id)}
                    aria-current={active ? "step" : undefined}
                    className={`group flex w-full flex-col items-start rounded-lg border px-2.5 py-2 text-left transition sm:px-3 ${
                      active
                        ? "border-navy bg-navy text-white shadow-sm"
                        : done
                        ? "border-emerald-200 bg-emerald-50/70 text-emerald-900 hover:border-emerald-300"
                        : "border-slate-200 bg-slate-50/60 text-slate-600 hover:border-steel/50 hover:text-navy"
                    }`}
                  >
                    <div className="flex w-full items-center justify-between gap-1">
                      <span
                        className={`text-[10px] font-bold uppercase tracking-wider ${
                          active ? "text-[#a9bfdd]" : done ? "text-emerald-700" : "text-slate-400"
                        }`}
                      >
                        0{s.id}
                      </span>
                      {done && !active && (
                        <span className="text-xs font-bold text-emerald-600" aria-hidden>
                          ✓
                        </span>
                      )}
                    </div>
                    <span className="mt-0.5 truncate text-xs font-semibold sm:text-sm">
                      {s.short}
                    </span>
                  </button>
                </li>
              );
            })}
          </ol>
        </nav>

        {/* STEP 1: Confirm your property */}
        {step === 1 && (
          <div className="space-y-5">
            <div>
              <h3 className="font-serif text-lg font-semibold text-navy">
                1. Confirm your property
              </h3>
              <p className="mt-1 text-sm text-slate-600">
                Verify your address, TCAD Property ID, and valuation numbers before preparing your filing packet.
              </p>
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-4">
              <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-steel">
                Subject address
              </div>
              <div className="mt-1 font-serif text-lg font-semibold text-navy">
                {result.subject?.address || "—"}
              </div>
            </div>

            <div>
              <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                <label
                  htmlFor="tcad-property-id"
                  className="text-xs font-semibold uppercase tracking-wide text-slate-600"
                >
                  TCAD Property ID
                </label>
                <button
                  type="button"
                  onClick={() => setShowPidTip((v) => !v)}
                  className="text-xs font-medium text-steel underline decoration-steel/40 underline-offset-2 hover:text-navy"
                >
                  Where do I find this?
                </button>
              </div>
              <input
                id="tcad-property-id"
                type="text"
                value={propertyId}
                onChange={(e) => setPropertyId(e.target.value)}
                placeholder="e.g. 234567"
                className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-navy placeholder:text-slate-400 focus:border-steel focus:outline-none focus:ring-2 focus:ring-steel/30"
              />
              {showPidTip && (
                <div className="mt-2 rounded-lg border border-steel/30 bg-steel-50/70 px-3.5 py-2.5 text-xs text-navy">
                  Your TCAD Property ID is printed near the top right of your annual Notice of Appraised Value (also searchable on{" "}
                  <a
                    href="https://traviscad.org"
                    target="_blank"
                    rel="noreferrer"
                    className="font-semibold underline"
                  >
                    traviscad.org
                  </a>
                  ).
                </div>
              )}
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="rounded-lg border border-slate-200 bg-white p-4">
                <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-500">
                  Proposed value
                </div>
                <div className="mt-1 font-serif text-2xl font-semibold text-navy">
                  {fmtValue(result.analysis?.proposed_value, "money")}
                </div>
              </div>
              <div className="rounded-lg border border-steel/30 bg-steel-50/50 p-4">
                <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-steel">
                  Requested value
                </div>
                <div className="mt-1 font-serif text-2xl font-semibold text-navy">
                  {fmtValue(result.analysis?.requested_value, "money")}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* STEP 2: Your info */}
        {step === 2 && (
          <div className="space-y-5">
            <div>
              <h3 className="font-serif text-lg font-semibold text-navy">2. Your info</h3>
              <p className="mt-1 text-sm text-slate-600">
                Used to pre-fill Form 50-132 and your cover letter. Nothing is filed until you submit it yourself.
              </p>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <label className="block sm:col-span-2">
                <span className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                  Owner full name
                </span>
                <input
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Jordan Rivera"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-navy placeholder:text-slate-400 focus:border-steel focus:outline-none focus:ring-2 focus:ring-steel/30"
                />
              </label>

              <label className="block sm:col-span-2">
                <div className="mb-1 flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                    Mailing address
                  </span>
                  {result.subject?.address && mailingAddress !== result.subject.address && (
                    <button
                      type="button"
                      onClick={() => setMailingAddress(result.subject.address)}
                      className="text-xs font-medium text-steel hover:underline"
                    >
                      Use property address
                    </button>
                  )}
                </div>
                <input
                  type="text"
                  value={mailingAddress}
                  onChange={(e) => setMailingAddress(e.target.value)}
                  placeholder="1407 Brentwood St, Austin, TX 78757"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-navy placeholder:text-slate-400 focus:border-steel focus:outline-none focus:ring-2 focus:ring-steel/30"
                />
              </label>

              <label className="block">
                <span className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                  Phone
                </span>
                <input
                  type="tel"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="(512) 555-0194"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-navy placeholder:text-slate-400 focus:border-steel focus:outline-none focus:ring-2 focus:ring-steel/30"
                />
              </label>

              <label className="block">
                <span className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                  Email
                </span>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="jordan@example.com"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-navy placeholder:text-slate-400 focus:border-steel focus:outline-none focus:ring-2 focus:ring-steel/30"
                />
              </label>
            </div>

            <div>
              <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-600">
                Hearing preference
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                {HEARING_OPTIONS.map((opt) => {
                  const selected = hearingPref === opt.id;
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() => {
                        setHearingPref(opt.id);
                        setPacket(null);
                      }}
                      className={`rounded-xl border p-4 text-left transition ${
                        selected
                          ? "border-navy bg-navy text-white shadow-sm ring-2 ring-navy/20"
                          : "border-slate-200 bg-white text-navy hover:border-steel"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-semibold">{opt.title}</span>
                        <span
                          className={`h-4 w-4 shrink-0 rounded-full border ${
                            selected
                              ? "border-white bg-emerald-400"
                              : "border-slate-300 bg-white"
                          }`}
                        />
                      </div>
                      <p
                        className={`mt-1.5 text-xs leading-relaxed ${
                          selected ? "text-white/80" : "text-slate-600"
                        }`}
                      >
                        {opt.desc}
                      </p>
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
        )}

        {/* STEP 3: Review your case */}
        {step === 3 && (
          <div className="space-y-5">
            <div>
              <h3 className="font-serif text-lg font-semibold text-navy">
                3. Review your case
              </h3>
              <p className="mt-1 text-sm text-slate-600">
                Check your requested value and core evidence before generating the official packet.
              </p>
            </div>

            <div className="grid grid-cols-1 gap-4 rounded-xl bg-navy p-5 text-white sm:grid-cols-2">
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#a9bfdd]">
                  Requested value
                </div>
                <div className="mt-1 font-serif text-3xl font-semibold">
                  {fmtValue(result.analysis?.requested_value, "money")}
                </div>
                <div className="mt-1 text-xs text-white/75">
                  vs. proposed {fmtValue(result.analysis?.proposed_value, "money")}
                </div>
              </div>
              <div className="flex flex-col justify-between sm:items-end">
                <div className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#a9bfdd]">
                  Filing estimate · win-probability band
                </div>
                <span className="mt-1.5 inline-flex w-fit items-center rounded-full bg-emerald-400/20 px-3 py-1 text-sm font-semibold text-emerald-200 ring-1 ring-emerald-300/40">
                  {winBand}
                </span>
                <a
                  href="#section-subject"
                  className="mt-2 text-xs font-medium text-[#a9bfdd] underline underline-offset-2 hover:text-white"
                >
                  Edit property details
                </a>
              </div>
            </div>

            {/* Top 3 comps */}
            <div className="rounded-xl border border-slate-200 p-4">
              <div className="mb-3 flex items-center justify-between gap-2">
                <h4 className="text-xs font-semibold uppercase tracking-[0.12em] text-steel">
                  Top 3 comparable sales
                </h4>
                <a
                  href="#section-comps"
                  className="text-xs font-semibold text-steel underline underline-offset-2 hover:text-navy"
                >
                  Edit
                </a>
              </div>
              {topComps.length > 0 ? (
                <ul className="divide-y divide-slate-100 text-sm">
                  {topComps.map((c, idx) => (
                    <li
                      key={`${c.address}-${idx}`}
                      className="flex flex-wrap items-center justify-between gap-2 py-2.5 first:pt-0 last:pb-0"
                    >
                      <div>
                        <div className="font-medium text-navy">{c.address}</div>
                        <div className="text-xs text-slate-500">
                          {num(c.sqft)} sqft · {money(c.price_per_sqft, true)}/sqft
                        </div>
                      </div>
                      <div className="font-semibold text-navy">
                        {fmtValue(c.price, "money")}
                      </div>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-slate-500">No comparable sales available.</p>
              )}
            </div>

            {/* Top defects / key points */}
            <div className="rounded-xl border border-slate-200 p-4">
              <div className="mb-3 flex items-center justify-between gap-2">
                <h4 className="text-xs font-semibold uppercase tracking-[0.12em] text-steel">
                  Top defects &amp; evidence highlights
                </h4>
                <a
                  href="#section-protest"
                  className="text-xs font-semibold text-steel underline underline-offset-2 hover:text-navy"
                >
                  Edit
                </a>
              </div>
              {topDefects.length > 0 ? (
                <ul className="space-y-2 text-sm text-slate-700">
                  {topDefects.map((item, i) => (
                    <li key={i} className="flex gap-2.5">
                      <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-steel" />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-slate-500">No defects listed.</p>
              )}
            </div>
          </div>
        )}

        {/* STEP 4: Get your filing packet */}
        {step === 4 && (
          <div className="space-y-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="font-serif text-lg font-semibold text-navy">
                  4. Get your filing packet
                </h3>
                <p className="mt-1 text-sm text-slate-600">
                  Bundle your cover letter, Texas Comptroller forms, and verified evidence exhibits into one PDF.
                </p>
              </div>
              <button
                type="button"
                onClick={handleGeneratePacket}
                disabled={packetLoading}
                className="rounded-lg bg-navy px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-navy-800 disabled:opacity-60"
              >
                {packetLoading
                  ? "Generating packet..."
                  : packet
                  ? "Regenerate official packet"
                  : "Generate official packet"}
              </button>
            </div>

            {packetError && (
              <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
                {packetError}
              </div>
            )}

            {/* What's inside preview */}
            <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-4">
              <div className="mb-3 flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-[0.12em] text-steel">
                  What&apos;s inside your packet
                </span>
                <span className="text-xs font-semibold text-navy">
                  {(packet?.total_pages ??
                    defaultPacketSections.reduce((sum, s) => sum + s.pages, 0))}{" "}
                  pages total
                </span>
              </div>
              <ul className="divide-y divide-slate-200/70 text-sm">
                {(packet?.sections ?? defaultPacketSections).map((sec, idx) => (
                  <li
                    key={`${sec.title}-${idx}`}
                    className="flex items-center justify-between gap-3 py-2 first:pt-0 last:pb-0"
                  >
                    <div>
                      <div className="font-medium text-navy">{sec.title}</div>
                      {sec.description && (
                        <div className="text-xs text-slate-500">{sec.description}</div>
                      )}
                    </div>
                    <span className="shrink-0 rounded-full bg-white px-2.5 py-0.5 text-xs font-medium text-slate-600 ring-1 ring-slate-200">
                      {sec.pages} {sec.pages === 1 ? "pg" : "pgs"}
                    </span>
                  </li>
                ))}
              </ul>
            </div>

            {/* Sign & date reminder */}
            <div className="flex items-start gap-3 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-950">
              <span className="font-bold text-amber-700" aria-hidden>
                !
              </span>
              <p className="font-medium">
                {packet?.note || "Sign and date Form 50-132 before filing."}
              </p>
            </div>

            {/* Download + inline iframe PDF preview */}
            {previewPdfUrl && (
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <span className="text-xs font-semibold uppercase tracking-[0.12em] text-steel">
                    PDF preview
                  </span>
                  <button
                    type="button"
                    onClick={handleDownloadPdf}
                    className="rounded-lg bg-steel px-4 py-2 text-sm font-semibold text-white transition hover:bg-[#5d7ca6]"
                  >
                    Download PDF
                  </button>
                </div>
                <div className="overflow-hidden rounded-xl border border-slate-200 bg-slate-100">
                  <iframe
                    src={previewPdfUrl}
                    title="Official filing packet PDF preview"
                    className="h-[440px] w-full bg-white"
                  />
                </div>
              </div>
            )}
          </div>
        )}

        {/* STEP 5: File it */}
        {step === 5 && (
          <div className="space-y-6">
            <div>
              <h3 className="font-serif text-lg font-semibold text-navy">5. File it</h3>
              <p className="mt-1 text-sm text-slate-600">
                Choose online or certified mail, add the deadline to your calendar, and save your confirmation number below.
              </p>
            </div>

            {/* Deadline countdown card */}
            <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-navy/15 bg-navy px-5 py-4 text-white">
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#a9bfdd]">
                  Filing deadline
                </div>
                {deadlineInfo ? (
                  <div className="mt-1 font-serif text-xl font-semibold">
                    Deadline: {deadlineInfo.label}.{" "}
                    {deadlineInfo.daysLeft !== null && (
                      <span className="text-[#a9bfdd]">
                        {deadlineInfo.daysLeft >= 0
                          ? `${deadlineInfo.daysLeft} days left`
                          : `${Math.abs(deadlineInfo.daysLeft)} days past`}
                      </span>
                    )}
                  </div>
                ) : (
                  <div className="mt-1 text-sm text-white/90">
                    Deadline not returned by backend.{" "}
                    <a
                      href="https://traviscad.org"
                      target="_blank"
                      rel="noreferrer"
                      className="font-semibold text-[#a9bfdd] underline"
                    >
                      Check traviscad.org ↗
                    </a>
                  </div>
                )}
                <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-white/70">
                  {deadlineField.note && <span>{deadlineField.note}</span>}
                  {deadlineField.sourceUrl ? (
                    <a
                      href={deadlineField.sourceUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="text-[#a9bfdd] underline underline-offset-2 hover:text-white"
                    >
                      Deadline source ↗
                    </a>
                  ) : (
                    <a
                      href="https://traviscad.org"
                      target="_blank"
                      rel="noreferrer"
                      className="text-[#a9bfdd] underline underline-offset-2 hover:text-white"
                    >
                      Check traviscad.org ↗
                    </a>
                  )}
                </div>
              </div>
              <button
                type="button"
                onClick={handleAddToCalendar}
                className="shrink-0 rounded-lg bg-white px-4 py-2 text-sm font-semibold text-navy transition hover:bg-slate-100"
              >
                Add to calendar
              </button>
            </div>
            {icsError && (
              <p className="text-xs text-red-600">{icsError}</p>
            )}

            {/* Two filing paths */}
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {/* Path 1: Online */}
              <div className="flex flex-col justify-between rounded-xl border-2 border-navy bg-white p-5 shadow-sm">
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <h4 className="font-serif text-lg font-semibold text-navy">
                      1. File online
                    </h4>
                    <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-800">
                      Recommended
                    </span>
                  </div>

                  <div className="mt-3">
                    {onlinePortal.value ? (
                      <div className="flex flex-wrap items-center gap-3">
                        <a
                          href={onlinePortal.value}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1.5 rounded-lg bg-steel px-4 py-2 text-sm font-semibold text-white transition hover:bg-[#5d7ca6]"
                        >
                          Open TCAD online portal ↗
                        </a>
                        <SourceCitation url={onlinePortal.sourceUrl} />
                      </div>
                    ) : (
                      <div className="text-sm text-slate-600">
                        Portal link unavailable — <FallbackTcadLink />
                      </div>
                    )}
                  </div>

                  <ol className="mt-4 space-y-2 text-sm text-slate-700">
                    {[
                      "Log in or create an account",
                      `Start a protest for your property ID${propertyId ? ` (${propertyId})` : ""}`,
                      "Upload the packet PDF",
                      "Submit",
                      "Save the confirmation number",
                    ].map((item, idx) => (
                      <li key={idx} className="flex gap-2.5">
                        <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-navy/10 text-xs font-bold text-navy">
                          {idx + 1}
                        </span>
                        <span>{item}</span>
                      </li>
                    ))}
                  </ol>
                </div>
              </div>

              {/* Path 2: Mail */}
              <div className="flex flex-col justify-between rounded-xl border border-slate-200 bg-slate-50/50 p-5">
                <div>
                  <h4 className="font-serif text-lg font-semibold text-navy">
                    2. File by mail
                  </h4>
                  <div className="mt-3 rounded-lg border border-slate-200 bg-white p-3.5 text-sm text-navy">
                    {mailAddress.value ? (
                      <>
                        <p className="font-medium leading-relaxed">{mailAddress.value}</p>
                        <div className="mt-2">
                          <SourceCitation url={mailAddress.sourceUrl} />
                        </div>
                      </>
                    ) : (
                      <p className="text-slate-600">
                        Mailing address unavailable — <FallbackTcadLink />
                      </p>
                    )}
                  </div>
                  <p className="mt-3 text-sm font-medium text-slate-700">
                    Send certified mail, keep the receipt — or dispatch directly from SLEDGE below.
                  </p>

                  {/* Direct certified mail dispatch */}
                  <div className="mt-4 space-y-3 rounded-lg border border-slate-200 bg-white p-3.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold uppercase tracking-wide text-steel">
                        Send directly from app
                      </span>
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-600">
                        USPS via Lob
                      </span>
                    </div>

                    <label className="block">
                      <span className="mb-1 block text-xs font-medium text-slate-600">
                        Mail service
                      </span>
                      <select
                        value={mailClass}
                        onChange={(e) => setMailClass(e.target.value as MailClass)}
                        className="w-full rounded-md border border-slate-300 bg-white px-2.5 py-2 text-xs text-navy focus:border-steel focus:outline-none focus:ring-2 focus:ring-steel/30"
                      >
                        <option value="certified_return_receipt">
                          USPS Certified Mail + Return Receipt (Recommended)
                        </option>
                        <option value="certified">USPS Certified Mail</option>
                        <option value="first_class">USPS First Class Mail</option>
                      </select>
                    </label>

                    {(!fullName.trim() || !mailingAddress.trim()) && (
                      <p className="text-xs text-amber-800">
                        Add your full name and return mailing address in{" "}
                        <button
                          type="button"
                          onClick={() => setStep(2)}
                          className="font-semibold underline hover:text-navy"
                        >
                          Step 2
                        </button>{" "}
                        before mailing.
                      </p>
                    )}

                    <label className="flex items-start gap-2 text-xs text-slate-700">
                      <input
                        type="checkbox"
                        checked={mailConfirmed}
                        onChange={(e) => setMailConfirmed(e.target.checked)}
                        className="mt-0.5 h-3.5 w-3.5 rounded border-slate-300 text-steel focus:ring-steel"
                      />
                      <span>
                        I confirm my owner details and return address are accurate and authorize mailing this packet to TCAD.
                      </span>
                    </label>

                    <button
                      type="button"
                      onClick={handleSendMailDirect}
                      disabled={
                        mailLoading ||
                        !mailConfirmed ||
                        !fullName.trim() ||
                        !mailingAddress.trim()
                      }
                      className="w-full rounded-lg bg-navy px-4 py-2 text-sm font-semibold text-white transition hover:bg-navy-800 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      {mailLoading ? "Sending via USPS..." : "Send mail directly from app"}
                    </button>

                    {mailError && (
                      <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
                        {mailError}
                      </div>
                    )}

                    {mailReceipt && (
                      <div className="rounded-md border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-950">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-bold uppercase tracking-wide text-emerald-800">
                            {mailReceipt.status === "queued" ? "USPS Mail Queued" : "Mail Preview Ready"}
                          </span>
                          <span className="font-mono text-[11px] text-emerald-900">
                            {mailReceipt.tracking_number}
                          </span>
                        </div>
                        <div className="mt-1.5 space-y-0.5 text-emerald-900">
                          <div>Pages: {mailReceipt.total_pages} · Est. delivery: {mailReceipt.expected_delivery_date}</div>
                          <div>{mailReceipt.note}</div>
                          {mailReceipt.preview_url && (
                            <a
                              href={mailReceipt.preview_url}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-block font-semibold underline"
                            >
                              View USPS mail proof ↗
                            </a>
                          )}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            </div>

            {/* What happens next timeline */}
            <div className="rounded-xl border border-slate-200 p-5">
              <h4 className="text-xs font-semibold uppercase tracking-[0.14em] text-steel">
                What happens next
              </h4>
              <ol className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {NEXT_STEPS_TIMELINE.map((label, idx) => (
                  <li
                    key={label}
                    className="flex items-start gap-2.5 rounded-lg border border-slate-100 bg-slate-50/70 p-3 text-sm text-navy"
                  >
                    <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-steel text-[11px] font-bold text-white">
                      {idx + 1}
                    </span>
                    <span className="leading-snug">{label}</span>
                  </li>
                ))}
              </ol>
            </div>

            {/* Confirmation input / Filed state */}
            {savedConfirmation ? (
              <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border-2 border-emerald-500 bg-emerald-50 p-5">
                <div className="flex items-center gap-4">
                  <div
                    className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-emerald-600 text-2xl font-bold text-white shadow-sm"
                    aria-hidden
                  >
                    ✓
                  </div>
                  <div>
                    <div className="text-xs font-bold uppercase tracking-[0.14em] text-emerald-700">
                      Filed
                    </div>
                    <div className="font-serif text-lg font-semibold text-emerald-950">
                      Protest confirmation saved
                    </div>
                    <div className="mt-0.5 font-mono text-sm text-emerald-900">
                      Confirmation #: {savedConfirmation}
                    </div>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={handleClearConfirmation}
                  className="rounded-md border border-emerald-300 bg-white px-3 py-1.5 text-xs font-semibold text-emerald-800 hover:bg-emerald-100"
                >
                  Edit number
                </button>
              </div>
            ) : (
              <form
                onSubmit={handleSaveConfirmation}
                className="rounded-xl border border-slate-200 bg-slate-50/70 p-5"
              >
                <label
                  htmlFor="filing-confirmation"
                  className="block text-sm font-semibold text-navy"
                >
                  Got a confirmation number? Paste it here.
                </label>
                <div className="mt-2.5 flex flex-col gap-2.5 sm:flex-row">
                  <input
                    id="filing-confirmation"
                    type="text"
                    value={confirmationInput}
                    onChange={(e) => setConfirmationInput(e.target.value)}
                    placeholder="e.g. TCAD-2026-849201"
                    className="min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-navy placeholder:text-slate-400 focus:border-steel focus:outline-none focus:ring-2 focus:ring-steel/30"
                  />
                  <button
                    type="submit"
                    className="rounded-lg bg-emerald-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-700"
                  >
                    Mark as filed
                  </button>
                </div>
              </form>
            )}
          </div>
        )}

        {/* Footer step navigation */}
        <div className="mt-7 flex items-center justify-between border-t border-slate-100 pt-5">
          <button
            type="button"
            onClick={() => setStep((s) => Math.max(1, s - 1))}
            disabled={step === 1}
            className="rounded-lg border border-slate-200 px-4 py-2 text-sm font-semibold text-slate-700 transition hover:border-slate-300 hover:text-navy disabled:opacity-40"
          >
            ← Back
          </button>
          {step < 5 ? (
            <button
              type="button"
              onClick={() => setStep((s) => Math.min(5, s + 1))}
              className="rounded-lg bg-navy px-5 py-2 text-sm font-semibold text-white transition hover:bg-navy-800"
            >
              Continue to {STEPS[step].short} →
            </button>
          ) : (
            <span className="text-xs font-medium text-slate-500">
              {savedConfirmation ? "All steps complete" : "Paste your confirmation number to mark as filed"}
            </span>
          )}
        </div>
      </Card>
    </div>
  );
}

