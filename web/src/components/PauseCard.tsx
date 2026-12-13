import { useState } from "react";
import type { Pause, SearchCall } from "../types";

const input = "w-full rounded-md border border-line bg-white px-3 py-2 text-[15px] focus:border-teal";

export default function PauseCard({ pause, busy, onResume }: { pause: Pause; busy: boolean; onResume: (v: unknown) => void }) {
  return (
    <section className="rounded-lg border-2 border-warn/40 bg-white p-5 sm:p-6" aria-labelledby="pause-title">
      {pause.type === "clarify"
        ? <Clarify pause={pause} busy={busy} onResume={onResume} />
        : <Plan pause={pause} busy={busy} onResume={onResume} />}
    </section>
  );
}

function Clarify({ pause, busy, onResume }: { pause: Extract<Pause, { type: "clarify" }>; busy: boolean; onResume: (v: unknown) => void }) {
  const [answers, setAnswers] = useState<string[]>(pause.questions.map(() => ""));
  return (
    <form onSubmit={(e) => { e.preventDefault(); onResume(answers); }}>
      <h2 id="pause-title" className="text-xl font-bold">A few details before searching</h2>
      <p className="mt-1 text-sm text-muted">
        {pause.round > 1
          ? "Still a little open. One more pass; anything left unclear becomes a stated assumption in the brief."
          : "The request could mean quite different markets. Short answers are fine."}
      </p>
      <div className="mt-5 space-y-4">
        {pause.questions.map((q, i) => (
          <div key={q}>
            <label htmlFor={`q${i}`} className="mb-1 block font-medium">{q}</label>
            <input
              id={`q${i}`} className={input} value={answers[i]} autoFocus={i === 0}
              onChange={(e) => setAnswers(answers.map((a, j) => (j === i ? e.target.value : a)))}
            />
          </div>
        ))}
      </div>
      <button disabled={busy} className="mt-5 rounded-md bg-teal px-4 py-2 font-semibold text-white disabled:opacity-60">
        Continue with these answers
      </button>
    </form>
  );
}

function Plan({ pause, busy, onResume }: { pause: Extract<Pause, { type: "plan" }>; busy: boolean; onResume: (v: unknown) => void }) {
  const [rows, setRows] = useState<SearchCall[]>(pause.plan);
  const [editing, setEditing] = useState(false);
  const edit = (i: number, k: keyof SearchCall, v: string) =>
    setRows(rows.map((r, j) => (j === i ? { ...r, [k]: k === "max_days_old" ? Number(v) || 30 : v } : r)));

  return (
    <div>
      <h2 id="pause-title" className="text-xl font-bold">Approve the search plan</h2>
      <p className="mt-1 text-sm text-muted">
        The agent chose these searches. It aims for about {pause.target_postings} postings and will broaden on its own if too few match.
      </p>
      <div className="relative mt-4 overflow-x-auto">
        <table className="w-full min-w-[520px] text-left text-sm">
          <thead className="text-muted">
            <tr className="border-b border-line">
              <th className="py-2 pr-3 font-medium">Title searched</th>
              <th className="py-2 pr-3 font-medium">Where</th>
              <th className="py-2 pr-3 font-medium">Posted within</th>
              <th className="py-2 font-medium"><span className="sr-only">Remove</span></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className="border-b border-line/70 align-top">
                <td className="py-2 pr-3">
                  {editing ? <input aria-label="Title" className={input} value={r.what} onChange={(e) => edit(i, "what", e.target.value)} />
                    : <span className="font-medium">{r.what}</span>}
                  {r.what_exclude && !editing && <span className="block text-muted">excluding “{r.what_exclude}”</span>}
                </td>
                <td className="py-2 pr-3">
                  {editing ? <input aria-label="Where" className={input} value={r.where} placeholder="Whole country" onChange={(e) => edit(i, "where", e.target.value)} />
                    : <>{r.where || "Whole country"} <span className="text-muted">({r.country.toUpperCase()})</span></>}
                </td>
                <td className="py-2 pr-3">
                  {editing ? <input aria-label="Days" type="number" min={1} max={90} className={input + " w-20"} value={r.max_days_old} onChange={(e) => edit(i, "max_days_old", e.target.value)} />
                    : `${r.max_days_old} days`}
                </td>
                <td className="py-2 text-right">
                  {editing && rows.length > 1 && (
                    <button type="button" className="text-hard underline-offset-2 hover:underline" onClick={() => setRows(rows.filter((_, j) => j !== i))}>Remove</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editing && (
        <button type="button" className="mt-3 text-sm font-medium text-teal hover:underline" onClick={() => setRows([...rows, { ...rows[0], what: "" }])}>
          Add a title variant
        </button>
      )}
      <div className="mt-5 flex flex-wrap gap-3">
        <button disabled={busy} className="rounded-md bg-teal px-4 py-2 font-semibold text-white disabled:opacity-60"
          onClick={() => onResume(editing ? { plan: rows.filter((r) => r.what.trim()) } : { approved: true })}>
          {editing ? "Run the edited plan" : "Run this plan"}
        </button>
        {!editing && (
          <button className="rounded-md border border-line bg-white px-4 py-2 font-medium" onClick={() => setEditing(true)}>Edit plan</button>
        )}
      </div>
    </div>
  );
}
