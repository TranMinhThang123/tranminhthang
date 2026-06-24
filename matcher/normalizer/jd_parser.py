"""
Job Description Parser.

Extracts structured information from unstructured JD text:
- Hard criteria: years of experience, required certifications, education level
- Skill requirements (required vs preferred)
- Domain vocabulary normalization
"""

from __future__ import annotations
import re
import os
import uuid
import json
from pathlib import Path
from typing import Optional
from loguru import logger

from matcher.models.data_models import JobDescription, HardCriteria

try:
    import anthropic
    HAS_ANTHROPIC = True
except ImportError:
    HAS_ANTHROPIC = False

_LLM_CLIENT: Optional[object] = None

def _get_llm_client():
    global _LLM_CLIENT
    if _LLM_CLIENT is None and HAS_ANTHROPIC:
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if api_key:
            _LLM_CLIENT = anthropic.Anthropic(api_key=api_key)
    return _LLM_CLIENT

_JD_PARSE_PROMPT = """Extract structured information from the job description below.
Return ONLY a JSON object with these fields (no markdown, no extra text):

{
  "min_years_experience": <integer, 0 if not specified>,
  "education_level": <"bachelor" | "master" | "phd" | null>,
  "required_certifications": [<list of certification names, empty if none>],
  "required_skills": [<list of specific technical skills, tools, frameworks — max 20>],
  "preferred_skills": [<nice-to-have skills — max 10>],
  "domain": <"genai" | "nlp" | "cv" | "mlops" | "data_engineering" | "backend" | "frontend" | "devops" | "cloud" | "security" | "finance" | "other">
}

Rules:
- Extract exact skill/tool names (e.g. "PyTorch", "Kubernetes", "LangChain", not vague terms like "AI knowledge")
- min_years_experience: take the minimum number mentioned (e.g. "5-7 years" → 5)
- Include programming languages, frameworks, databases, cloud platforms, methodologies
- Separate required (mandatory) from preferred (nice-to-have) skills

JOB DESCRIPTION:
{jd_text}"""


def _parse_jd_with_llm(jd_text: str) -> dict:
    """Call LLM to extract structured JD info. Returns dict or empty dict on failure."""
    client = _get_llm_client()
    if not client:
        return {}
    try:
        response = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=1024,
            messages=[{
                "role": "user",
                "content": _JD_PARSE_PROMPT.format(jd_text=jd_text[:4000]),
            }],
        )
        text = response.content[0].text.strip()
        json_match = re.search(r"\{.*\}", text, re.DOTALL)
        if json_match:
            return json.loads(json_match.group())
    except Exception as e:
        logger.warning(f"LLM JD parsing failed: {e}")
    return {}


# Finance/banking domain keyword synonyms
FINANCE_TERM_ALIASES = {
    "risk management": ["risk assessment", "risk control", "risk mitigation", "enterprise risk"],
    "financial modeling": ["financial analysis", "financial forecasting", "dcf", "lbo", "financial planning"],
    "compliance": ["regulatory compliance", "risk compliance", "financial compliance", "regulatory affairs"],
    "aml": ["anti-money laundering", "anti money laundering", "financial crime", "suspicious activity"],
    "kyc": ["know your customer", "customer due diligence", "cdd", "identity verification"],
    "credit analysis": ["credit risk", "loan underwriting", "credit assessment", "lending analysis"],
    "investment banking": ["ib", "capital markets", "m&a", "mergers and acquisitions"],
    "asset management": ["portfolio management", "fund management", "wealth management"],
    "python": ["python programming", "python scripting", "py"],
    "sql": ["structured query language", "mysql", "postgresql", "oracle sql"],
    "machine learning": ["ml", "artificial intelligence", "ai", "deep learning", "predictive modeling"],
    # Tech / Data Engineering domain
    "spark": ["apache spark", "pyspark", "spark streaming", "spark sql"],
    "airflow": ["apache airflow", "workflow orchestration", "dag"],
    "kafka": ["apache kafka", "event streaming", "message queue"],
    "kubernetes": ["k8s", "container orchestration", "eks", "gke", "aks"],
    "aws": ["amazon web services", "ec2", "s3", "emr", "glue", "lambda"],
    "azure": ["microsoft azure", "azure databricks", "adls", "adf"],
    "gcp": ["google cloud", "bigquery", "dataflow", "vertex ai"],
    "terraform": ["infrastructure as code", "iac", "pulumi"],
    "data engineering": ["data pipeline", "etl", "elt", "data ingestion", "data platform"],
    "data architecture": ["data modeling", "lakehouse", "data warehouse", "data lake", "delta lake"],
    "mlops": ["ml pipeline", "model deployment", "model serving", "feature store"],
    "llm": ["large language model", "generative ai", "genai", "gpt", "foundation model"],
    "rag": ["retrieval augmented generation", "vector search", "embedding pipeline"],
    "docker": ["containerization", "container", "dockerfile"],
    "ci/cd": ["continuous integration", "continuous deployment", "github actions", "gitlab ci"],
    "java": ["java programming", "jvm", "spring boot"],
    "scala": ["scala programming", "functional programming"],
}

