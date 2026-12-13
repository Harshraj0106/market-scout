export interface NodeState { running: number; done: number; failed: number }

// Graph nodes in the order they run; optional ones only show once they happen.
const STEPS: { node: string; label: string; optional?: boolean }[] = [
  { node: "load_prefs", label: "Load your saved preferences" },
  { node: "assess", label: "Check the request is specific" },
  { node: "clarify", label: "Ask you to clarify", optional: true },
  { node: "plan", label: "Plan the search" },
  { node: "review_plan", label: "Wait for plan approval", optional: true },
  { node: "fetch", label: "Fetch postings from Adzuna" },
  { node: "filter", label: "Drop off-target postings" },
  { node: "broaden", label: "Broaden the search", optional: true },
  { node: "extract_batch", label: "Read postings in parallel batches" },
  { node: "analyse", label: "Compute pay, skills and demand" },
  { node: "write_brief", label: "Write the brief" },
  { node: "finish", label: "Save the brief" },
];

export default function Timeline({ nodes, waiting }: { nodes: Record<string, NodeState>; waiting: string | null }) {
  const shown = STEPS.filter((s) => !s.optional || nodes[s.node]);
  return (
    <ol className="space-y-0" aria-label="Progress" aria-live="polite">
      {shown.map((s, i) => {
        const st = nodes[s.node];
        const isWaiting = waiting === s.node;
        const active = st && st.running > 0 && !isWaiting;
        const done = st && st.running === 0 && st.done > 0;
        const runs = st ? st.done + st.running : 0;
        const state = isWaiting ? "waiting" : active ? "running" : done ? "done" : "pending";
        return (
          <li key={s.node} className="relative flex gap-3 pb-3 last:pb-0">
            {i < shown.length - 1 && (
              <span aria-hidden className={`absolute left-[11px] top-6 h-[calc(100%-18px)] w-px ${done ? "bg-teal" : "bg-line"}`} />
            )}
            <span
              aria-hidden
              className={`relative z-10 mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-[11px] font-semibold
                ${state === "done" ? "border-teal bg-teal text-white" : ""}
                ${state === "running" ? "border-teal bg-white text-teal" : ""}
                ${state === "waiting" ? "border-warn bg-[#fbf1e0] text-warn" : ""}
                ${state === "pending" ? "border-line bg-white text-muted" : ""}`}
            >
              {state === "done" ? "✓" : i + 1}
              {state === "running" && <span className="absolute inset-0 animate-ping rounded-full border border-teal/50" />}
            </span>
            <div className="min-w-0 text-sm leading-6">
              <span className={state === "pending" ? "text-muted" : "text-ink"}>{s.label}</span>
              {s.node === "extract_batch" && runs > 0 && (
                <span className="ml-1.5 text-muted">{st!.done} of {runs} batches</span>
              )}
              {s.node !== "extract_batch" && runs > 1 && <span className="ml-1.5 text-muted">×{runs}</span>}
              {st && st.failed > 0 && <span className="ml-1.5 text-hard">{st.failed} failed</span>}
              {state === "waiting" && <span className="block text-warn">Waiting for you</span>}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
