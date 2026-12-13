"""Skill canonicalisation and counting. The extraction prompt already asks for standard
names; this map is the deterministic second pass so "Postgres" and "PostgreSQL" can
never be counted as two skills, whatever the model returns."""

import re
from collections import Counter

# lowercase variant -> canonical name
_SYN = {
    "postgres": "PostgreSQL", "postgresql": "PostgreSQL", "psql": "PostgreSQL",
    "js": "JavaScript", "javascript": "JavaScript", "ecmascript": "JavaScript",
    "ts": "TypeScript", "typescript": "TypeScript",
    "k8s": "Kubernetes", "kubernetes": "Kubernetes",
    "py": "Python", "python": "Python", "python3": "Python",
    "sql": "SQL", "mysql": "MySQL", "ms sql": "SQL Server", "mssql": "SQL Server",
    "sql server": "SQL Server", "t-sql": "SQL Server", "tsql": "SQL Server",
    "pl/sql": "PL/SQL", "plsql": "PL/SQL", "nosql": "NoSQL", "mongodb": "MongoDB", "mongo": "MongoDB",
    "excel": "Excel", "ms excel": "Excel", "microsoft excel": "Excel", "advanced excel": "Excel",
    "power bi": "Power BI", "powerbi": "Power BI", "pbi": "Power BI", "ms power bi": "Power BI",
    "tableau": "Tableau", "looker": "Looker", "qlik": "Qlik", "qlikview": "Qlik", "qlik sense": "Qlik",
    "r": "R", "r programming": "R", "sas": "SAS", "spss": "SPSS",
    "aws": "AWS", "amazon web services": "AWS", "gcp": "GCP", "google cloud": "GCP",
    "google cloud platform": "GCP", "azure": "Azure", "microsoft azure": "Azure",
    "node": "Node.js", "nodejs": "Node.js", "node.js": "Node.js",
    "react": "React", "reactjs": "React", "react.js": "React",
    "vue": "Vue.js", "vuejs": "Vue.js", "angular": "Angular", "angularjs": "Angular",
    "golang": "Go", "go": "Go", "c#": "C#", "csharp": "C#", "c++": "C++", "cpp": "C++",
    ".net": ".NET", "dotnet": ".NET", "asp.net": ".NET",
    "java": "Java", "spring boot": "Spring Boot", "springboot": "Spring Boot",
    "docker": "Docker", "terraform": "Terraform", "ci/cd": "CI/CD", "cicd": "CI/CD",
    "git": "Git", "github": "GitHub", "linux": "Linux",
    "spark": "Spark", "apache spark": "Spark", "pyspark": "Spark",
    "hadoop": "Hadoop", "kafka": "Kafka", "apache kafka": "Kafka", "airflow": "Airflow",
    "apache airflow": "Airflow", "dbt": "dbt", "snowflake": "Snowflake", "databricks": "Databricks",
    "bigquery": "BigQuery", "big query": "BigQuery", "redshift": "Redshift",
    "etl": "ETL", "elt": "ETL",
    "ml": "Machine Learning", "machine learning": "Machine Learning",
    "ai": "AI", "artificial intelligence": "AI", "dl": "Deep Learning", "deep learning": "Deep Learning",
    "nlp": "NLP", "statistics": "Statistics", "statistical analysis": "Statistics",
    "data visualisation": "Data Visualization", "data visualization": "Data Visualization",
    "pandas": "pandas", "numpy": "NumPy", "scikit-learn": "scikit-learn", "sklearn": "scikit-learn",
    "tensorflow": "TensorFlow", "pytorch": "PyTorch",
    "autocad": "AutoCAD", "solidworks": "SolidWorks", "matlab": "MATLAB",
    "salesforce": "Salesforce", "sap": "SAP", "jira": "Jira", "agile": "Agile", "scrum": "Scrum",
    "rest": "REST APIs", "rest api": "REST APIs", "rest apis": "REST APIs", "restful apis": "REST APIs",
    "graphql": "GraphQL", "html": "HTML", "css": "CSS", "html5": "HTML", "css3": "CSS",
    "google analytics": "Google Analytics", "ga4": "Google Analytics", "vba": "VBA",
}

# Things models still slip in despite the prompt; they say nothing about the role.
_SOFT = {"communication", "communication skills", "teamwork", "team player", "problem solving",
         "problem-solving", "leadership", "attention to detail", "analytical skills",
         "time management", "collaboration", "english", "bachelor's degree", "degree"}

_ws = re.compile(r"\s+")


def canon(raw: str) -> str | None:
    s = _ws.sub(" ", (raw or "").strip().strip(".,;:")).strip()
    if not s or len(s) > 40:
        return None
    k = s.lower()
    if k in _SOFT:
        return None
    if k in _SYN:
        return _SYN[k]
    squashed = k.replace(" ", "").replace("-", "")
    if squashed in _SYN:
        return _SYN[squashed]
    # Unknown skill: keep the model's casing if it used any, else capitalise.
    return s if any(c.isupper() for c in s) else s[0].upper() + s[1:]


def count(per_posting: dict[str, list[str]]) -> list[dict]:
    """per_posting: posting id -> raw skills. Each skill counts once per posting."""
    counts: Counter[str] = Counter()
    ids: dict[str, list[str]] = {}
    for pid, raw in per_posting.items():
        seen = {c for c in (canon(r) for r in raw) if c}
        for s in seen:
            counts[s] += 1
            ids.setdefault(s, []).append(pid)
    n = len(per_posting) or 1
    return [{"skill": s, "count": c, "share": round(c / n, 3), "ids": ids[s]}
            for s, c in counts.most_common()]