# Education level patterns
EDU_LEVEL_PATTERNS = {
    "phd": [r"ph\.?d", r"doctor", r"doctoral"],
    "mba": [r"mba", r"master\s+of\s+business"],
    "master": [r"m\.?s\.?", r"master['\s]s?", r"msc", r"m\.eng"],
    "bachelor": [r"b\.?s\.?", r"bachelor['\s]s?", r"undergraduate", r"b\.eng", r"b\.sc"],
}

# Certification patterns (use non-capturing groups; match full cert string)
CERT_PATTERNS = [
    # Finance certs
    r"\bcfa(?:\s+level\s+[123iii]+)?",
    r"\bfrm(?:\s+part\s+[12i]+)?",
    r"\bcpa\b",
    r"\bcams\b",
    r"\bcia\b",
    r"\bcaia\b",
    r"\bseries\s*\d+",
    r"\bpmp\b",
    r"\bcfp\b",
    r"\bacca\b",
    # Tech / Cloud certs
    r"\baws\s+(?:certified\s+)?(?:solutions\s+architect|developer|sysops|devops|data\s+engineer)",
    r"\bgcp\s+(?:professional|associate)",
    r"\bazure\s+(?:solutions\s+architect|data\s+engineer|developer|administrator)",
    r"\bcka\b",   # Certified Kubernetes Administrator
    r"\bckad\b",  # Certified Kubernetes Application Developer
    r"\bcksd\b",
    r"\bgoogle\s+professional\s+(?:data\s+engineer|cloud\s+architect)",
]

# Experience requirement patterns
EXP_PATTERNS = [
    r"(\d+)\+?\s*(?:years?|yrs?)(?:\s+of)?\s+(?:experience|exp)",
    r"minimum\s+(\d+)\s+(?:years?|yrs?)",
    r"at\s+least\s+(\d+)\s+(?:years?|yrs?)",
    r"(\d+)[-–](\d+)\s+(?:years?|yrs?)",
]

# Required vs preferred signals
REQUIRED_SIGNALS = ["required", "must have", "mandatory", "essential", "minimum"]
PREFERRED_SIGNALS = ["preferred", "nice to have", "plus", "bonus", "desirable", "advantageous"]


def extract_years_experience(text: str) -> float:
    """Extract minimum required years of experience from JD text."""
    text_lower = text.lower()
    years_found = []

    for pattern in EXP_PATTERNS:
        matches = re.findall(pattern, text_lower)
        for match in matches:
            if isinstance(match, tuple):
                years_found.append(float(match[0]))
            else:
                years_found.append(float(match))

    return min(years_found) if years_found else 0.0


def extract_certifications(text: str) -> list[str]:
    """Extract required certifications from JD text (mandatory section only)."""
    # Focus on required section only to avoid picking up preferred certs
    text_lower = text.lower()
    preferred_markers = ["preferred:", "nice to have:", "advantage:", "preferred qualifications:", "preferred:"]
    required_text = text_lower
    for marker in preferred_markers:
        if marker in text_lower:
            idx = text_lower.index(marker)
            required_text = text_lower[:idx]
            break

    certs_found = []
    for pattern in CERT_PATTERNS:
        # Use finditer to get full match (not capturing group)
        for match in re.finditer(pattern, required_text, re.IGNORECASE):
            cleaned = match.group(0).strip().upper()
            if cleaned and cleaned not in certs_found:
                certs_found.append(cleaned)

    return certs_found


def extract_education_level(text: str) -> Optional[str]:
    """
    Extract MINIMUM required education level from JD text.
    When both 'bachelor' and 'master' appear (e.g., required vs preferred),
    returns the lowest (minimum) to avoid over-filtering.
    """
    text_lower = text.lower()
    # Focus on required section if delimiters found
    required_markers = ["required:", "mandatory:", "requirements:", "must have:"]
    preferred_markers = ["preferred:", "nice to have:", "advantage:", "preferred qualifications:"]

    required_text = text_lower
    for marker in preferred_markers:
        if marker in text_lower:
            # Only look in the text before the preferred section
            idx = text_lower.index(marker)
            required_text = text_lower[:idx]
            break

    found_levels = []
    for level, patterns in EDU_LEVEL_PATTERNS.items():
        for pattern in patterns:
            if re.search(pattern, required_text):
                found_levels.append(level)
                break

    if not found_levels:
        return None

    # Return the minimum level found (most lenient — models mandatory minimum)
    level_order = ["bachelor", "master", "mba", "phd"]
    for level in level_order:
        if level in found_levels:
            return level
    return found_levels[0]


