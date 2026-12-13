"""Pydantic schemas. Anything an LLM returns goes through one of these via
with_structured_output, and the final brief is a MarketBrief."""

from typing import Literal

from pydantic import BaseModel, Field

Seniority = Literal["intern", "junior", "mid", "senior", "lead", "unknown"]
WorkMode = Literal["remote", "hybrid", "onsite", "unknown"]
Period = Literal["hour", "day", "week", "month", "year"]
Confidence = Literal["High", "Medium", "Low"]
Outlook = Literal["Favourable", "Competitive", "Hard to fill"]


class HiringRequest(BaseModel):
    role: str
    location: str
    country: str = ""  # Adzuna country code; empty -> assess/prefs decide
    seniority: str = ""
    remote: str = ""  # "remote" | "hybrid" | "onsite" | ""
    currency: str = ""  # empty -> country default
    user_id: str = "local"
    review_plan: bool | None = None  # None -> SCOUT_REVIEW_PLAN


# ---- clarify ----

class Refined(BaseModel):
    role: str = Field(description="Specific role title to search, e.g. 'Software Engineer'")
    location: str = Field(description="Location string Adzuna understands, e.g. 'Austin' or 'Texas'")
    country: str = Field(description="Adzuna country code, lowercase, e.g. 'in', 'us', 'gb'")
    seniority: str = Field(default="", description="Seniority if known, else empty")
    remote: str = Field(default="", description="remote / hybrid / onsite, or empty")


class Clarity(BaseModel):
    is_clear: bool = Field(description="True if a useful market search can run as-is")
    questions: list[str] = Field(default_factory=list, max_length=3,
                                 description="1-3 targeted questions; empty if clear")
    refined: Refined
    assumptions: list[str] = Field(default_factory=list,
                                   description="Assumptions made to fill gaps, in plain English")


# ---- extraction ----

class StatedPay(BaseModel):
    min: float | None = Field(default=None, description="Lower bound in full units (12 LPA -> 1200000)")
    max: float | None = None
    currency: str = Field(description="ISO code, e.g. INR, USD, GBP")
    period: Period


class PostingFacts(BaseModel):
    id: str
    skills: list[str] = Field(description="Concrete skills/tools, canonical names, no soft skills")
    seniority: Seniority
    work_mode: WorkMode
    pay: StatedPay | None = Field(default=None, description="Only if pay is stated in the text")


class BatchFacts(BaseModel):
    items: list[PostingFacts]


class TitleVerdicts(BaseModel):
    relevant: list[int] = Field(description="Indexes of titles that ARE the target role (or a close variant)")


# ---- brief ----

class Narrative(BaseModel):
    """The only free text the LLM writes into the brief. Numbers must come from the facts given."""
    summary: str = Field(description="2-3 sentences on this market, using only the numbers provided")
    recommended_title: str = Field(description="Job title to advertise, picked from the common titles")
    outlook_reason: str = Field(description="One line explaining the given outlook from the given signals")


class Evidence(BaseModel):
    id: str
    title: str
    company: str
    url: str


class Insight(BaseModel):
    topic: Literal["demand", "employers", "pay", "predicted_pay", "skills", "work_mode", "seniority"]
    finding: str
    confidence: Confidence
    n: int
    evidence: list[Evidence]


class SalaryBand(BaseModel):
    currency: str
    period: Literal["year"] = "year"
    p25: float | None
    median: float | None
    p75: float | None
    n: int
    note: str = ""


class Recommendations(BaseModel):
    job_title: str
    salary_band: SalaryBand
    lead_skills: list[str]


class HiringOutlook(BaseModel):
    rating: Outlook
    reason: str
    confidence: Confidence
    signals: dict[str, float | int | str]


class QA(BaseModel):
    question: str
    answer: str


class RunNotes(BaseModel):
    questions: list[QA]
    search_plan: list[dict]
    broaden_steps: list[str]
    retries_used: int
    postings_fetched: int
    postings_deduped: int
    postings_relevant: int
    postings_dropped_irrelevant: int
    postings_analysed: int
    postings_extracted: int  # analysed postings the LLM extracted skills etc. from
    pages_fetched: int
    market_volume: int
    assumptions: list[str]
    errors: list[str]


class MarketBrief(BaseModel):
    role: str
    location: str
    country: str
    generated_at: str
    summary: str
    insights: list[Insight]
    recommendations: Recommendations
    outlook: HiringOutlook
    skills_chart: list[dict]  # [{skill, count, share}] for the UI
    run_notes: RunNotes
