"""
Candidate Parser — Steps 9 & 10.

Two layers:
1. rule_parse(raw)     — fast, deterministic, runs on all 100k candidates
2. llm_parse(raw)      — deep LLM analysis for top candidates only (~500-1000)
3. score_trajectory()  — Step 10: trajectory analysis from career history

Architecture decision:
  Rule parsing is the primary signal for ranking; LLM parsing is a quality boost
  for borderline candidates near the top. Both are pre-computed and cached.
  No API calls happen during the final ranking step.
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from pydantic import BaseModel

from src.utils.llm import call_llm_json

CACHE_DIR = Path(__file__).parent.parent.parent / "cache"
LLM_PARSE_CACHE = CACHE_DIR / "candidate_llm_parse.json"

TODAY = date(2026, 6, 12)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

RETRIEVAL_SKILLS = {
    "elasticsearch", "opensearch", "faiss", "pinecone", "weaviate", "qdrant",
    "milvus", "chroma", "pgvector", "redis vector", "typesense", "solr",
    "vector search", "vector database", "semantic search", "hybrid search",
    "dense retrieval", "sparse retrieval", "bm25", "tf-idf", "bm42",
    "information retrieval", "learning to rank", "ltr", "lambdamart",
    "ranknet", "listwise ranking", "ndcg", "mrr", "map@k",
    "sentence transformers", "sentence-transformers", "bi-encoder",
    "cross-encoder", "reranking", "reranker", "colbert", "splade",
    "embeddings", "text embeddings", "query expansion",
    "ann search", "hnsw", "ivf", "pq quantization",
}

LLM_FINE_TUNING = {
    "lora", "qlora", "peft", "fine-tuning", "fine tuning", "finetuning",
    "sft", "rlhf", "instruction tuning", "adapter", "prefix tuning",
}

LLM_FRAMEWORKS = {
    "langchain", "llamaindex", "llama-index", "haystack", "dspy", "autogen",
    "openai api", "openai sdk",
}

PRODUCT_INDUSTRIES = {
    "software", "fintech", "e-commerce", "saas", "adtech", "edtech",
    "food delivery", "gaming", "healthtech", "transportation", "internet",
    "conversational ai", "ai/ml", "insurance tech", "hrtech", "voice ai",
    "media", "proptech", "logistics", "mobility",
}

SERVICES_COMPANIES = {
    "tcs", "infosys", "wipro", "accenture", "cognizant", "capgemini",
    "hcl", "mphasis", "tech mahindra", "hexaware", "mindtree", "l&t infotech",
    "ltimindtree", "igate", "patni", "niit technologies",
}

SERVICES_INDUSTRIES = {
    "it services", "consulting", "paper products", "manufacturing", "conglomerate",
}

AI_ML_TITLE_PATTERNS = [
    r"ml engineer", r"machine learning engineer", r"ai engineer",
    r"nlp engineer", r"data scientist", r"applied ml", r"applied scientist",
    r"ai research", r"ai specialist", r"deep learning engineer",
    r"research engineer", r"computer vision engineer",  # cv is weaker but still ML
    r"staff machine learning", r"lead ai", r"senior ml", r"senior ai",
    r"senior nlp", r"senior data scientist", r"principal ml", r"principal ai",
]

SENIORITY_LEVELS = {
    "intern": 0, "trainee": 0,
    "junior": 1, "associate": 1, "entry": 1,
    "mid": 2, "engineer": 2, "developer": 2, "scientist": 2,
    "senior": 3, "sr.": 3, "sr ": 3,
    "lead": 4, "staff": 4, "principal": 4, "architect": 4,
    "director": 5, "vp": 5, "head": 5, "manager": 5, "chief": 6,
}


# ---------------------------------------------------------------------------
# Data Models
# ---------------------------------------------------------------------------

class CareerSegment(BaseModel):
    company: str
    title: str
    industry: str
    duration_months: int
    is_product_company: bool
    is_services_company: bool
    seniority_level: int  # 0-6
    is_ai_ml_role: bool


class TrajectoryResult(BaseModel):
    pattern: str  # "strong_growth" | "growth" | "flat" | "management_shift" | "research_drift" | "services_to_product"
    seniority_start: int
    seniority_end: int
    seniority_delta: int
    total_ai_months: int       # months in ML/AI roles
    total_product_months: int  # months at product companies
    most_recent_ai_role: bool  # is the current role ML/AI?
    has_management_shift: bool
    career_gap_months: int     # longest unexplained gap


class RuleBasedProfile(BaseModel):
    candidate_id: str
    years_of_experience: float
    is_ai_ml_titled: bool          # current title is ML/AI
    primary_domain: str            # "retrieval" | "nlp" | "cv" | "general_ml" | "data_eng" | "other"
    n_retrieval_skills: int
    n_retrieval_adv: int           # advanced/expert retrieval skills
    retrieval_skill_names: list[str]
    has_llm_fine_tuning: bool
    has_llm_frameworks_only: bool  # only langchain/llamaindex, no real retrieval
    has_product_experience: bool
    is_services_only: bool
    is_named_disqualifier: bool    # works at TCS/Infosys/etc.
    trajectory: TrajectoryResult
    days_since_active: int
    open_to_work: bool
    recruiter_response_rate: float
    notice_period_days: int
    github_score: float            # -1 if no GitHub
    willing_to_relocate: bool
    country: str
    red_flags: list[str]


class LLMEnrichedProfile(BaseModel):
    candidate_id: str
    # Does the career *history text* (not just skills) describe retrieval/search work?
    career_shows_retrieval_work: bool
    # Did they actually ship to production or just POC/research?
    has_production_deployment: bool
    # Is this trajectory research→prod or prod throughout?
    production_pattern: str  # "always_prod" | "research_to_prod" | "mostly_poc" | "unclear"
    # Domain based on actual work descriptions
    work_domain: str          # more reliable than title
    # Short 2-sentence summary for the reasoning field
    fit_summary: str
    # Concerns the LLM noticed
    concerns: list[str]


# ---------------------------------------------------------------------------
# Rule-based parser (fast — runs on all 100k)
# ---------------------------------------------------------------------------

def _seniority(title: str) -> int:
    t = title.lower()
    # Check highest first to avoid "senior manager" matching "senior" when manager=5 wins
    for kw, level in sorted(SENIORITY_LEVELS.items(), key=lambda x: -x[1]):
        if kw in t:
            return level
    return 2  # default: mid-level


def _is_ai_ml_title(title: str) -> bool:
    t = title.lower()
    return any(re.search(pat, t) for pat in AI_ML_TITLE_PATTERNS)


def _is_product(industry: str) -> bool:
    return industry.lower() in PRODUCT_INDUSTRIES


def _is_services(industry: str, company: str) -> bool:
    return (
        industry.lower() in SERVICES_INDUSTRIES
        or company.lower() in SERVICES_COMPANIES
    )


def _primary_domain(skills: list[dict], title: str, career_history: list[dict]) -> str:
    skill_names = {s["name"].lower() for s in skills}
    all_text = " ".join(
        [title.lower()]
        + [r.get("description", "").lower() for r in career_history]
    )

    ret_hits = sum(1 for r in RETRIEVAL_SKILLS if r in skill_names or r in all_text)
    cv_hits = sum(1 for k in ["computer vision", "opencv", "yolo", "cnn", "image classification", "object detection"] if k in all_text)
    speech_hits = sum(1 for k in ["speech", "asr", "tts", "audio"] if k in all_text)
    nlp_hits = sum(1 for k in ["nlp", "text", "bert", "transformer", "language model", "question answering"] if k in all_text)
    de_hits = sum(1 for k in ["data pipeline", "spark", "airflow", "dbt", "etl", "kafka", "data engineer"] if k in all_text)

    scores = {
        "retrieval": ret_hits * 3,
        "nlp": nlp_hits,
        "cv": cv_hits,
        "speech": speech_hits,
        "data_eng": de_hits,
        "general_ml": 1,
    }
    return max(scores, key=scores.get)


def _score_career_segments(career_history: list[dict]) -> list[CareerSegment]:
    segments = []
    for role in career_history:
        seg = CareerSegment(
            company=role["company"],
            title=role["title"],
            industry=role["industry"],
            duration_months=role["duration_months"],
            is_product_company=_is_product(role["industry"]),
            is_services_company=_is_services(role["industry"], role["company"]),
            seniority_level=_seniority(role["title"]),
            is_ai_ml_role=_is_ai_ml_title(role["title"]),
        )
        segments.append(seg)
    return segments


def _analyse_trajectory(segments: list[CareerSegment], career_history: list[dict]) -> TrajectoryResult:
    if not segments:
        return TrajectoryResult(
            pattern="unclear", seniority_start=2, seniority_end=2,
            seniority_delta=0, total_ai_months=0, total_product_months=0,
            most_recent_ai_role=False, has_management_shift=False, career_gap_months=0,
        )

    # Sort oldest → newest by start_date
    dated = sorted(
        zip(segments, career_history),
        key=lambda x: x[1].get("start_date", "2000-01-01"),
    )
    sorted_segs = [s for s, _ in dated]
    sorted_ch = [ch for _, ch in dated]

    seniority_start = sorted_segs[0].seniority_level
    seniority_end = sorted_segs[-1].seniority_level

    total_ai = sum(s.duration_months for s in sorted_segs if s.is_ai_ml_role)
    total_prod = sum(s.duration_months for s in sorted_segs if s.is_product_company)
    most_recent_ai = sorted_segs[-1].is_ai_ml_role
    has_mgmt = any(s.seniority_level >= 5 for s in sorted_segs)

    # Career gap: largest gap between consecutive roles
    max_gap = 0
    for i in range(1, len(sorted_ch)):
        end_prev = sorted_ch[i - 1].get("end_date")
        start_curr = sorted_ch[i].get("start_date", "")
        if end_prev and start_curr:
            try:
                d1 = date.fromisoformat(end_prev)
                d2 = date.fromisoformat(start_curr)
                gap = max(0, (d2 - d1).days // 30)
                max_gap = max(max_gap, gap)
            except ValueError:
                pass

    # Pattern classification
    delta = seniority_end - seniority_start
    if has_mgmt and seniority_end >= 5:
        pattern = "management_shift"
    elif all(s.is_services_company for s in sorted_segs[:-1]) and sorted_segs[-1].is_product_company:
        pattern = "services_to_product"
    elif delta >= 2:
        pattern = "strong_growth"
    elif delta >= 1:
        pattern = "growth"
    elif not most_recent_ai:
        pattern = "research_drift"
    else:
        pattern = "flat"

    return TrajectoryResult(
        pattern=pattern,
        seniority_start=seniority_start,
        seniority_end=seniority_end,
        seniority_delta=delta,
        total_ai_months=total_ai,
        total_product_months=total_prod,
        most_recent_ai_role=most_recent_ai,
        has_management_shift=has_mgmt,
        career_gap_months=max_gap,
    )


def rule_parse(raw: dict) -> RuleBasedProfile:
    """Fast rule-based parse. No network calls. Suitable for all 100k candidates."""
    p = raw["profile"]
    rs = raw["redrob_signals"]
    ch = raw["career_history"]
    skills = raw.get("skills", [])

    skill_names_lower = {s["name"].lower() for s in skills}
    adv_skill_names = {s["name"].lower() for s in skills if s["proficiency"] in ("advanced", "expert")}

    # Retrieval skills
    ret_all = [s for s in skills if any(r in s["name"].lower() for r in RETRIEVAL_SKILLS)]
    ret_adv = [s for s in ret_all if s["proficiency"] in ("advanced", "expert")]

    # Career segments
    segments = _score_career_segments(ch)
    has_product = any(seg.is_product_company for seg in segments)
    is_services_only = all(seg.is_services_company for seg in segments)
    is_named_disq = any(
        seg.company.lower() in SERVICES_COMPANIES or seg.industry.lower() in SERVICES_INDUSTRIES
        for seg in segments
    )

    # LLM signal quality
    has_fine_tuning = bool(skill_names_lower & LLM_FINE_TUNING)
    has_llm_frameworks = bool(skill_names_lower & LLM_FRAMEWORKS)
    # "LLM frameworks only" = has LangChain etc. but zero retrieval/IR skills
    has_llm_frameworks_only = has_llm_frameworks and len(ret_all) == 0

    # Red flags
    red_flags = []
    if is_services_only:
        red_flags.append("services_only")
    if is_named_disq and not has_product:
        red_flags.append("named_disqualifier_company")
    if p["years_of_experience"] < 4:
        red_flags.append("under_4_years")
    if has_llm_frameworks_only:
        red_flags.append("llm_wrapper_only")
    if not _is_ai_ml_title(p["current_title"]):
        red_flags.append("non_ai_title")

    last_active = date.fromisoformat(rs["last_active_date"])
    days_inactive = (TODAY - last_active).days
    if days_inactive > 180:
        red_flags.append("inactive_6m")
    if rs["recruiter_response_rate"] < 0.15:
        red_flags.append("low_response_rate")

    trajectory = _analyse_trajectory(segments, ch)

    return RuleBasedProfile(
        candidate_id=raw["candidate_id"],
        years_of_experience=p["years_of_experience"],
        is_ai_ml_titled=_is_ai_ml_title(p["current_title"]),
        primary_domain=_primary_domain(skills, p["current_title"], ch),
        n_retrieval_skills=len(ret_all),
        n_retrieval_adv=len(ret_adv),
        retrieval_skill_names=[s["name"] for s in ret_adv][:8],
        has_llm_fine_tuning=has_fine_tuning,
        has_llm_frameworks_only=has_llm_frameworks_only,
        has_product_experience=has_product,
        is_services_only=is_services_only,
        is_named_disqualifier=is_named_disq and not has_product,
        trajectory=trajectory,
        days_since_active=days_inactive,
        open_to_work=rs["open_to_work_flag"],
        recruiter_response_rate=rs["recruiter_response_rate"],
        notice_period_days=rs["notice_period_days"],
        github_score=rs["github_activity_score"],
        willing_to_relocate=rs["willing_to_relocate"],
        country=p["country"],
        red_flags=red_flags,
    )


# ---------------------------------------------------------------------------
# LLM-enriched parser (quality boost — run only on top ~500-1000 candidates)
# ---------------------------------------------------------------------------

_LLM_PARSE_PROMPT = """\
You are an expert technical recruiter screening candidates for a Senior AI Engineer role at a search/ranking company.
The role requires: production experience with embeddings-based retrieval, vector databases (FAISS/Qdrant/Elasticsearch),
evaluation frameworks (NDCG, MRR), and shipping ranking systems to real users. Pure research and services-only backgrounds are disqualifying.

