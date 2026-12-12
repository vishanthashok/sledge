"use client";
import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import Card from "./Card";

function slug(s: string) {
  return s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 60) || "property";
}

export default function ProtestDoc({ markdown, address }: { markdown: string; address: string }) {
  const [copied, setCopied] = useState(false);
  const text = markdown || "";

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text; document.body.appendChild(ta); ta.select();
      document.execCommand("copy"); ta.remove();
    }
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  function download() {
    const blob = new Blob([text], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = `sledge-protest-${slug(address)}.md`;
    document.body.appendChild(a); a.click(); a.remove();
    URL.revokeObjectURL(url);
  }

  const btn = "inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-navy transition hover:border-steel hover:bg-steel-50 disabled:opacity-40";

  return (
    <Card eyebrow="Ready to file" title="Your protest letter"
      actions={
        <div className="flex flex-wrap gap-2">
          <button onClick={copy} disabled={!text} className={btn}>{copied ? "✓ Copied" : "Copy"}</button>
          <button onClick={() => window.print()} disabled={!text} className={btn}>Print / Save PDF</button>
          <button onClick={download} disabled={!text} className="inline-flex items-center gap-1.5 rounded-md border border-navy bg-navy px-3 py-2 text-sm font-semibold text-white transition hover:bg-navy-800 disabled:opacity-40">Download .md</button>
        </div>
      }>
      {text ? (
        <article id="protest-letter" className="letter max-h-[720px] overflow-y-auto rounded-lg border border-slate-200 bg-paper px-6 py-8 shadow-inner sm:px-10 sm:py-10">
          <ReactMarkdown remarkPlugins={[remarkGfm]}
            components={{ a: ({ href, children }) => <a href={href} target="_blank" rel="noopener noreferrer">{children}</a> }}>
            {text}
          </ReactMarkdown>
        </article>
      ) : (
        <p className="text-sm text-slate-500">The backend did not return a protest letter.</p>
      )}
    </Card>
  );
}
