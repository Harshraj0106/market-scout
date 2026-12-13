import { useState } from "react";
import type { RequestForm as Form } from "../types";

const COUNTRIES = [
  ["", "Work it out from the location"], ["in", "India"], ["us", "United States"], ["gb", "United Kingdom"],
  ["au", "Australia"], ["ca", "Canada"], ["sg", "Singapore"], ["de", "Germany"], ["fr", "France"], ["nl", "Netherlands"],
];
const CURRENCIES = ["", "INR", "USD", "GBP", "EUR", "AUD", "CAD", "SGD"];

const field = "w-full rounded-md border border-line bg-white px-3 py-2 text-[15px] text-ink placeholder:text-muted/70 focus:border-teal";
const label = "mb-1 block text-sm font-medium text-ink";

export default function RequestForm({ initial, remembered, busy, onSubmit }: {
  initial: Form; remembered: string[]; busy: boolean; onSubmit: (f: Form) => void;
}) {
  const [f, setF] = useState<Form>(initial);
  const set = (k: keyof Form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setF({ ...f, [k]: e.target.type === "checkbox" ? (e.target as HTMLInputElement).checked : e.target.value });

  return (
    <form
      className="space-y-4"
      onSubmit={(e) => { e.preventDefault(); onSubmit(f); }}
      aria-label="Hiring request"
    >
      <div>
        <label htmlFor="role" className={label}>Role</label>
        <input id="role" required minLength={2} className={field} placeholder="Data Analyst" value={f.role} onChange={set("role")} />
      </div>
      <div>
        <label htmlFor="location" className={label}>Location</label>
        <input id="location" required minLength={2} className={field} placeholder="Bangalore" value={f.location} onChange={set("location")} />
      </div>

      <details className="group rounded-md border border-line bg-white/60 px-3 py-2" open={!!(f.seniority || f.remote)}>
        <summary className="cursor-pointer text-sm font-medium text-muted group-open:mb-3">More detail (optional)</summary>
        <div className="grid grid-cols-2 gap-3">
          <div className="col-span-2">
            <label htmlFor="seniority" className={label}>Seniority</label>
            <input id="seniority" className={field} placeholder="Any level" value={f.seniority} onChange={set("seniority")} />
          </div>
          <div>
            <label htmlFor="remote" className={label}>Work mode</label>
            <select id="remote" className={field} value={f.remote} onChange={set("remote")}>
              <option value="">Any</option><option value="remote">Remote</option>
              <option value="hybrid">Hybrid</option><option value="onsite">On-site</option>
            </select>
          </div>
          <div>
            <label htmlFor="currency" className={label}>Currency</label>
            <select id="currency" className={field} value={f.currency} onChange={set("currency")}>
              {CURRENCIES.map((c) => <option key={c} value={c}>{c || "Local"}</option>)}
            </select>
          </div>
          <div className="col-span-2">
            <label htmlFor="country" className={label}>Country</label>
            <select id="country" className={field} value={f.country} onChange={set("country")}>
              {COUNTRIES.map(([v, n]) => <option key={v} value={v}>{n}</option>)}
            </select>
          </div>
        </div>
      </details>

      <label className="flex items-start gap-2 text-sm text-ink">
        <input type="checkbox" className="mt-0.5 h-4 w-4 accent-teal" checked={f.review_plan} onChange={set("review_plan")} />
        Let me approve the search plan before it runs
      </label>

      {remembered.length > 0 && (
        <p className="text-sm text-muted">Filled in from your last run: {remembered.join(", ")}.</p>
      )}

      <button
        type="submit"
        disabled={busy}
        className="w-full rounded-md bg-teal px-4 py-2.5 font-semibold text-white hover:bg-[#0b5a56] disabled:cursor-not-allowed disabled:opacity-60"
      >
        {busy ? "Scouting…" : "Scout the market"}
      </button>
    </form>
  );
}