Analyze this candidate profile carefully. Focus on their actual WORK DESCRIPTIONS, not just the skills list.

Candidate:
---
{candidate_json}
---

Return a JSON object with exactly these keys:

- career_shows_retrieval_work (bool): does their career history *text* (job descriptions) describe
  actual retrieval/search/ranking work? Not just "uses Elasticsearch" but designed/shipped retrieval systems.

- has_production_deployment (bool): did they actually ship ML systems to real users at scale (>10k daily)?
  Not POCs, not "contributed to", not client-managed. Actually owned in production.

- production_pattern (str): one of ["always_prod", "research_to_prod", "mostly_poc", "unclear"].

- work_domain (str): the actual domain of their production work based on descriptions.
  One of: ["retrieval", "ranking", "nlp", "recommendation", "computer_vision", "speech",
  "general_ml", "data_engineering", "other"]

- fit_summary (str): 1-2 sentences summarizing fit for a Senior AI Engineer / retrieval role.
  Be honest about gaps. Reference specific facts from the profile (company names, years, tools used).
  Don't mention skills that aren't in the profile.

- concerns (list[str]): 0-3 specific concerns. Each is a short phrase. Examples:
  "services background only", "LangChain-only, no retrieval depth", "120-day notice period",
  "title is junior despite 6 years", "strong GitHub but no prod scale described"