def extract_required_skills(text: str) -> list[str]:
    """
    Extract required skills using simple keyword matching against finance domain terms.
    A real system would use spaCy NER + ESCO ontology for this.
    """
    text_lower = text.lower()
    found_skills = []

    all_terms = list(FINANCE_TERM_ALIASES.keys())
    for term, aliases in FINANCE_TERM_ALIASES.items():
        all_terms.extend(aliases)

    # Check each known term/alias
    for term in set(all_terms):
        if term.lower() in text_lower:
            # Try to normalize back to canonical form
            canonical = term
            for canon, aliases in FINANCE_TERM_ALIASES.items():
                if term.lower() in [a.lower() for a in aliases] or term.lower() == canon:
                    canonical = canon
                    break
            if canonical not in found_skills:
                found_skills.append(canonical)

    return found_skills


def parse_jd(
    job_id: str,
    title: str,
    company: str,
    description: str,
    domain: str = "finance",
) -> JobDescription:
    """Parse a raw Job Description into a structured JobDescription object.

    Uses LLM extraction when ANTHROPIC_API_KEY is available; falls back to
    regex-based extraction otherwise.
    """
    llm_data = _parse_jd_with_llm(description)

    if llm_data:
        logger.debug(f"LLM parsed JD '{title}': {llm_data.get('min_years_experience')}y exp, "
                     f"{len(llm_data.get('required_skills', []))} skills")
        hard_criteria = HardCriteria(
            min_years_experience=float(llm_data.get("min_years_experience") or 0),
            required_certifications=llm_data.get("required_certifications") or [],
            required_education_level=llm_data.get("education_level"),
            required_skills=llm_data.get("required_skills") or [],
        )
        # Store preferred skills in domain field for cross-encoder access
        preferred = llm_data.get("preferred_skills") or []
        inferred_domain = llm_data.get("domain") or domain
    else:
        logger.debug(f"Regex parsed JD '{title}' (LLM unavailable)")
        hard_criteria = HardCriteria(
            min_years_experience=extract_years_experience(description),
            required_certifications=extract_certifications(description),
            required_education_level=extract_education_level(description),
            required_skills=extract_required_skills(description),
        )
        preferred = []
        inferred_domain = domain

    return JobDescription(
        job_id=job_id,
        title=title,
        company=company,
        description=description,
        hard_criteria=hard_criteria,
        domain=inferred_domain,
        preferred_skills=preferred,
    )


# ---------------------------------------------------------------------------
# File-based JD loading
# ---------------------------------------------------------------------------

def _read_docx(path: str) -> tuple[str, str]:
    """Return (title, full_text) from a .docx file."""
    try:
        import docx
    except ImportError:
        raise ImportError("python-docx required: pip install python-docx")

    doc = docx.Document(path)
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    # First non-empty paragraph is treated as the job title
    title = paragraphs[0] if paragraphs else Path(path).stem
    full_text = "\n".join(paragraphs)
    return title, full_text


def _read_txt(path: str) -> tuple[str, str]:
    """Return (title, full_text) from a plain .txt file."""
    with open(path, encoding="utf-8") as f:
        lines = [l.rstrip() for l in f.readlines()]
    non_empty = [l for l in lines if l.strip()]
    title = non_empty[0] if non_empty else Path(path).stem
    return title, "\n".join(lines)


def parse_jd_from_file(
    path: str,
    company: str = "Unknown",
    job_id: Optional[str] = None,
    domain: str = "auto",
) -> JobDescription:
    """
    Load a JD from a .docx or .txt file and parse it into a JobDescription.

    domain="auto" infers finance vs tech from the JD text.
    """
    path = str(path)
    ext = Path(path).suffix.lower()

    if ext == ".docx":
        title, text = _read_docx(path)
    elif ext in (".txt", ".md"):
        title, text = _read_txt(path)
    else:
        raise ValueError(f"Unsupported file type '{ext}'. Use .docx or .txt")

    if domain == "auto":
        tech_signals = {"spark", "airflow", "kubernetes", "aws", "gcp", "azure",
                        "data engineer", "software engineer", "mlops", "llm", "rag"}
        text_lower = text.lower()
        domain = "tech" if any(s in text_lower for s in tech_signals) else "finance"

    jid = job_id or f"jd_{Path(path).stem.lower().replace(' ', '_')[:30]}_{uuid.uuid4().hex[:6]}"

    logger.info(f"Loading JD from file: {path} (domain={domain})")
    return parse_jd(
        job_id=jid,
        title=title,
        company=company,
        description=text,
        domain=domain,
    )
