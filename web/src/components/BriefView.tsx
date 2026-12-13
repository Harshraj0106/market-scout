import { API } from "../api";
import type { Brief, Confidence, Insight, Rating, SalaryBand } from "../types";

const RATING: Record<Rating, { color: string; bg: string; line: string }> = {
  Favourable: { color: "text-good", bg: "bg-[#e3f1e8]", line: "Plenty of talent for the demand; standard pay should compete." },
  Competitive: { color: "text-warn", bg: "bg-[#fbf1e0]", line: "Many employers want the same profile; pay and ad quality matter." },
  "Hard to fill": { color: "text-hard", bg: "bg-[#f8e5e2]", line: "High demand for scarce talent; expect a long search or a premium." },
};

const TOPIC: Record<string, string> = {
  demand: "Demand", employers: "Employers", pay: "Disclosed pay", predicted_pay: "Estimated pay",
  skills: "Skills", work_mode: "Work arrangement", seniority: "Seniority",
};

function money(v: number | null, ccy: string, compact = false) {
  if (v == null) return "n/a";
  return new Intl.NumberFormat(ccy === "INR" ? "en-IN" : "en-US", {
    style: "currency", currency: ccy, maximumFractionDigits: compact ? 1 : 0, notation: compact ? "compact" : "standard",
  }).format(v);
}

export function ConfidenceChip({ level }: { level: Confidence }) {
  const bars = level === "High" ? 3 : level === "Medium" ? 2 : 1;
  const tone = level === "High" ? "bg-teal" : level === "Medium" ? "bg-warn" : "bg-muted";
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-white px-2 py-0.5 text-xs font-medium"
      title={`${level} confidence`}>
      <span aria-hidden className="flex items-end gap-[2px]">
        {[1, 2, 3].map((b) => (
          <span key={b} className={`w-[3px] rounded-sm ${b <= bars ? tone : "bg-line"}`} style={{ height: 3 + b * 3 }} />
        ))}
      </span>
      {level}
    </span>
  );
}

function Band({ band }: { band: SalaryBand }) {
  if (band.p25 == null || band.p75 == null || band.median == null) {
    return <p className="text-muted">{band.note || "Not enough disclosed pay to recommend a band."}</p>;
  }
  const lo = band.p25 * 0.75, hi = band.p75 * 1.25;
  const x = (v: number) => `${((v - lo) / (hi - lo)) * 100}%`;
  return (
    <div>
      <div className="flex flex-wrap items-baseline gap-x-3">
        <span className="text-2xl font-bold sm:text-3xl">{money(band.p25, band.currency, true)} to {money(band.p75, band.currency, true)}</span>
        <span className="text-muted">a year, from {band.n} postings that disclose pay</span>
      </div>
      <div className="relative mt-4 h-10" role="img"
        aria-label={`Middle 50% of disclosed pay ${money(band.p25, band.currency)} to ${money(band.p75, band.currency)}, median ${money(band.median, band.currency)}`}>
        <div className="absolute inset-x-0 top-4 h-2 rounded-full bg-line/70" />
        <div className="absolute top-2.5 h-5 rounded border-2 border-teal bg-teal-soft" style={{ left: x(band.p25), width: `calc(${x(band.p75)} - ${x(band.p25)})` }} />
        <div className="absolute top-0 h-10 w-[3px] -translate-x-1/2 rounded bg-ink" style={{ left: x(band.median) }} />
      </div>
      <dl className="mt-1 grid grid-cols-3 text-sm tabular-nums">
        <div><dt className="text-muted">P25</dt><dd className="font-medium">{money(band.p25, band.currency, true)}</dd></div>
        <div className="text-center"><dt className="text-muted">Median</dt><dd className="font-semibold">{money(band.median, band.currency, true)}</dd></div>
        <div className="text-right"><dt className="text-muted">P75</dt><dd className="font-medium">{money(band.p75, band.currency, true)}</dd></div>
      </dl>
      {band.note && <p className="mt-2 text-sm text-warn">{band.note}</p>}
    </div>
  );
}

function Skills({ data, lead }: { data: Brief["skills_chart"]; lead: string[] }) {
  if (!data.length) return <p className="text-muted">No skills could be extracted from these postings.</p>;
  const max = data[0].share || 1;
  return (
    <ul className="space-y-2" aria-label="Most requested skills">
      {data.map((s) => (
        <li key={s.skill} className="grid grid-cols-[minmax(90px,140px)_1fr_auto] items-center gap-3 text-sm">
          <span className={`truncate ${lead.includes(s.skill) ? "font-semibold" : ""}`}>{s.skill}</span>
          <span className="h-3 rounded-sm bg-line/60">
            <span className={`block h-3 rounded-sm ${lead.includes(s.skill) ? "bg-teal" : "bg-teal/45"}`} style={{ width: `${(s.share / max) * 100}%` }} />
          </span>
          <span className="w-20 text-right tabular-nums text-muted">{Math.round(s.share * 100)}% <span className="text-xs">({s.count})</span></span>
        </li>
      ))}
    </ul>
  );
}

