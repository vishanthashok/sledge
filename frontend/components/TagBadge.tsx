import type { Tag, Value } from "@/lib/types";

const STYLES: Record<Tag, { label: string; cls: string }> = {
  SOURCED: { label: "Sourced", cls: "bg-emerald-50 text-emerald-800 ring-emerald-600/30 hover:bg-emerald-100" },
  CALCULATED: { label: "Calculated", cls: "bg-blue-50 text-blue-800 ring-blue-600/30" },
  ASSUMED: { label: "Assumed", cls: "bg-amber-50 text-amber-800 ring-amber-600/40" },
  USER_PROVIDED: { label: "You provided", cls: "bg-slate-100 text-slate-700 ring-slate-400/40" },
  NOT_FOUND: { label: "Not found", cls: "bg-red-50 text-red-700 ring-red-600/30" },
};

function tipText(v: Value): string | null {
  const parts: string[] = [];
  if (v.tag === "CALCULATED" && v.formula) parts.push(v.formula);
  if (v.tag === "SOURCED" && v.source_url) parts.push(`Open source: ${hostOf(v.source_url)}`);
  if (v.tag === "NOT_FOUND") parts.push("Enter this from your appraisal notice.");
  if (v.tag === "ASSUMED" && !v.note) parts.push("A default we assumed. Replace it with your real number.");
  if (v.note) parts.push(v.note);
  return parts.length ? parts.join(" · ") : null;
}

export function hostOf(url: string): string {
  try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return url; }
}

export default function TagBadge({ value, tag: tagProp, compact = false }: { value?: Value | null; tag?: Tag; compact?: boolean }) {
  const tag = (value?.tag ?? tagProp) as Tag | undefined;
  if (!tag || !STYLES[tag]) return null;
  const s = STYLES[tag];
  const label = tag === "NOT_FOUND" && !compact ? "Not found · enter from your notice" : s.label;
  const tip = value ? tipText(value) : null;
  const base = `tip inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-[10.5px] font-semibold uppercase tracking-wide ring-1 ring-inset ${s.cls}`;
  const dot = <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-current opacity-70" />;
  const body = tip ? <span role="tooltip" className="tip-body">{tip}</span> : null;

  if (tag === "SOURCED" && value?.source_url) {
    return (
      <a href={value.source_url} target="_blank" rel="noopener noreferrer" className={`${base} cursor-pointer`}>
        {dot}{label}<span aria-hidden>↗</span>{body}
      </a>
    );
  }
  return (
    <span tabIndex={tip ? 0 : undefined} className={`${base} ${tip ? "cursor-help" : ""}`}>
      {dot}{label}{body}
    </span>
  );
}
