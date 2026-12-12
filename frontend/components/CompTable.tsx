import type { SledgeResult } from "@/lib/types";
import { date, fmtValue, money, num } from "@/lib/format";
import Card from "./Card";
import TagBadge from "./TagBadge";

export default function CompTable({ comps, median, indicated }: { comps: SledgeResult["comps"]; median: SledgeResult["analysis"]["median_price_per_sqft"]; indicated?: SledgeResult["analysis"]["indicated_value"] }) {
  const list = comps ?? [];
  return (
    <Card eyebrow="Evidence" title={`Comparable sales (${list.length})`}>
      {list.length === 0 ? (
        <p className="text-sm text-slate-500">No comparable sales were found.</p>
      ) : (
        <div className="-mx-5 overflow-x-auto sm:-mx-6">
          <table className="w-full min-w-[640px] text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-left text-[11px] uppercase tracking-wide text-slate-500">
                <th className="py-2 pl-5 pr-3 font-semibold sm:pl-6">Address</th>
                <th className="px-3 py-2 text-right font-semibold">Price</th>
                <th className="px-3 py-2 font-semibold">Sold</th>
                <th className="px-3 py-2 text-right font-semibold">Sqft</th>
                <th className="py-2 pl-3 pr-5 text-right font-semibold sm:pr-6">$/sqft</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {list.map((c, i) => (
                <tr key={`${c.address}-${i}`} className={c.weak ? "bg-amber-50/40" : ""}>
                  <td className="py-3 pl-5 pr-3 sm:pl-6">
                    <div className="flex flex-wrap items-center gap-2">
                      {c.source_url ? (
                        <a href={c.source_url} target="_blank" rel="noopener noreferrer" className="font-medium text-navy underline decoration-steel/40 underline-offset-2 hover:decoration-steel">
                          {c.address}
                        </a>
                      ) : <span className="font-medium">{c.address}</span>}
                      {c.weak && (
                        <span tabIndex={0} className={`tip ${i < 2 ? "tip-down" : ""} cursor-help rounded-full bg-amber-100 px-2 py-0.5 text-[10.5px] font-semibold uppercase tracking-wide text-amber-800 ring-1 ring-inset ring-amber-500/40`}>
                          Weak
                          <span role="tooltip" className="tip-body">{c.weak_reason || "Less comparable than the others"}</span>
                        </span>
                      )}
                    </div>
                    {(c.beds !== null || c.baths !== null) && (
                      <div className="mt-0.5 text-xs text-slate-500">{num(c.beds)} bd · {num(c.baths, 1)} ba</div>
                    )}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-right tabular-nums">
                    <div className="font-semibold">{fmtValue(c.price, "money")}</div>
                    {c.price?.tag && c.price.tag !== "SOURCED" && <div className="mt-1"><TagBadge value={c.price} compact /></div>}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-slate-600">{date(c.sold_date)}</td>
                  <td className="px-3 py-3 text-right tabular-nums text-slate-600">{num(c.sqft)}</td>
                  <td className="py-3 pl-3 pr-5 text-right font-semibold tabular-nums sm:pr-6">{money(c.price_per_sqft, true)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="border-t-2 border-navy/80 bg-steel-50">
                <td colSpan={4} className="py-3 pl-5 pr-3 font-semibold text-navy sm:pl-6">
                  <span className="mr-2">Median $/sqft</span>
                  <TagBadge value={median} compact />
                </td>
                <td className="py-3 pl-3 pr-5 text-right font-serif text-lg font-semibold tabular-nums text-navy sm:pr-6">{fmtValue(median, "money_cents")}</td>
              </tr>
              {indicated && (
                <tr className="bg-steel-50">
                  <td colSpan={4} className="pb-3 pl-5 pr-3 text-sm text-slate-600 sm:pl-6">
                    <span className="mr-2">Indicated value</span>
                    <TagBadge value={indicated} compact />
                  </td>
                  <td className="pb-3 pl-3 pr-5 text-right font-semibold tabular-nums text-navy sm:pr-6">{fmtValue(indicated, "money")}</td>
                </tr>
              )}
            </tfoot>
          </table>
        </div>
      )}
    </Card>
  );
}
