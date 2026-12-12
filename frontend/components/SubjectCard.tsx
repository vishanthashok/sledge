import type { SledgeResult, Value } from "@/lib/types";
import { fmtValue, type Kind } from "@/lib/format";
import Card from "./Card";
import TagBadge from "./TagBadge";

const ROWS: { key: keyof Omit<SledgeResult["subject"], "address">; label: string; kind: Kind; unit?: string }[] = [
  { key: "tcad_market_value", label: "TCAD market value", kind: "money" },
  { key: "tcad_appraised_value", label: "TCAD appraised value", kind: "money" },
  { key: "sqft", label: "Living area", kind: "num", unit: "sqft" },
  { key: "year_built", label: "Year built", kind: "text" },
  { key: "beds", label: "Beds", kind: "num" },
  { key: "baths", label: "Baths", kind: "num" },
  { key: "lot_size", label: "Lot size", kind: "text" },
];

export default function SubjectCard({ subject }: { subject: SledgeResult["subject"] }) {
  return (
    <Card eyebrow="Subject property" title={subject?.address || "Your property"}>
      <dl className="grid grid-cols-1 gap-x-10 md:grid-cols-2">
        {ROWS.map((r) => {
          const v = subject?.[r.key] as Value | undefined;
          const missing = !v || v.value === null || v.value === "";
          const text = fmtValue(v, r.kind);
          return (
            <div key={r.key} className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 py-2.5">
              <dt className="text-sm text-slate-600">{r.label}</dt>
              <dd className="flex items-center gap-2.5">
                <span className={`font-semibold tabular-nums ${missing ? "text-slate-400" : "text-navy"}`}>
                  {text}{!missing && r.unit ? ` ${r.unit}` : ""}
                </span>
                {v && <TagBadge value={v} compact />}
              </dd>
            </div>
          );
        })}
      </dl>
    </Card>
  );
}
