import type { SledgeResult } from "@/lib/types";
import { fmtValue, pctDiff, rate } from "@/lib/format";
import TagBadge from "./TagBadge";

export default function SavingsCard({ result }: { result: SledgeResult }) {
  const a = result.analysis;
  const savings = fmtValue(a.est_annual_savings, "money");
  const diff = pctDiff(a.proposed_value?.value ?? null, a.requested_value?.value ?? null);

  return (
    <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div className={`px-6 py-7 sm:px-8 sm:py-9 ${a.worth_filing ? "bg-navy text-white" : "bg-steel-50 text-navy"}`}>
        <div className={`text-[11px] font-semibold uppercase tracking-[0.16em] ${a.worth_filing ? "text-[#a9bfdd]" : "text-steel"}`}>
          {result.subject?.address}
        </div>
        {a.worth_filing ? (
          <>
            <h2 className="mt-2 font-serif text-3xl font-semibold leading-tight sm:text-5xl">
              Estimated savings: <span className="whitespace-nowrap text-[#bfe3c9]">{savings}</span>
              <span className="text-2xl text-white/70 sm:text-3xl"> / year</span>
            </h2>
            <div className="mt-3 flex flex-wrap items-center gap-2 text-sm text-white/70">
              <TagBadge value={a.est_annual_savings} />
              <span>at a {rate(a.tax_rate?.value)} tax rate</span>
              <TagBadge value={a.tax_rate} compact />
            </div>
            {result.protest?.summary && <p className="mt-4 max-w-2xl text-white/80">{result.protest.summary}</p>}
          </>
        ) : (
          <>
            <h2 className="mt-2 font-serif text-3xl font-semibold leading-tight sm:text-4xl">Your value looks fair.</h2>
            <p className="mt-2 text-lg text-slate-600">A protest probably isn&apos;t worth it.</p>
            {result.protest?.summary && <p className="mt-4 max-w-2xl text-slate-600">{result.protest.summary}</p>}
          </>
        )}
      </div>

      <div className="grid grid-cols-1 divide-y divide-slate-100 sm:grid-cols-[1fr_auto_1fr] sm:divide-x sm:divide-y-0">
        <ValueCell label="TCAD proposed value" value={a.proposed_value} />
        <div className="flex items-center justify-center px-6 py-4">
          {diff ? (
            <div className="text-center">
              <div className={`font-serif text-2xl font-semibold ${diff.startsWith("-") ? "text-emerald-700" : "text-red-700"}`}>{diff}</div>
              <div className="text-[11px] uppercase tracking-wide text-slate-500">difference</div>
            </div>
          ) : <span className="text-slate-400">→</span>}
        </div>
        <ValueCell label="Value we request" value={a.requested_value} accent />
      </div>
    </section>
  );
}

function ValueCell({ label, value, accent }: { label: string; value: SledgeResult["analysis"]["proposed_value"]; accent?: boolean }) {
  return (
    <div className="px-6 py-5 sm:px-8">
      <div className="text-[11px] font-semibold uppercase tracking-[0.14em] text-slate-500">{label}</div>
      <div className={`mt-1 font-serif text-3xl font-semibold ${accent ? "text-steel" : "text-navy"}`}>{fmtValue(value, "money")}</div>
      <div className="mt-2"><TagBadge value={value} /></div>
    </div>
  );
}