"""


def _load_llm_cache() -> dict:
    if LLM_PARSE_CACHE.exists():
        with open(LLM_PARSE_CACHE) as f:
            return json.load(f)
    return {}


def _save_llm_cache(cache: dict) -> None:
    LLM_PARSE_CACHE.parent.mkdir(parents=True, exist_ok=True)
    with open(LLM_PARSE_CACHE, "w") as f:
        json.dump(cache, f)


# Module-level singleton: load once per process, never re-read from disk on every call.
# Previously each llm_parse() call did a full JSON read + write (O(n) per candidate).
_llm_cache_singleton: dict | None = None


def _get_llm_cache() -> dict:
    global _llm_cache_singleton
    if _llm_cache_singleton is None:
        _llm_cache_singleton = _load_llm_cache()
    return _llm_cache_singleton


def llm_parse(raw: dict, model: str = "gpt-4o-mini") -> LLMEnrichedProfile:
    """
    Deep LLM parse of a single candidate. Cached by candidate_id.
    Call only on candidates that passed the rule-based filter.
    """
    cid = raw["candidate_id"]
    cache = _get_llm_cache()

    if cid in cache:
        return LLMEnrichedProfile(**cache[cid])

    # Build a compact version of the candidate to keep prompt tokens low
    compact = {
        "candidate_id": cid,
        "title": raw["profile"]["current_title"],
        "years_of_experience": raw["profile"]["years_of_experience"],
        "headline": raw["profile"]["headline"],
        "summary": raw["profile"]["summary"],
        "career_history": [
            {
                "company": r["company"],
                "title": r["title"],
                "industry": r["industry"],
                "duration_months": r["duration_months"],
                "description": r["description"],
            }
            for r in raw["career_history"]
        ],
        "skills_advanced_expert": [
            s["name"] for s in raw.get("skills", [])
            if s["proficiency"] in ("advanced", "expert")
        ][:15],
    }

    prompt = _LLM_PARSE_PROMPT.format(candidate_json=json.dumps(compact, indent=2))
    result = call_llm_json(prompt, model=model)

    profile = LLMEnrichedProfile(candidate_id=cid, **result)

    cache[cid] = profile.model_dump()  # cache is the singleton — mutates in place
    _save_llm_cache(cache)             # one disk write per new entry, not per call

    return profile
