import { useEffect, useRef, useState } from "react";
import { getPrefs, resumeRun, startRun, streamEvents, userId } from "./api";
import BriefView from "./components/BriefView";
import PauseCard from "./components/PauseCard";
import RequestForm from "./components/RequestForm";
import Timeline, { type NodeState } from "./components/Timeline";
import type { Brief, Pause, RequestForm as Form, RunEvent } from "./types";

type Phase = "idle" | "running" | "waiting" | "done" | "error";

const BLANK: Form = { role: "", location: "", country: "", seniority: "", remote: "", currency: "", review_plan: true };

export default function App() {
  const me = useRef(userId()).current;
  const [initial, setInitial] = useState<Form | null>(null);
  const [remembered, setRemembered] = useState<string[]>([]);
  const [runId, setRunId] = useState<string | null>(null);
  const [phase, setPhase] = useState<Phase>("idle");
  const [nodes, setNodes] = useState<Record<string, NodeState>>({});
  const [pause, setPause] = useState<Pause | null>(null);
  const [brief, setBrief] = useState<Brief | null>(null);
  const [error, setError] = useState<string | null>(null);
  const seq = useRef(0);
  const closeStream = useRef<() => void>(() => {});
  const retries = useRef(0);

  // Prefill from remembered preferences; the form still works if the API is down.
  useEffect(() => {
    getPrefs(me)
      .then((p) => {
        setInitial({ ...BLANK, country: p.country ?? "", currency: p.currency ?? "", remote: p.remote ?? "" });
        setRemembered(Object.entries(p).filter(([, v]) => v).map(([k, v]) => `${k} ${String(v).toUpperCase()}`));
      })
      .catch(() => setInitial(BLANK));
    return () => closeStream.current();
  }, [me]);

  const onEvent = (e: RunEvent, n: number) => {
    seq.current = Math.max(seq.current, n);
    retries.current = 0;
    if (e.type === "node") {
      setNodes((prev) => {
        const s = { ...(prev[e.node] ?? { running: 0, done: 0, failed: 0 }) };
        if (e.phase === "start") s.running += 1;
        else {
          s.running = Math.max(0, s.running - 1);
          if (e.phase === "end") { s.done += 1; if (e.failed) s.failed += 1; }
        }
        return { ...prev, [e.node]: s };
      });
    } else if (e.type === "pause") { setPause(e.pause); setPhase("waiting"); }
    else if (e.type === "done") { setBrief(e.brief); setPhase("done"); }
    else if (e.type === "error") { setError(e.message); setPhase("error"); }
  };

  const listen = (id: string) => {
    closeStream.current();
    closeStream.current = streamEvents(id, seq.current, onEvent, () => {
      // Dropped connection: pick up where we left off, a few times, then give up visibly.
      if (retries.current++ < 4) setTimeout(() => listen(id), 1000 * retries.current);
      else { setError("Lost the connection to the server. Refresh to check on the run."); setPhase("error"); }
    });
  };

  const submit = async (f: Form) => {
    setPhase("running"); setNodes({}); setPause(null); setBrief(null); setError(null);
    seq.current = 0;
    try {
      const { id } = await startRun(f, me);
      setRunId(id);
      listen(id);
    } catch (e) {
      setError((e as Error).message); setPhase("error");
    }
  };

  const resume = async (value: unknown) => {
    if (!runId) return;
    setPhase("running"); setPause(null);
    try {
      await resumeRun(runId, value);
      listen(runId);
    } catch (e) {
      setError((e as Error).message); setPhase("error");
    }
  };

  const waitingNode = pause ? (pause.type === "clarify" ? "clarify" : "review_plan") : null;

  return (
    <div className="min-h-screen">
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex max-w-6xl items-center gap-3 px-4 py-4 sm:px-6">
          <img src="/favicon.svg" alt="" className="h-7 w-7" />
          <div>
            <h1 className="text-lg font-bold leading-tight">Market Scout</h1>
            <p className="text-sm text-muted">Talent market briefs built from live job postings</p>
          </div>
        </div>
      </header>

      <main className="mx-auto grid max-w-6xl grid-cols-[minmax(0,1fr)] gap-6 px-4 py-6 sm:px-6 lg:grid-cols-[320px_minmax(0,1fr)] lg:gap-10">
        <aside className="space-y-8">
          <section aria-labelledby="req">
            <h2 id="req" className="mb-3 text-base font-bold">Hiring request</h2>
            {initial ? (
              <RequestForm key={JSON.stringify(initial)} initial={initial} remembered={remembered}
                busy={phase === "running" || phase === "waiting"} onSubmit={submit} />
            ) : (
              <div className="h-64 animate-pulse rounded-md bg-line/50" aria-label="Loading form" />
            )}
          </section>
          {phase !== "idle" && (
            <section aria-labelledby="prog">
              <h2 id="prog" className="mb-3 text-base font-bold">Progress</h2>
              <Timeline nodes={nodes} waiting={waitingNode} />
            </section>
          )}
        </aside>

        <div className={`min-w-0 space-y-6 ${phase === "idle" ? "" : "order-first lg:order-none"}`}>
          {phase === "idle" && (
            <div className="rounded-lg border border-dashed border-line p-8 sm:p-12">
              <h2 className="text-2xl font-bold">Start with a role and a place</h2>
              <p className="mt-2 max-w-[60ch] text-muted">
                The agent searches live Adzuna postings, asks you about anything ambiguous, then reports pay,
                in-demand skills and how hard the role will be to fill. Every number links back to real postings.
              </p>
              <p className="mt-4 text-sm text-muted">Try “Data Analyst” in “Bangalore”, or “Engineer” in “Texas” to see it ask questions.</p>
            </div>
          )}

          {phase === "running" && !brief && (
            <div className="rounded-lg border border-line bg-white p-6" role="status">
              <p className="font-semibold">Working on it</p>
              <p className="text-sm text-muted">Fetching and reading postings usually takes under a minute. Progress is on the left.</p>
            </div>
          )}

          {phase === "waiting" && pause && <PauseCard key={JSON.stringify(pause)} pause={pause} busy={false} onResume={resume} />}

          {phase === "error" && (
            <div className="rounded-lg border-2 border-hard/40 bg-white p-6" role="alert">
              <p className="font-semibold text-hard">The run didn't finish</p>
              <p className="mt-1">{error}</p>
              <p className="mt-2 text-sm text-muted">Adjust the request and select Scout the market to try again.</p>
            </div>
          )}

          {brief && runId && <BriefView b={brief} runId={runId} />}
        </div>
      </main>
    </div>
  );
}
