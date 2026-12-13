export type Confidence = "High" | "Medium" | "Low";
export type Rating = "Favourable" | "Competitive" | "Hard to fill";

export interface Evidence { id: string; title: string; company: string; url: string }
export interface Insight { topic: string; finding: string; confidence: Confidence; n: number; evidence: Evidence[] }
export interface SalaryBand { currency: string; p25: number | null; median: number | null; p75: number | null; n: number; note: string }
export interface SearchCall {
  what: string; where: string; country: string; max_days_old: number; pages: number; what_exclude: string;
  market_count?: number; returned?: number;
}

export interface Brief {
  role: string; location: string; country: string; generated_at: string; summary: string;
  insights: Insight[];
  recommendations: { job_title: string; salary_band: SalaryBand; lead_skills: string[] };
  outlook: { rating: Rating; reason: string; confidence: Confidence; signals: Record<string, string | number> };
  skills_chart: { skill: string; count: number; share: number }[];
  run_notes: {
    questions: { question: string; answer: string }[];
    search_plan: SearchCall[]; broaden_steps: string[]; retries_used: number;
    postings_fetched: number; postings_deduped: number; postings_relevant: number;
    postings_dropped_irrelevant: number; postings_analysed: number; postings_extracted: number;
    pages_fetched: number; market_volume: number; assumptions: string[]; errors: string[];
  };
}

export type Pause =
  | { type: "clarify"; round: number; questions: string[] }
  | { type: "plan"; plan: SearchCall[]; target_postings: number };

export type RunEvent =
  | { type: "status"; status: string }
  | { type: "node"; node: string; phase: "start" | "end" | "paused"; failed?: boolean }
  | { type: "pause"; pause: Pause }
  | { type: "done"; brief: Brief }
  | { type: "error"; message: string };

export interface RequestForm {
  role: string; location: string; country: string; seniority: string;
  remote: string; currency: string; review_plan: boolean;
}
