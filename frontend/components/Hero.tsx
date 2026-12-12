"use client";
import { useState } from "react";
import type { Notice, SledgeRequest } from "@/lib/types";

const NOTICE_FIELDS: { key: keyof Notice; label: string; prefix?: string; step?: string }[] = [
  { key: "proposed_market_value", label: "Proposed market value", prefix: "$" },
  { key: "proposed_appraised_value", label: "Proposed appraised value", prefix: "$" },
  { key: "last_year_appraised_value", label: "Last year's appraised value", prefix: "$" },
  { key: "sqft", label: "Living area (sqft)" },
  { key: "year_built", label: "Year built" },
  { key: "beds", label: "Beds" },
  { key: "baths", label: "Baths", step: "0.5" },
];

function parseNum(s: string): number | undefined {
  const n = Number(s.replace(/[$,\s]/g, ""));
  return s.trim() && Number.isFinite(n) ? n : undefined;
}

export default function Hero({ onSubmit, initialAddress = "" }: { onSubmit: (r: SledgeRequest) => void; initialAddress?: string }) {
  const [address, setAddress] = useState(initialAddress);
  const [open, setOpen] = useState(false);
  const [fields, setFields] = useState<Record<string, string>>({});
  const [homestead, setHomestead] = useState<"" | "yes" | "no">("");
  const [taxRate, setTaxRate] = useState("2.0");
  const [err, setErr] = useState<string | null>(null);

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!address.trim()) { setErr("Enter a Travis County home address."); return; }
    const notice: Notice = {};
    for (const f of NOTICE_FIELDS) {
      const n = parseNum(fields[f.key] ?? "");
      if (n !== undefined) (notice as Record<string, number>)[f.key] = n;
    }
    if (homestead) notice.homestead = homestead === "yes";
    const req: SledgeRequest = { address: address.trim() };
    if (Object.keys(notice).length) req.notice = notice;
    const tr = parseNum(taxRate);
    // Only send when the user changed the default, so the backend keeps tagging 2.0% as ASSUMED.
    if (tr !== undefined && tr !== 2) req.tax_rate = tr / 100;
    onSubmit(req);
  }

  return (
    <section className="relative overflow-hidden bg-navy text-white">
      <div aria-hidden className="pointer-events-none absolute inset-0 opacity-[0.07]"
        style={{ backgroundImage: "linear-gradient(#fff 1px, transparent 1px), linear-gradient(90deg, #fff 1px, transparent 1px)", backgroundSize: "48px 48px" }} />
      <div className="relative mx-auto max-w-3xl px-5 pb-16 pt-14 sm:pb-24 sm:pt-20">
        <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-white/20 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.16em] text-white/80">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" /> Travis County, Texas · 2026 tax year
        </div>
        <h1 className="font-serif text-4xl font-semibold leading-[1.08] tracking-tight sm:text-6xl">
          Your appraisal is probably wrong. <span className="italic text-[#a9bfdd]">SLEDGE it.</span>
        </h1>
        <p className="mt-5 max-w-xl text-lg text-white/75">
          Live comps, verified math and a ready-to-file Travis County protest in about 60 seconds.
        </p>

        <form onSubmit={submit} className="mt-9">
          <label htmlFor="address" className="sr-only">Home address</label>
          <div className="flex flex-col gap-3 rounded-xl bg-white p-2 shadow-2xl shadow-black/30 sm:flex-row">
            <input
              id="address"
              value={address}
              onChange={(e) => { setAddress(e.target.value); setErr(null); }}
              placeholder="1407 Brentwood St, Austin, TX 78757"
              autoComplete="street-address"
              className="min-w-0 flex-1 rounded-lg px-4 py-4 text-lg text-navy placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-steel"
            />
            <button type="submit"
              className="rounded-lg bg-steel px-7 py-4 text-base font-bold uppercase tracking-wider text-white transition hover:bg-[#5d7ca6] focus:outline-none focus:ring-2 focus:ring-white active:scale-[0.99]">
              Sledge it
            </button>
          </div>
          {err && <p className="mt-2 text-sm text-red-300">{err}</p>}

          <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 text-sm">
            <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open}
              className="inline-flex items-center gap-2 font-medium text-white/85 hover:text-white">
              <span className={`inline-block transition-transform ${open ? "rotate-90" : ""}`}>›</span>
              Have your appraisal notice? Add values
            </button>
            <span className="hidden text-white/30 sm:inline">|</span>
            <button type="button" onClick={() => onSubmit({ address: "Demo house 1", demo: "1" })} className="text-[#a9bfdd] underline-offset-4 hover:underline">Try demo house 1</button>
            <button type="button" onClick={() => onSubmit({ address: "Demo house 2", demo: "2" })} className="text-[#a9bfdd] underline-offset-4 hover:underline">Try demo house 2</button>
          </div>

          {open && (
            <div className="mt-4 rounded-xl border border-white/15 bg-white/[0.06] p-5">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                {NOTICE_FIELDS.map((f) => (
                  <label key={f.key} className="block">
                    <span className="mb-1 block text-xs font-medium uppercase tracking-wide text-white/65">{f.label}</span>
                    <div className="flex items-center rounded-md bg-white focus-within:ring-2 focus-within:ring-steel">
                      {f.prefix && <span className="pl-3 text-slate-400">{f.prefix}</span>}
                      <input inputMode="decimal" value={fields[f.key] ?? ""} step={f.step}
                        onChange={(e) => setFields((s) => ({ ...s, [f.key]: e.target.value }))}
                        className="w-full rounded-md bg-transparent px-3 py-2.5 text-navy focus:outline-none" />
                    </div>
                  </label>
                ))}
                <label className="block">
                  <span className="mb-1 block text-xs font-medium uppercase tracking-wide text-white/65">Homestead exemption</span>
                  <select value={homestead} onChange={(e) => setHomestead(e.target.value as "" | "yes" | "no")}
                    className="w-full rounded-md bg-white px-3 py-2.5 text-navy focus:outline-none focus:ring-2 focus:ring-steel">
                    <option value="">Not sure</option>
                    <option value="yes">Yes</option>
                    <option value="no">No</option>
                  </select>
                </label>
                <label className="block sm:col-span-2">
                  <span className="mb-1 flex items-center gap-2 text-xs font-medium uppercase tracking-wide text-white/65">
                    Tax rate <span className="rounded-full bg-amber-300/20 px-2 py-0.5 text-[10px] text-amber-200 ring-1 ring-amber-300/40">assumed</span>
                  </span>
                  <div className="flex items-center rounded-md bg-white focus-within:ring-2 focus-within:ring-steel sm:max-w-[200px]">
                    <input inputMode="decimal" value={taxRate} onChange={(e) => setTaxRate(e.target.value)}
                      className="w-full rounded-md bg-transparent px-3 py-2.5 text-navy focus:outline-none" />
                    <span className="pr-3 text-slate-400">%</span>
                  </div>
                  <span className="mt-1 block text-xs text-white/50">Combined rate from your notice. 2.0% is a typical Austin default.</span>
                </label>
              </div>
            </div>
          )}
        </form>
      </div>
    </section>
  );
}
