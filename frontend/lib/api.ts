import type { SledgeRequest, StreamEvent, Step } from "./types";
import sample from "@/mocks/sample-result.json";
import type { SledgeResult } from "./types";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");
export const USE_MOCK = process.env.NEXT_PUBLIC_USE_MOCK === "1";

type Handler = (e: StreamEvent) => void;

const sleep = (ms: number, signal?: AbortSignal) =>
  new Promise<void>((res, rej) => {
    const t = setTimeout(res, ms);
    signal?.addEventListener("abort", () => {
      clearTimeout(t);
      rej(new DOMException("Aborted", "AbortError"));
    });
  });

const MOCK_STEPS: [Step, string, number][] = [
  ["subject", "Looking up the property on Travis Central Appraisal District", 1200],
  ["subject", "Found 1,620 sqft, built 1954, 3 bed / 2 bath", 900],
  ["comps", "Searching recent sales within 1 mile", 1400],
  ["comps", "Found 6 comparable sales from Redfin and Zillow", 1000],
  ["math", "Computing $/sqft and median for 6 comps", 1100],
  ["verify", "Recomputing every number and checking source links", 1300],
  ["draft", "Writing your protest letter with citations", 1500],
];

async function playMock(req: SledgeRequest, onEvent: Handler, signal?: AbortSignal) {
  if (req.address.trim().toLowerCase() === "error") {
    await sleep(800, signal);
    onEvent({ type: "progress", step: "subject", message: "Looking up the property" });
    await sleep(800, signal);
    onEvent({ type: "error", message: "We couldn't find that address in Travis County records." });
    return;
  }
  for (const [step, message, ms] of MOCK_STEPS) {
    onEvent({ type: "progress", step, message });
    await sleep(ms, signal);
  }
  const data = JSON.parse(JSON.stringify(sample)) as SledgeResult;
  onEvent({ type: "result", data });
}

/** Parse an NDJSON stream. Buffers partial lines across chunks. */
async function readNdjson(body: ReadableStream<Uint8Array>, onEvent: Handler) {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  const flush = (line: string) => {
    const t = line.trim();
    if (!t) return;
    try {
      onEvent(JSON.parse(t) as StreamEvent);
    } catch {
      console.warn("Skipping bad NDJSON line", t);
    }
  };
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let i: number;
    while ((i = buf.indexOf("\n")) >= 0) {
      flush(buf.slice(0, i));
      buf = buf.slice(i + 1);
    }
  }
  buf += decoder.decode();
  flush(buf);
}

export async function runSledge(req: SledgeRequest, onEvent: Handler, signal?: AbortSignal) {
  if (USE_MOCK) return playMock(req, onEvent, signal);

  let sawTerminal = false;
  const wrapped: Handler = (e) => {
    if (e.type === "result" || e.type === "error") sawTerminal = true;
    onEvent(e);
  };

  let res: Response;
  try {
    res = await fetch(`${API_URL}/api/sledge`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/x-ndjson" },
      body: JSON.stringify(req),
      signal,
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    onEvent({ type: "error", message: `Can't reach the SLEDGE server at ${API_URL}. Is it running?` });
    return;
  }
  if (!res.ok || !res.body) {
    let detail = "";
    try { detail = (await res.text()).slice(0, 200); } catch {}
    onEvent({ type: "error", message: `Server error ${res.status}${detail ? `: ${detail}` : ""}` });
    return;
  }
  await readNdjson(res.body, wrapped);
  if (!sawTerminal) onEvent({ type: "error", message: "The server closed the connection before finishing." });
}
