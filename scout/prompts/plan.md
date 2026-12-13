You plan a job-market search for: $role in $location (country code: $country).
Seniority: $seniority. Work mode: $remote.

Call the `search_jobs` tool to gather real postings. Use 2-4 calls in parallel, one per title variant:
- the exact role title first,
- then the common synonyms employers actually use in $country for the same job (e.g. "Data Analyst" -> "Business Data Analyst", "Analytics Analyst"; "Backend Engineer" -> "Backend Developer").
- Do not drift into a different job (a "Data Analyst" search must not include "Data Entry" or "Data Scientist").

For every call use where="$location", country="$country", max_days_old=$days.
Use `what_exclude` to keep out obvious false matches when it helps (space-separated words, e.g. "entry intern" for Data Analyst). If a seniority is given, put it in the title (e.g. "Senior Data Analyst") only for one of the calls, not all.
Use pages=2 per call.
