import type { Step } from "@/lib/types";

export const STEPS: { key: Step; label: string }[] = [
  { key: "subject", label: "Finding your property" },
  { key: "comps", label: "Pulling comps" },
  { key: "math", label: "Checking the math" },
  { key: "verify", label: "Verifying sources" },
  { key: "draft", label: "Drafting your protest" },
];

export default function Stepper({ active, message, address, done = false }: {
  active: Step | null; message: string | null; address: string; done?: boolean;
}) {
  const activeIdx = active ? STEPS.findIndex((s) => s.key === active) : -1;
  return (
    <div className="mx-auto max-w-xl px-5 py-14 sm:py-20">
      <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-steel">Working on</div>
      <h2 className="mt-1 font-serif text-2xl font-semibold text-navy sm:text-3xl">{address}</h2>
      <p className="mt-2 text-sm text-slate-500">Pulling live data from the web. This takes about a minute.</p>

      <ol className="mt-10">
        {STEPS.map((s, i) => {
          const state = done || i < activeIdx ? "done" : i === activeIdx ? "active" : "todo";
          const last = i === STEPS.length - 1;
          return (
            <li key={s.key} className="relative flex gap-4 pb-8 last:pb-0">
              {!last && (
                <span aria-hidden className={`absolute left-[15px] top-9 h-[calc(100%-36px)] w-0.5 rounded transition-colors duration-500 ${state === "done" ? "bg-steel" : "bg-slate-200"}`} />
              )}
              <span className={`relative z-10 flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-sm font-bold transition-all duration-300 ${
                state === "done" ? "bg-steel text-white"
                : state === "active" ? "bg-navy text-white ring-4 ring-steel/25"
                : "border-2 border-slate-200 bg-white text-slate-400"}`}>
                {state === "done" ? "✓" : state === "active" ? <span className="h-3 w-3 animate-spin rounded-full border-2 border-white border-t-transparent" /> : i + 1}
              </span>
              <div className="min-w-0 pt-1">
                <div className={`font-semibold transition-colors ${state === "todo" ? "text-slate-400" : "text-navy"}`}>{s.label}</div>
                {state === "active" && message && (
                  <div key={message} className="mt-1 animate-[fadein_300ms_ease-out] text-sm text-slate-600">{message}</div>
                )}
              </div>
            </li>
          );
        })}
      </ol>
      <style>{`@keyframes fadein{from{opacity:0;transform:translateY(-2px)}to{opacity:1;transform:none}}`}</style>
    </div>
  );
}
