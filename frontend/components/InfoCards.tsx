"use client";
import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import Card from "./Card";
import { hostOf } from "./TagBadge";

export function TalkingPoints({ points, grounds }: { points: string[]; grounds?: string }) {
  return (
    <Card eyebrow="For your hearing" title="Talking points">
      {grounds && (
        <p className="mb-4 rounded-md bg-steel-50 px-4 py-3 text-sm text-navy"><span className="font-semibold">Grounds: </span>{grounds}</p>
      )}
      {points?.length ? (
        <ol className="space-y-3">
          {points.map((p, i) => (
            <li key={i} className="flex gap-3">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-navy text-xs font-bold text-white">{i + 1}</span>
              <span className="pt-0.5 text-[15px] leading-relaxed text-slate-700">{p}</span>
            </li>
          ))}
        </ol>
      ) : <p className="text-sm text-slate-500">No talking points returned.</p>}
    </Card>
  );
}

export function HowToFile({ text }: { text: string }) {
  return (
    <Card eyebrow="Next step" title="How to file">
      {text ? (
        <div className="letter text-slate-700" style={{ fontFamily: "var(--font-sans-face), system-ui, sans-serif", fontSize: 15 }}>
          <ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown>
        </div>
      ) : <p className="text-sm text-slate-500">No filing instructions returned.</p>}
      <a href="https://traviscad.org/protests/" target="_blank" rel="noopener noreferrer"
        className="mt-4 inline-flex items-center gap-1 text-sm font-semibold text-steel hover:underline">TCAD protest portal ↗</a>
    </Card>
  );
}

export function VerifierList({ issues }: { issues: string[] }) {
  const [open, setOpen] = useState(false);
  const list = issues ?? [];
  return (
    <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
      <button onClick={() => setOpen((o) => !o)} aria-expanded={open}
        className="flex w-full items-center justify-between gap-3 px-5 py-4 text-left sm:px-6">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.14em] text-steel">Verification</div>
          <h2 className="font-serif text-xl font-semibold text-navy">What we double-checked <span className="text-base font-normal text-slate-500">({list.length})</span></h2>
        </div>
        <span className={`text-2xl text-steel transition-transform ${open ? "rotate-90" : ""}`}>›</span>
      </button>
      {open && (
        <div className="border-t border-slate-100 px-5 py-4 sm:px-6">
          {list.length ? (
            <ul className="space-y-2.5">
              {list.map((s, i) => (
                <li key={i} className="flex gap-3 text-sm leading-relaxed text-slate-700">
                  <span className="mt-0.5 text-steel">✓</span><span>{s}</span>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-slate-500">The verifier raised no issues.</p>}
        </div>
      )}
    </section>
  );
}

export function SourcesList({ sources }: { sources: { title: string; url: string }[] }) {
  const list = sources ?? [];
  return (
    <Card eyebrow="Citations" title={`Sources (${list.length})`}>
      {list.length ? (
        <ol className="space-y-2">
          {list.map((s, i) => (
            <li key={i} className="flex gap-3 text-sm">
              <span className="w-5 shrink-0 text-right tabular-nums text-slate-400">{i + 1}.</span>
              <a href={s.url} target="_blank" rel="noopener noreferrer" className="min-w-0 break-words text-navy hover:underline">
                {s.title || s.url} <span className="text-slate-400">· {hostOf(s.url)}</span>
              </a>
            </li>
          ))}
        </ol>
      ) : <p className="text-sm text-slate-500">No sources returned.</p>}
    </Card>
  );
}
