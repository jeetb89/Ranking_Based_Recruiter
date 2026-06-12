"""
JD Parser — Step 8.

Parses the job description into a structured profile used by the scoring pipeline.
Run once; result is cached. The parsed JD drives skill matching and dealbreaker detection.
"""

import json
from pathlib import Path
from typing import Optional
from pydantic import BaseModel

from src.utils.llm import call_llm_json

CACHE_PATH = Path(__file__).parent.parent.parent / "cache" / "parsed_jd.json"


class ParsedJD(BaseModel):
    # Core skill requirements
    must_have_skills: list[str]
    nice_to_have_skills: list[str]

    # The specific technical domains the JD cares about (for domain-matching candidates)
    core_domains: list[str]

    # Experience range
    min_years: int
    max_years: int

    # Explicit disqualifiers mentioned in JD
    dealbreaker_company_types: list[str]  # e.g. ["IT Services", "Consulting"]
    dealbreaker_backgrounds: list[str]    # e.g. ["pure_academia", "management_track", "no_production"]

    # Specific experience types that are must-haves (beyond skills)
    required_experience_types: list[str]

    # Location / logistics
    preferred_locations: list[str]
    max_notice_days: int

    # Key behavioral expectations extracted from JD prose
    soft_requirements: list[str]


_JD_PROMPT = """\
You are a technical recruiter analyzing a job description. Extract a structured profile from the JD below.

Be precise — only include what is explicitly stated or clearly implied. Do not hallucinate skills or requirements.

JD:
---
{jd_text}
---

Return a JSON object with exactly these keys:

- must_have_skills (list[str]): specific technologies, tools, or skills explicitly listed as required.
  Normalize to canonical names: e.g. "sentence-transformers" not "sentence transformers library".
  Include only technical skills (not soft skills).
  Examples: ["Elasticsearch", "FAISS", "Qdrant", "sentence-transformers", "Python", "NDCG", "Learning to Rank"]

- nice_to_have_skills (list[str]): explicitly listed as nice-to-have or preferred but not required.

- core_domains (list[str]): the primary ML/AI domains this role works in.
  Use canonical names from: ["retrieval", "ranking", "recommendation", "nlp", "llm_fine_tuning",
  "vector_search", "hybrid_search", "evaluation_frameworks", "computer_vision", "speech", "general_ml"]

- min_years (int): minimum years of relevant experience the JD targets.

- max_years (int): maximum years mentioned or implied (use 15 if no upper bound stated).

- dealbreaker_company_types (list[str]): company types or named companies the JD explicitly says are
  disqualifying. Examples: ["TCS", "Infosys", "Wipro", "Accenture", "Cognizant", "Capgemini",
  "IT Services", "Consulting"]

- dealbreaker_backgrounds (list[str]): career patterns explicitly called out as disqualifying.
  Use values from: ["pure_academia", "management_track", "no_production_deployment",
  "recent_llm_wrapper_only", "cv_speech_without_nlp", "closed_source_only"]

- required_experience_types (list[str]): types of production experience explicitly required (beyond skills).
  Examples: ["production_retrieval_system", "eval_framework_design", "a_b_testing", "vector_db_operations",
  "embedding_drift_handling", "index_refresh_management"]

- preferred_locations (list[str]): cities or regions mentioned as preferred.

- max_notice_days (int): maximum notice period the company will work with (default 90 if not stated).

- soft_requirements (list[str]): behavioral/cultural traits explicitly called out as important.
  Keep each item short (3-6 words). Max 5 items.
"""


def parse_jd(jd_text: str, model: str = "gpt-4o-mini", force: bool = False) -> ParsedJD:
    """Parse JD text into a structured ParsedJD. Caches result to disk."""
    if not force and CACHE_PATH.exists():
        with open(CACHE_PATH) as f:
            return ParsedJD(**json.load(f))

    prompt = _JD_PROMPT.format(jd_text=jd_text)
    raw = call_llm_json(prompt, model=model)

    parsed = ParsedJD(**raw)

    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CACHE_PATH, "w") as f:
        json.dump(parsed.model_dump(), f, indent=2)

    return parsed


def load_jd_text(path: Optional[Path] = None) -> str:
    """Load JD from the hackathon docx (via pre-extracted txt) or a .md file."""
    if path is None:
        # Try the hackathon docx as extracted text first, then fall back to our .md
        docx_path = (
            Path(__file__).parent.parent.parent
            / "data"
            / "[PUB] India_runs_data_and_ai_challenge"
            / "India_runs_data_and_ai_challenge"
            / "job_description.docx"
        )
        md_path = Path(__file__).parent.parent.parent / "data" / "job_description.md"

        if docx_path.exists():
            import subprocess
            result = subprocess.run(
                ["textutil", "-convert", "txt", "-stdout", str(docx_path)],
                capture_output=True, text=True
            )
            if result.returncode == 0 and result.stdout.strip():
                return result.stdout
        if md_path.exists():
            return md_path.read_text()
        raise FileNotFoundError("No JD file found. Place job_description.md in data/")

    return Path(path).read_text()
