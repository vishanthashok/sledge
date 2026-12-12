import type { Value } from "./types";

export function toNum(v: number | string | null | undefined): number | null {
  if (v === null || v === undefined || v === "") return null;
  const n = typeof v === "number" ? v : Number(String(v).replace(/[$,%\s]/g, ""));
  return Number.isFinite(n) ? n : null;
}

export function money(v: number | string | null | undefined, cents = false): string {
  const n = toNum(v);
  if (n === null) return typeof v === "string" && v ? v : "—";
  return n.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: cents ? 2 : 0,
    maximumFractionDigits: cents ? 2 : 0,
  });
}

export function num(v: number | string | null | undefined, digits = 0): string {
  const n = toNum(v);
  if (n === null) return typeof v === "string" && v ? v : "—";
  return n.toLocaleString("en-US", { maximumFractionDigits: digits });
}

/** Tax rate may arrive as 0.02 or 2. Display as a percent either way. */
export function rate(v: number | string | null | undefined): string {
  const n = toNum(v);
  if (n === null) return "—";
  const pct = n < 1 ? n * 100 : n;
  return `${pct.toFixed(2).replace(/\.?0+$/, "")}%`;
}

export function pctDiff(from: number | string | null, to: number | string | null): string | null {
  const a = toNum(from);
  const b = toNum(to);
  if (a === null || b === null || a === 0) return null;
  const d = ((b - a) / a) * 100;
  return `${d > 0 ? "+" : ""}${d.toFixed(1)}%`;
}

export function date(v: string | null): string {
  if (!v) return "—";
  const d = new Date(v.length === 10 ? v + "T12:00:00" : v);
  if (isNaN(d.getTime())) return v;
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}

export type Kind = "money" | "money_cents" | "num" | "rate" | "text";

export function fmtValue(v: Value | null | undefined, kind: Kind = "text"): string {
  if (!v || v.value === null || v.value === undefined || v.value === "") return "—";
  switch (kind) {
    case "money": return money(v.value);
    case "money_cents": return money(v.value, true);
    case "num": return num(v.value, 2);
    case "rate": return rate(v.value);
    default: return String(v.value);
  }
}
