import re
from dataclasses import dataclass

SKILL_ALIASES: dict[str, tuple[str, ...]] = {
    "AWS": ("aws", "amazon web services"),
    "Azure": ("azure",),
    "C#": ("c#", "c sharp"),
    "C++": ("c++",),
    "CUDA": ("cuda",),
    "Docker": ("docker",),
    "FastAPI": ("fastapi",),
    "Flutter": ("flutter",),
    "GCP": ("gcp", "google cloud platform"),
    "Go": ("golang", "go language"),
    "Java": ("java",),
    "JavaScript": ("javascript",),
    "Kafka": ("kafka",),
    "Kubernetes": ("kubernetes", "k8s"),
    "LangChain": ("langchain",),
    "LLM": ("llm", "large language model"),
    "Node.js": ("node.js", "nodejs"),
    "PHP": ("php",),
    "PostgreSQL": ("postgresql", "postgres"),
    "PyTorch": ("pytorch",),
    "Python": ("python",),
    "RAG": ("retrieval augmented generation", "rag"),
    "React": ("react.js", "reactjs", "react"),
    "Redis": ("redis",),
    "Rust": ("rustlang", "rust language", "rust"),
    "SQL": ("sql",),
    "TensorFlow": ("tensorflow",),
    "Terraform": ("terraform",),
    "TypeScript": ("typescript",),
    "vLLM": ("vllm",),
}

AI_SKILLS = {"CUDA", "LangChain", "LLM", "PyTorch", "RAG", "TensorFlow", "vLLM"}


@dataclass(frozen=True)
class NormalizedVacancy:
    title: str
    seniority: str | None
    skills: list[str]
    department: str | None
    remote_type: str | None


def _contains(text: str, phrase: str) -> bool:
    pattern = rf"(?<![\w+#]){re.escape(phrase)}(?![\w+#])"
    return re.search(pattern, text, re.IGNORECASE) is not None


def normalize_skill(skill: str) -> str:
    cleaned = " ".join(skill.strip().split())
    for canonical, aliases in SKILL_ALIASES.items():
        if any(cleaned.casefold() == alias.casefold() for alias in aliases):
            return canonical
    return cleaned


def extract_skills(text: str, supplied: list[str] | None = None) -> list[str]:
    found = {normalize_skill(skill) for skill in supplied or [] if skill.strip()}
    for canonical, aliases in SKILL_ALIASES.items():
        if any(_contains(text, alias) for alias in aliases):
            found.add(canonical)
    return sorted(found, key=str.casefold)


def normalize_seniority(title: str, supplied: str | None = None) -> str | None:
    if supplied:
        value = supplied.strip().casefold()
        aliases = {
            "jr": "Junior",
            "junior": "Junior",
            "mid": "Middle",
            "middle": "Middle",
            "senior": "Senior",
            "sr": "Senior",
            "staff": "Staff",
            "principal": "Principal",
            "lead": "Lead",
            "intern": "Intern",
        }
        return aliases.get(value, supplied.strip().title())

    rules = (
        (r"\b(principal)\b", "Principal"),
        (r"\b(staff)\b", "Staff"),
        (r"\b(lead|tech lead)\b", "Lead"),
        (r"\b(senior|sr\.?)\b", "Senior"),
        (r"\b(middle|mid-level|software engineer ii)\b", "Middle"),
        (r"\b(junior|jr\.?)\b", "Junior"),
        (r"\b(intern|internship)\b", "Intern"),
    )
    for pattern, value in rules:
        if re.search(pattern, title, re.IGNORECASE):
            return value
    return None


def normalize_title(title: str, supplied: str | None = None) -> str:
    if supplied:
        return " ".join(supplied.split())
    text = title.casefold()
    rules = (
        (("machine learning", "ml engineer", "ai engineer", "deep learning"), "ML Engineer"),
        (("mlops", "machine learning platform"), "MLOps Engineer"),
        (("data scientist",), "Data Scientist"),
        (("data engineer",), "Data Engineer"),
        (("security", "cybersecurity"), "Security Engineer"),
        (("site reliability", "sre"), "Site Reliability Engineer"),
        (("devops", "platform engineer", "infrastructure engineer"), "Platform Engineer"),
        (("frontend", "front-end", "react developer", "ui engineer"), "Frontend Developer"),
        (
            ("backend", "back-end", "api engineer", "python developer", "java developer"),
            "Backend Developer",
        ),
        (("full stack", "fullstack", "full-stack"), "Full Stack Developer"),
        (("product manager",), "Product Manager"),
        (("sales", "account executive", "business development"), "Sales"),
        (("recruiter", "talent acquisition"), "Recruiter"),
    )
    for phrases, normalized in rules:
        if any(phrase in text for phrase in phrases):
            return normalized
    return re.sub(
        r"\b(junior|jr\.?|middle|mid-level|senior|sr\.?|staff|principal|lead)\b",
        "",
        title,
        flags=re.IGNORECASE,
    ).strip(" -—,")


def normalize_department(title: str, supplied: str | None = None) -> str | None:
    if supplied:
        return " ".join(supplied.split()).title()
    text = title.casefold()
    rules = (
        (("sales", "account executive", "business development"), "Sales"),
        (("marketing", "growth manager"), "Marketing"),
        (("recruiter", "talent", "human resources", "people partner"), "HR"),
        (("product manager", "product designer"), "Product"),
        (("security", "compliance"), "Security"),
        (("engineer", "developer", "devops", "sre", "data scientist"), "Engineering"),
    )
    for phrases, department in rules:
        if any(phrase in text for phrase in phrases):
            return department
    return None


def normalize_remote_type(text: str, supplied: str | None = None) -> str | None:
    if supplied:
        value = supplied.strip().casefold()
        return {"remote": "Remote", "hybrid": "Hybrid", "office": "Office"}.get(
            value, supplied.strip().title()
        )
    lowered = text.casefold()
    if "hybrid" in lowered:
        return "Hybrid"
    if "remote" in lowered:
        return "Remote"
    if "on-site" in lowered or "onsite" in lowered or "in office" in lowered:
        return "Office"
    return None


def normalize_vacancy(
    *,
    title: str,
    description: str,
    supplied_title: str | None,
    supplied_seniority: str | None,
    supplied_skills: list[str] | None,
    supplied_department: str | None,
    supplied_remote_type: str | None,
) -> NormalizedVacancy:
    full_text = f"{title}\n{description}"
    return NormalizedVacancy(
        title=normalize_title(title, supplied_title),
        seniority=normalize_seniority(title, supplied_seniority),
        skills=extract_skills(full_text, supplied_skills),
        department=normalize_department(title, supplied_department),
        remote_type=normalize_remote_type(full_text, supplied_remote_type),
    )


def is_ai_vacancy(title: str, normalized_title: str, skills: list[str]) -> bool:
    title_text = f"{title} {normalized_title}".casefold()
    return bool(AI_SKILLS.intersection(skills)) or any(
        phrase in title_text
        for phrase in (
            "machine learning",
            "ml engineer",
            "mlops",
            "ai engineer",
            "artificial intelligence",
        )
    )
