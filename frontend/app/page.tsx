"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import Hero from "@/components/Hero";
import Stepper from "@/components/Stepper";
import Results from "@/components/Results";
import ErrorState from "@/components/ErrorState";
import Footer from "@/components/Footer";
import { runSledge, USE_MOCK } from "@/lib/api";
import type { SledgeRequest, SledgeResult, Step } from "@/lib/types";

type Phase = "idle" | "running" | "done" | "error";

export default function Home() {
  const [phase, setPhase] = useState<Phase>("idle");
  const [step, setStep] = useState<Step | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [result, setResult] = useState<SledgeResult | null>(null);
  const [error, setError] = useState<string>("");
  const [lastReq, setLastReq] = useState<SledgeRequest | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const start = useCallback(async (req: SledgeRequest) => {
    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    setLastReq(req);
    setPhase("running");
    setStep(null);
    setMessage("Starting up");
    setResult(null);
    setError("");
    window.scrollTo({ top: 0 });

    let finished = false;
    try {
      await runSledge(req, (e) => {
        if (ctrl.signal.aborted) return;
        if (e.type === "progress") {
          setStep(e.step);
          setMessage(e.message);
        } else if (e.type === "result") {
          finished = true;
          setResult(e.data);
          setPhase("done");
          window.scrollTo({ top: 0 });
        } else if (e.type === "error") {
          finished = true;
          setError(e.message || "Unknown error");
          setPhase("error");
        }
      }, ctrl.signal);
    } catch (err) {
      if ((err as Error).name === "AbortError") return;
      finished = true;
      setError((err as Error).message || "Unexpected error");
      setPhase("error");
    }
    if (!finished && !ctrl.signal.aborted) {
      setError("No result came back from the server.");
      setPhase("error");
    }
  }, []);

  useEffect(() => () => abortRef.current?.abort(), []);

  const reset = () => {
    abortRef.current?.abort();
    setPhase("idle");
    setResult(null);
    setStep(null);
  };

  return (
    <div className="flex min-h-screen flex-col">
      <header className="no-print sticky top-0 z-30 border-b border-white/10 bg-navy/95 text-white backdrop-blur">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-5 py-3">
          <button onClick={reset} className="flex items-center gap-2.5">
            <span className="flex h-7 w-7 items-center justify-center rounded bg-steel font-serif text-lg font-bold">S</span>
            <span className="font-serif text-lg font-semibold tracking-wide">SLEDGE</span>
          </button>
          <div className="flex items-center gap-3">
            {USE_MOCK && <span className="rounded-full bg-amber-300/15 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-amber-200 ring-1 ring-amber-300/30">Mock data</span>}
            {phase !== "idle" && (
              <button onClick={reset} className="rounded-md border border-white/25 px-3 py-1.5 text-sm font-medium hover:bg-white/10">New address</button>
            )}
          </div>
        </div>
      </header>

      <main className="flex-1 bg-white">
        {phase === "idle" && (
          <>
            <Hero onSubmit={start} />
            <HowItWorks />
          </>
        )}
        {phase === "running" && <Stepper active={step} message={message} address={lastReq?.address ?? ""} />}
        {phase === "done" && result && <div className="bg-steel-50/60"><Results result={result} /></div>}
        {phase === "error" && (
          <ErrorState
            message={error}
            onRetry={() => lastReq && start(lastReq)}
            onDemo={() => start({ address: "Demo house 1", demo: "1" })}
            onReset={reset}
          />
        )}
      </main>
      <Footer />
    </div>
  );
}

function HowItWorks() {
  const items = [
    ["01", "Live comps", "We search recent nearby sales on the open web and pull TCAD's record for your home."],
    ["02", "Verified math", "Every number is recomputed and tagged: sourced, calculated, assumed or missing."],
    ["03", "Ready to file", "Get a cited protest letter, hearing talking points and step-by-step filing help."],
  ];
  return (
    <section className="mx-auto grid max-w-5xl grid-cols-1 gap-8 px-5 py-14 sm:grid-cols-3 sm:py-16">
      {items.map(([n, t, d]) => (
        <div key={n} className="border-t-2 border-navy pt-4">
          <div className="font-serif text-sm text-steel">{n}</div>
          <h3 className="mt-1 font-serif text-xl font-semibold text-navy">{t}</h3>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">{d}</p>
        </div>
      ))}
    </section>
  );
}
