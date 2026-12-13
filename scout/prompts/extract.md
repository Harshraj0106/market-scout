Extract facts from each job posting below. These are for the role "$role". Return one item per posting, using the posting's id exactly.

For each posting:
- skills: concrete technical skills, tools, languages, platforms and methods named in the text (e.g. SQL, Python, Power BI, Tableau, Excel, AWS, Kubernetes, Statistics). Use the standard name (PostgreSQL not Postgres, JavaScript not JS, Kubernetes not k8s). Leave out soft skills ("communication", "team player") and degrees. Only list skills actually in the text; an empty list is fine.
- seniority: intern / junior / mid / senior / lead, from the title and text; "unknown" if there is no signal. Years of experience: 0-2 junior, 3-5 mid, 6+ senior.
- work_mode: remote / hybrid / onsite if the text says so, else "unknown".
- pay: ONLY if a salary or rate is written in the text. Give amounts in full units (12 LPA -> 1200000, 50k -> 50000, "6-8 lakh" -> 600000-800000), the currency code and the period it is quoted in. If no pay is written, pay = null. Never estimate.

Postings:
$postings
