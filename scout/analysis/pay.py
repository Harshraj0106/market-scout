"""Pay normalisation: everything ends up as an annual figure in one currency.

Source rules (in priority order, per posting):
1. Adzuna salary_min/max with salary_is_predicted == "0" -> disclosed by the employer.
2. Pay the LLM found written in the description -> disclosed.
3. Adzuna salary with salary_is_predicted == "1" -> Adzuna's estimate, NOT disclosed.
   Kept apart and only ever reported with a "predicted" label.
"""

from scout import config

PER_YEAR = {
    "hour": config.HOURS_PER_YEAR,
    "day": config.DAYS_PER_YEAR,
    "week": config.WEEKS_PER_YEAR,
    "month": config.MONTHS_PER_YEAR,
    "year": 1,
}

# Units per 1 USD. Static, approximate mid-2026 rates; only used when the requested
# currency differs from the market's own, and the brief says so when that happens.
FX = {"USD": 1.0, "INR": 85.0, "GBP": 0.78, "EUR": 0.92, "AUD": 1.52, "CAD": 1.37,
      "SGD": 1.34, "NZD": 1.66, "ZAR": 18.0, "BRL": 5.5, "MXN": 18.5, "PLN": 3.9, "CHF": 0.88}

# Annual pay outside this USD-equivalent range is a parse error (wrong period, a
# typo, a "1" placeholder), not a real salary.
SANE_USD = (2_000, 1_500_000)


def to_annual(amount: float, period: str) -> float:
    return float(amount) * PER_YEAR[period]


def convert(amount: float, frm: str, to: str) -> float | None:
    frm, to = frm.upper(), to.upper()
    if frm == to:
        return amount
    if frm not in FX or to not in FX:
        return None
    return amount / FX[frm] * FX[to]


def midpoint(lo: float | None, hi: float | None) -> float | None:
    vals = [v for v in (lo, hi) if isinstance(v, (int, float)) and v > 0]
    return sum(vals) / len(vals) if vals else None


def sane(annual: float, currency: str) -> bool:
    usd = convert(annual, currency, "USD")
    return usd is not None and SANE_USD[0] <= usd <= SANE_USD[1]


def posting_pay(p: dict, stated: dict | None, market_ccy: str, target_ccy: str) -> tuple[str, float | None]:
    """Return (kind, annual value in target currency). kind: disclosed | predicted | none | bad."""
    mid = midpoint(p.get("salary_min"), p.get("salary_max"))
    if mid and p.get("salary_is_predicted") == "0":
        # Adzuna reports annualised salaries in the country's own currency.
        v = convert(mid, market_ccy, target_ccy)
        return ("disclosed", v) if v and sane(v, target_ccy) else ("bad", None)

    if stated:
        m = midpoint(stated.get("min"), stated.get("max"))
        if m and stated.get("period") in PER_YEAR:
            v = convert(to_annual(m, stated["period"]), stated.get("currency") or market_ccy, target_ccy)
            return ("disclosed", v) if v and sane(v, target_ccy) else ("bad", None)

    if mid and p.get("salary_is_predicted") == "1":
        v = convert(mid, market_ccy, target_ccy)
        return ("predicted", v) if v and sane(v, target_ccy) else ("bad", None)
    return "none", None


def percentile(xs: list[float], q: float) -> float:
    """Linear interpolation between closest ranks (same as numpy's default)."""
    s = sorted(xs)
    if not s:
        raise ValueError("percentile of empty list")
    k = (len(s) - 1) * q / 100
    f = int(k)
    c = min(f + 1, len(s) - 1)
    return s[f] + (s[c] - s[f]) * (k - f)


def drop_outliers(xs: list[float]) -> tuple[list[float], int]:
    """Tukey far-out fences (Q1 - 3*IQR, Q3 + 3*IQR). Needs 8+ points to be meaningful."""
    if len(xs) < 8:
        return list(xs), 0
    q1, q3 = percentile(xs, 25), percentile(xs, 75)
    k = config.OUTLIER_IQR_K * (q3 - q1)
    kept = [x for x in xs if q1 - k <= x <= q3 + k]
    return kept, len(xs) - len(kept)


def summarise(values: list[float]) -> dict:
    kept, dropped = drop_outliers(values)
    if not kept:
        return {"n": 0, "dropped_outliers": dropped, "p25": None, "median": None, "p75": None, "spread": None}
    p25, med, p75 = percentile(kept, 25), percentile(kept, 50), percentile(kept, 75)
    return {
        "n": len(kept),
        "dropped_outliers": dropped,
        "p25": round(p25),
        "median": round(med),
        "p75": round(p75),
        # (P75 - P25) / median: how much employers disagree on pay
        "spread": round((p75 - p25) / med, 3) if med else None,
    }