function InsightRow({ i }: { i: Insight }) {
  return (
    <li className="border-t border-line py-4 first:border-t-0">
      <div className="mb-1.5 flex flex-wrap items-center gap-2">
        <span className="font-semibold">{TOPIC[i.topic] ?? i.topic}</span>
        <ConfidenceChip level={i.confidence} />
        <span className="text-xs tabular-nums text-muted">n = {i.n}</span>
      </div>
      <p className="max-w-[72ch] leading-relaxed">{i.finding}</p>
      {i.evidence.length > 0 && (
        <details className="mt-2 text-sm">
          <summary className="cursor-pointer text-teal hover:underline">Evidence: {i.evidence.length} {i.evidence.length === 1 ? "posting" : "postings"}</summary>
          <ul className="mt-2 space-y-1 pl-4">
            {i.evidence.map((e) => (
              <li key={e.id}>
                <a href={e.url} target="_blank" rel="noreferrer" className="underline decoration-line underline-offset-2 hover:decoration-teal">
                  {e.title}</a> <span className="text-muted">at {e.company}, id {e.id}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </li>
  );
}

function Notes({ b, runId }: { b: Brief; runId: string }) {
  const n = b.run_notes;
  const funnel = [
    ["Fetched", n.postings_fetched], ["After dedupe", n.postings_deduped],
    ["Relevant", n.postings_relevant], ["Analysed", n.postings_analysed],
  ] as const;
  return (
    <section aria-labelledby="notes" className="rounded-lg border border-line bg-white p-5 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 id="notes" className="text-lg font-bold">How this brief was made</h3>
        <div className="flex gap-2">
          <a className="rounded-md border border-line px-3 py-1.5 text-sm font-medium hover:border-teal" href={`${API}/runs/${runId}/brief.json`}>Download JSON</a>
          <a className="rounded-md border border-line px-3 py-1.5 text-sm font-medium hover:border-teal" href={`${API}/runs/${runId}/brief.md`}>Download Markdown</a>
        </div>
      </div>
      <dl className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {funnel.map(([k, v]) => (
          <div key={k} className="rounded-md bg-ground px-3 py-2">
            <dt className="text-xs text-muted">{k}</dt><dd className="text-xl font-bold tabular-nums">{v}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-3 text-sm text-muted">
        {n.postings_dropped_irrelevant} off-target postings dropped. {n.market_volume.toLocaleString()} listings in Adzuna's market for the main search.
        {" "}{n.pages_fetched} API pages, {n.retries_used} broadening {n.retries_used === 1 ? "retry" : "retries"}.
      </p>
      <div className="mt-4 space-y-2 text-sm">
        <Detail title={`Questions asked (${n.questions.length})`} empty="No clarifying questions were needed.">
          {n.questions.map((q) => <li key={q.question}><span className="font-medium">{q.question}</span><br />{q.answer}</li>)}
        </Detail>
        <Detail title={`Searches run (${n.search_plan.length})`}>
          {n.search_plan.map((c, k) => (
            <li key={k}>“{c.what}” in {c.where || "whole country"} ({c.country.toUpperCase()}), last {c.max_days_old} days: {c.returned} returned</li>
          ))}
        </Detail>
        <Detail title={`Broadening (${n.broaden_steps.length})`} empty="The first search found enough postings.">
          {n.broaden_steps.map((s) => <li key={s}>{s}</li>)}
        </Detail>
        <Detail title={`Assumptions (${n.assumptions.length})`} empty="None.">
          {n.assumptions.map((s) => <li key={s}>{s}</li>)}
        </Detail>
        <Detail title={`Problems handled (${n.errors.length})`} empty="None.">
          {n.errors.map((s, k) => <li key={k} className="break-words">{s}</li>)}
        </Detail>
      </div>
    </section>
  );
}

function Detail({ title, empty, children }: { title: string; empty?: string; children: React.ReactNode[] }) {
  return (
    <details className="rounded-md border border-line px-3 py-2">
      <summary className="cursor-pointer font-medium">{title}</summary>
      {children.length ? <ul className="mt-2 list-disc space-y-1.5 pl-5">{children}</ul> : <p className="mt-2 text-muted">{empty}</p>}
    </details>
  );
}

export default function BriefView({ b, runId }: { b: Brief; runId: string }) {
  const r = RATING[b.outlook.rating];
  const rec = b.recommendations;
  return (
    <article className="space-y-6" aria-label="Market brief">
      <header className={`rounded-lg ${r.bg} p-5 sm:p-7`}>
        <p className="text-sm text-muted">{b.role} in {b.location}, {b.country.toUpperCase()}</p>
        <div className="mt-1 flex flex-wrap items-end gap-x-4 gap-y-2">
          <h2 className={`text-5xl font-extrabold tracking-tight sm:text-6xl ${r.color}`}>{b.outlook.rating}</h2>
          <span className="mb-2"><ConfidenceChip level={b.outlook.confidence} /></span>
        </div>
        <p className="mt-3 max-w-[65ch] text-lg leading-snug">{b.outlook.reason}</p>
        <p className="mt-1 text-sm text-muted">{r.line}</p>
      </header>

      <section aria-label="Summary" className="max-w-[70ch] text-lg leading-relaxed">{b.summary}</section>

      <section className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-line bg-white p-5 sm:p-6">
          <h3 className="text-sm text-muted">Advertise as</h3>
          <p className="text-2xl font-bold">{rec.job_title}</p>
          <h3 className="mt-6 text-sm text-muted">Salary band</h3>
          <div className="mt-1"><Band band={rec.salary_band} /></div>
        </div>
        <div className="rounded-lg border border-line bg-white p-5 sm:p-6">
          <h3 className="text-sm text-muted">Lead the job description with</h3>
          <p className="mb-4 text-lg font-semibold">{rec.lead_skills.join(", ") || "Not enough skill data"}</p>
          <Skills data={b.skills_chart} lead={rec.lead_skills} />
        </div>
      </section>

      <section aria-labelledby="insights" className="rounded-lg border border-line bg-white p-5 sm:p-6">
        <h3 id="insights" className="text-lg font-bold">What the postings show</h3>
        <ul>{b.insights.map((i) => <InsightRow key={i.topic} i={i} />)}</ul>
      </section>

      <Notes b={b} runId={runId} />
    </article>
  );
}
