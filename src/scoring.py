"""
Scoring — Steps 13 & 17.

Hybrid multi-signal ranker. Each sub-score is 0–100.
Weights are a config dict — change the dict to retune without touching logic.

Sub-scores (0–100 each):
  skill_match    — must-have keyword match + assessment score validation
  skill_depth    — duration_months × proficiency × endorsements for IR skills
  experience     — years vs JD range (linear decay outside)
  trajectory     — seniority growth, tenure stability, product vs services
  semantic       — embedding cosine similarity (placeholder 50 when not pre-computed)
  domain         — retrieval/NLP vs adjacent vs unrelated
  quality        — verifications + completeness + assessment coverage
  demand         — profile views/saves/searches (recruiter market signal)

Final = weighted_sum(sub-scores) × hireability_multiplier [0.8, 1.0]
      × trap_penalty (0.2 if is_likely_trap, else 1.0)
"""

from __future__ import annotations

import re
from datetime import date
from typing import Optional

import pandas as pd

from src.parsers.candidate_parser import RuleBasedProfile, rule_parse
from src.embeddings import compute_similarities

TODAY = date(2026, 6, 12)

# ---------------------------------------------------------------------------
# Weight configuration — edit here to tune
# ---------------------------------------------------------------------------

WEIGHTS: dict[str, float] = {
    "skill_match": 0.33,  # must-haves matched + assessment validation
    "skill_depth": 0.22,  # duration × proficiency × endorsements
    "experience":  0.17,  # years vs JD range
    "trajectory":  0.12,  # seniority growth, tenure stability
    "domain":      0.06,  # industry/domain match
    "quality":     0.05,  # verifications + completeness + assessed skills
    "demand":      0.05,  # profile views/saves/searches
    # semantic (embedding cosine) removed: candidates submit no embeddings,
    # so the score was a flat 50.0 for every candidate — zero differentiation.
    # Its 10% weight is redistributed proportionally across the remaining criteria.
}

# Hireability multiplier range — availability + engagement signals
# [0.8, 1.0]: max 20% downside so great technical candidates aren't buried
# by engagement noise (validated against gold set)
HIREABILITY_MULTIPLIER_RANGE = (0.8, 1.0)

# Keep alias for backward compat with pipeline.py reasoning code
BEHAVIORAL_MULTIPLIER_RANGE = HIREABILITY_MULTIPLIER_RANGE

assert abs(sum(WEIGHTS.values()) - 1.0) < 1e-9, "Weights must sum to 1.0"


# ---------------------------------------------------------------------------
# Individual sub-scorers
# ---------------------------------------------------------------------------

_AI_ML_PATTERNS = [
    r"ml engineer", r"machine learning engineer", r"ai engineer",
    r"nlp engineer", r"data scientist", r"applied ml", r"applied scientist",
    r"ai research", r"ai specialist", r"research engineer",
    r"staff machine learning", r"lead ai", r"senior ml", r"senior ai",
    r"senior nlp", r"senior data scientist", r"principal ml", r"principal ai",
]

_SENIORITY_BONUS = {
    "staff": 0.1, "principal": 0.1, "lead": 0.08, "senior": 0.05,
    "junior": -0.1, "associate": -0.05,
}

_RETRIEVAL_TIER1 = {
    # Core IR — exactly what the JD requires
    "elasticsearch", "opensearch", "faiss", "pinecone", "weaviate", "qdrant",
    "milvus", "pgvector", "chroma", "typesense",
    "dense retrieval", "hybrid search", "bm25",
    "learning to rank", "information retrieval",
    "sentence transformers", "sentence-transformers",
    "bi-encoder", "cross-encoder", "reranking", "reranker",
    "vector search", "semantic search",
}

_RETRIEVAL_TIER2 = {
    # Signals understanding but less direct
    "embeddings", "text embeddings", "ann search",
    "ndcg", "mrr", "map@k", "hnsw",
    "query expansion", "colbert", "splade",
}

_DOMAIN_KEYWORDS = {
    "retrieval": [
        "retrieval", "search", "ranking", "recommendation", "vector", "similarity",
        "elasticsearch", "opensearch", "faiss", "hybrid search", "bm25",
        "information retrieval", "query", "index", "re-rank",
    ],
    "nlp": [
        "nlp", "natural language", "text classification", "named entity", "bert",
        "transformer", "language model", "summarization", "question answering",
        "sentiment", "intent", "slot filling",
    ],
    "cv": ["computer vision", "image classification", "object detection", "yolo", "opencv"],
    "speech": ["speech recognition", "asr", "tts", "text-to-speech", "audio"],
    "data_eng": ["data pipeline", "etl", "airflow", "spark", "kafka", "dbt"],
}

# Per-domain skill keywords used for JD-aware depth scoring.
# These are the skills where "advanced/expert + duration" carries real signal
# for that particular domain — distinct from the broad domain_score keyword lists.
_DOMAIN_DEPTH_TERMS: dict[str, list[str]] = {
    "retrieval":      list(_RETRIEVAL_TIER1) + list(_RETRIEVAL_TIER2),
    "ranking":        list(_RETRIEVAL_TIER1) + list(_RETRIEVAL_TIER2),
    "recommendation": list(_RETRIEVAL_TIER1) + list(_RETRIEVAL_TIER2),
    "nlp": [
        "bert", "gpt", "transformers", "huggingface", "spacy", "nltk",
        "text classification", "named entity recognition", "question answering",
        "summarization", "sentiment analysis", "llm", "language model",
        "rag", "langchain", "llamaindex", "openai", "fine-tuning", "finetuning",
        "seq2seq", "attention", "masked language model",
    ],
    "cv": [
        "pytorch", "tensorflow", "opencv", "yolo", "detectron",
        "object detection", "image classification", "computer vision",
        "torchvision", "resnet", "efficientnet", "instance segmentation",
        "semantic segmentation", "pillow", "albumentations",
    ],
    "speech": [
        "wav2vec", "whisper", "kaldi", "librosa", "pyaudio",
        "asr", "tts", "speech recognition", "text-to-speech",
        "speaker diarization", "voice activity detection",
    ],
    "data_eng": [
        "spark", "kafka", "airflow", "hadoop", "hive", "presto", "trino",
        "flink", "databricks", "dbt", "etl", "data pipeline",
        "redshift", "bigquery", "snowflake", "delta lake", "iceberg",
        "nifi", "luigi", "prefect", "dagster",
    ],
    "data_engineering": [  # alias
        "spark", "kafka", "airflow", "hadoop", "hive", "presto", "trino",
        "flink", "databricks", "dbt", "etl", "data pipeline",
        "redshift", "bigquery", "snowflake",
    ],
}


def _jd_relevant_keywords(jd) -> set:
    """
    Union of domain depth terms + JD must/nice-to-have skills.
    Used to decide which skills count for skill_depth_score and domain_keyword_score.
    """
    domains = {d.lower() for d in getattr(jd, "core_domains", ["retrieval", "nlp"])}
    kws: set = set()
    for d in domains:
        kws.update(_DOMAIN_DEPTH_TERMS.get(d, []))
    for s in getattr(jd, "must_have_skills", []):
        kws.add(s.lower())
    for s in getattr(jd, "nice_to_have_skills", []):
        kws.add(s.lower())
    return kws


def _domain_keyword_score(jd, raw: dict) -> float:
    """
    How densely the candidate's text (skills + career) matches JD domain keywords.
    Replaces the hardcoded retrieval_score() call inside skill_score() so that
    a CV engineer scores high on a CV JD, not a retrieval JD.
    Returns 0-100.
    """
    relevant_kws = _jd_relevant_keywords(jd)
    if not relevant_kws:
        return retrieval_score(raw)  # safe fallback

    all_text = (
        " ".join(s["name"].lower() for s in raw.get("skills", []))
        + " "
        + " ".join(r.get("description", "").lower() for r in raw.get("career_history", []))
    )
    hits = sum(1 for kw in relevant_kws if kw in all_text)
    # Threshold = 15% of the JD keyword pool, minimum 8 hits.
    # Prevents premature saturation when the pool is large (50+ keywords).
    threshold = max(8, len(relevant_kws) * 0.15)
    return min(hits / threshold, 1.0) * 100.0


# ---------------------------------------------------------------------------
# Step 17 spec functions — all return 0-100
# ---------------------------------------------------------------------------

def semantic_score(jd_emb: list[float], cand_emb: list[float]) -> float:
    """Cosine similarity × 100. Returns 0–100."""
    import math
    dot = sum(a * b for a, b in zip(jd_emb, cand_emb))
    na = math.sqrt(sum(a * a for a in jd_emb))
    nb = math.sqrt(sum(b * b for b in cand_emb))
    if na == 0 or nb == 0:
        return 0.0
    return (dot / (na * nb)) * 100


def _assessment_adjustment(raw: dict) -> float:
    """
    Bonus/penalty from Redrob's verified skill assessments.
    Assessment scores (0-100) are far more reliable than self-reported proficiency.
    Applies only to IR/NLP-relevant skills. Returns adjustment in [-15, +15].
    """
    assessments = raw.get("redrob_signals", {}).get("skill_assessment_scores", {})
    if not assessments:
        return 0.0

    _IR_ASSESSMENT_KEYWORDS = {
        "nlp", "natural language", "information retrieval", "retrieval",
        "vector", "search", "elasticsearch", "embedding", "machine learning",
        "deep learning", "recommendation", "ranking",
    }

    adjustment = 0.0
    for skill_name, score in assessments.items():
        name_lower = skill_name.lower()
        if any(kw in name_lower for kw in _IR_ASSESSMENT_KEYWORDS):
            if score >= 75:
                adjustment += 8.0    # verified high competence
            elif score >= 60:
                adjustment += 4.0
            elif score < 40:
                adjustment -= 6.0    # claimed skill but failed assessment

    return max(-15.0, min(15.0, adjustment))


def skill_score(jd, raw: dict) -> float:
    """
    50% JD-keyword match + 50% JD-domain keyword density, ± assessment adjustment.
    JD-keyword match = must-haves×70 + nice-to-haves×30.
    _domain_keyword_score captures tooling depth for THIS JD's domain (not always retrieval).
    assessment_adjustment validates claimed skills via Redrob's own test scores.
    Returns 0–100.
    """
    all_text = (
        " ".join(s["name"].lower() for s in raw.get("skills", []))
        + " "
        + " ".join(r.get("description", "").lower() for r in raw.get("career_history", []))
    )

    must_haves = getattr(jd, "must_have_skills", [])
    nice_haves = getattr(jd, "nice_to_have_skills", [])

    must_matched = sum(1 for mh in must_haves if mh.lower() in all_text)
    nice_matched = sum(1 for nh in nice_haves if nh.lower() in all_text)

    must_pct = must_matched / len(must_haves) if must_haves else 0.0
    nice_pct = nice_matched / len(nice_haves) if nice_haves else 0.0

    jd_match = must_pct * 70 + nice_pct * 30
    domain_density = _domain_keyword_score(jd, raw)
    base = 0.5 * jd_match + 0.5 * domain_density
    return min(100.0, max(0.0, base + _assessment_adjustment(raw)))


def skill_depth_score(jd, raw: dict) -> float:
    """
    Depth of experience in skills relevant to THIS JD's domains + must-haves.

    Per-skill depth score:
      depth = duration_score × 0.50 + proficiency_score × 0.30 + endorsement_score × 0.20

    duration_score  = min(duration_months / 60, 1.0)   — 60 months = max depth
    proficiency     = 1.0 (expert), 0.75 (advanced), 0.45 (intermediate)
    endorsement     = min(endorsements / 40, 1.0)       — 40 endorsements = full signal

    Only advanced/expert skills that match JD-relevant keywords count.
    Returns 0–100.
    """
    skills = raw.get("skills", [])
    relevant_kws = _jd_relevant_keywords(jd)

    # Plausibility cap: a skill can't have been used longer than the candidate's full career
    total_career_months = max(
        sum(r.get("duration_months", 0) for r in raw.get("career_history", [])),
        1,
    )

    prof_weight = {"expert": 1.0, "advanced": 0.75, "intermediate": 0.45, "beginner": 0.15}

    jd_depths = []
    for s in skills:
        name_lower = s["name"].lower()
        # Skill must match at least one JD-relevant keyword (substring in either direction)
        if not any(kw in name_lower or name_lower in kw for kw in relevant_kws):
            continue
        prof = s.get("proficiency", "intermediate")
        if prof not in ("advanced", "expert"):
            continue
        claimed = s.get("duration_months", 0)
        plausible = min(claimed, total_career_months)  # cap at total career length
        dur = min(plausible / 60.0, 1.0)
        pw  = prof_weight.get(prof, 0.45)
        end = min(s.get("endorsements", 0) / 40.0, 1.0)
        jd_depths.append(dur * 0.50 + pw * 0.30 + end * 0.20)

    if not jd_depths:
        return 0.0

    jd_depths.sort(reverse=True)
    avg_depth = sum(jd_depths[:5]) / min(len(jd_depths), 5)

    # Coverage bonus: 5+ matching JD-relevant skills = 1.0
    coverage = min(len(jd_depths) / 5.0, 1.0)
    return min(avg_depth * 0.70 + coverage * 0.30, 1.0) * 100.0


def quality_score(raw: dict) -> float:
    """
    Profile quality: verifications + completeness + assessment coverage.

    Verifications (30 pts): email + phone + linkedin
    Completeness  (30 pts): profile_completeness_score / 100
    Assessments   (40 pts): number of assessments + average score on relevant skills

    Returns 0–100.
    """
    rs = raw.get("redrob_signals", {})

    verif = (
        int(rs.get("verified_email", False))
        + int(rs.get("verified_phone", False))
        + int(rs.get("linkedin_connected", False))
    ) / 3.0 * 30.0

    completeness = rs.get("profile_completeness_score", 0.0) / 100.0 * 30.0

    assessments = rs.get("skill_assessment_scores", {})
    if assessments:
        n_cov = min(len(assessments) / 4.0, 1.0)   # 4+ assessments = full coverage
        avg_s = sum(assessments.values()) / len(assessments) / 100.0
        assess_pts = (n_cov * 0.40 + avg_s * 0.60) * 40.0
    else:
        assess_pts = 0.0

    return min(verif + completeness + assess_pts, 100.0)


def demand_score(raw: dict) -> float:
    """
    Recruiter market signal + public engineering activity.

    Thresholds calibrated to population p90:
      profile_views_received_30d  → p90 = 86  (cap 90)
      saved_by_recruiters_30d     → p90 = 15  (cap 15)
      search_appearance_30d       → p90 = 226 (cap 230)
      connection_count            → p90 = 595 (cap 600)
      github_activity_score       → already 0-100; -1 means no account

    Returns 0–100.
    """
    rs = raw.get("redrob_signals", {})
    views   = min(rs.get("profile_views_received_30d", 0)  / 90.0,  1.0)
    saved   = min(rs.get("saved_by_recruiters_30d", 0)     / 15.0,  1.0)
    search  = min(rs.get("search_appearance_30d", 0)       / 230.0, 1.0)
    conns   = min(rs.get("connection_count", 0)            / 600.0, 1.0)
    github_raw = rs.get("github_activity_score", -1)
    github  = (github_raw / 100.0) if github_raw >= 0 else 0.0
    return (views * 0.25 + saved * 0.25 + search * 0.15 + conns * 0.10 + github * 0.25) * 100.0


def experience_score(jd, raw: dict) -> float:
    """
    100 if in jd range, linearly decays outside.
    Returns 0–100.
    """
    yoe = raw["profile"]["years_of_experience"]
    min_y = getattr(jd, "min_years", 5)
    max_y = getattr(jd, "max_years", 9)

    if min_y <= yoe <= max_y:
        return 100.0
    if yoe < min_y:
        gap = min_y - yoe
        return max(0.0, 100.0 - gap * 18)   # -18 per year below min
    # yoe > max_y
    gap = yoe - max_y
    return max(10.0, 100.0 - gap * 10)      # -10 per year above max, floor 10


def domain_score(jd, raw: dict) -> float:
    """
    Scores domain relevance against JD's core_domains.

    Base logic: count keyword hits per domain bucket, then score by
    how well the candidate's primary domain aligns with JD requirements.
    JD's core_domains list shifts which buckets are "primary" vs "adjacent".
    Returns 0–100.
    """
    ch = raw.get("career_history", [])
    skills = raw.get("skills", [])
    title = raw["profile"]["current_title"].lower()

    all_text = " ".join(
        [title]
        + [r.get("description", "").lower() for r in ch]
        + [s["name"].lower() for s in skills]
    )

    domain_hits = {
        d: sum(1 for kw in kws if kw in all_text)
        for d, kws in _DOMAIN_KEYWORDS.items()
    }

    ret_hits = domain_hits["retrieval"]
    nlp_hits = domain_hits["nlp"]
    cv_hits  = domain_hits["cv"]
    sp_hits  = domain_hits["speech"]
    de_hits  = domain_hits["data_eng"]

    # Derive which domains the JD cares about
    jd_domains = {d.lower() for d in getattr(jd, "core_domains", ["retrieval", "nlp"])}

    # Map JD domain names → hit buckets
    _bucket_map = {
        "retrieval": ret_hits, "ranking": ret_hits, "recommendation": ret_hits,
        "nlp": nlp_hits, "cv": cv_hits, "speech": sp_hits,
        "data_eng": de_hits, "data_engineering": de_hits,
    }
    primary_hits = sum(_bucket_map.get(d, 0) for d in jd_domains)

    # Score: primary domain hits drive the base; secondary hits are adjacent
    if primary_hits >= 4:
        base = 100.0
    elif primary_hits >= 2:
        base = 85.0
    elif primary_hits >= 1:
        base = 70.0
    elif de_hits >= 2 or nlp_hits >= 1:
        base = 50.0   # adjacent but not what JD asked for
    else:
        base = 25.0   # unrelated

    # Penalty: strong signal in domains the JD explicitly does NOT want
    non_jd_hits = sum(
        v for d, v in _bucket_map.items()
        if d not in jd_domains and v > 0
    )
    if non_jd_hits > primary_hits + 1 and primary_hits < 2:
        base = min(base, 40.0)

    return base


_PROD_KEYWORDS = {
    "production", "deployed to production", "shipped", "serving", "at scale",
    "million users", "millions of", "real-time serving", "live system",
    "sla", "latency slo", "throughput", "qps", "rps", "prod environment",
}


def _production_signal(raw: dict) -> float:
    """
    Rule-based proxy for LLMEnrichedProfile.has_production_deployment.
    Scans career descriptions for evidence of shipped, at-scale systems.
    Returns 0.0–1.0. 4+ distinct production keywords → 1.0.
    """
    all_desc = " ".join(r.get("description", "").lower() for r in raw.get("career_history", []))
    hits = sum(1 for kw in _PROD_KEYWORDS if kw in all_desc)
    return min(hits / 4.0, 1.0)


def trajectory_score(profile: RuleBasedProfile, raw: dict = None) -> float:
    """Returns 0–100. 100=strong growth, 60=flat, 30=declining/management."""
    t = profile.trajectory
    base = {
        "strong_growth":      100.0,
        "growth":              80.0,
        "services_to_product": 65.0,
        "flat":                60.0,
        "unclear":             50.0,
        "research_drift":      35.0,
        "management_shift":    20.0,
    }.get(t.pattern, 50.0)

    # Bonus for sustained AI+product time
    if min(t.total_ai_months, t.total_product_months) >= 36:
        base = min(base + 10.0, 100.0)

    # Penalty for long gap
    if t.career_gap_months > 6:
        base -= 10.0

    # JD explicitly flags "switching companies every 1.5 years" as unwanted.
    # Penalise job-hopping: 3+ roles where average tenure < 18 months.
    if raw:
        ch = raw.get("career_history", [])
        if len(ch) >= 3:
            avg_tenure = sum(r.get("duration_months", 0) for r in ch) / len(ch)
            if avg_tenure < 18:
                base -= 20.0

        # Bonus for evidence of production deployments at scale (up to +10)
        base = min(base + _production_signal(raw) * 10.0, 100.0)

    return max(base, 0.0)


def behavioral_score(jd, raw: dict) -> float:
    """
    Hireability / availability signals from redrob_signals. Returns 0–100.
    Used as hireability_multiplier [0.8, 1.0] — not a weighted score term.

    Uses jd.max_notice_days and jd.preferred_locations so results differ
    across job descriptions rather than using hardcoded thresholds.

    Signals:
      recency    — last_active_date        (28%)
      resp_rate  — recruiter_response_rate (18%)
      notice     — notice_period_days      (14%)
      icr        — interview_completion_rate (9%)
      oar        — offer_acceptance_rate    (8%)
      open       — open_to_work_flag        (8%)
      resp_time  — avg_response_time_hours  (7%)
      location   — preferred_locations      (up to 8%)
    """
    rs = raw["redrob_signals"]
    last_active = date.fromisoformat(rs["last_active_date"])
    days_inactive = (TODAY - last_active).days

    recency    = max(0.0, 1.0 - days_inactive / 180)
    resp       = rs["recruiter_response_rate"]
    notice     = rs["notice_period_days"]
    icr        = rs.get("interview_completion_rate", 0.8)
    _oar_raw   = rs.get("offer_acceptance_rate", 0.7)
    oar        = 0.7 if _oar_raw < 0 else _oar_raw
    open_s     = 0.08 if rs["open_to_work_flag"] else 0.0
    avg_h      = rs.get("avg_response_time_hours", 48)
    resp_time  = 1.0 if avg_h <= 4 else (0.7 if avg_h <= 24 else (0.4 if avg_h <= 72 else 0.1))

    # Notice: score relative to JD's max_notice_days (default 60)
    max_notice = max(getattr(jd, "max_notice_days", 60), 1)
    if notice <= max_notice * 0.5:
        notice_s = 1.0    # well within limit
    elif notice <= max_notice:
        notice_s = 0.7    # within limit
    elif notice <= max_notice * 1.5:
        notice_s = 0.35   # a bit over
    else:
        notice_s = 0.1    # significantly over

    # Location: check against JD's preferred_locations (e.g. ["India", "Pune"])
    pref_locs = [p.lower() for p in getattr(jd, "preferred_locations", [])]
    location  = raw.get("profile", {}).get("location", "").lower()
    country   = raw.get("profile", {}).get("country", "").lower()
    willing   = rs.get("willing_to_relocate", False)

    loc_s = 0.0
    if pref_locs:
        if any(p in location for p in pref_locs):
            loc_s = 0.08   # exact city/region match
        elif any(p in country for p in pref_locs):
            loc_s = 0.05   # country-level match
        elif willing:
            loc_s = 0.03   # willing to relocate to preferred area
    else:
        # No location preference in JD — give a flat neutral bonus so weights still sum
        loc_s = 0.04

    raw_score = (
        recency    * 0.28
        + resp     * 0.18
        + notice_s * 0.14
        + icr      * 0.09
        + oar      * 0.08
        + open_s
        + resp_time * 0.07
        + loc_s
    )
    return min(raw_score, 1.0) * 100


def extract_trap_flags(raw: dict) -> list[str]:
    """
    Detect data integrity failures — signals that a profile may be fabricated.
    These are distinct from quality/fit red_flags in the parser.

    Calibrated against real data:
     - skill_months/career ratio p95 = 9.3x for real candidates → don't flag high ratios
     - 75% of candidates have 0 assessments → can't flag "unassessed experts"
     - career_months/YOE ratio is always ~1.0 → experience_math check uses wider bounds

    A candidate with >= 2 flags receives trap_penalty = 0.2 in final_score().
    """
    flags = []
    skills = raw.get("skills", [])
    ch = raw.get("career_history", [])
    edu = raw.get("education", [])
    rs = raw.get("redrob_signals", {})

    # 1. Expert with effectively zero duration (< 3 months is implausible for expert)
    #    Not < 6: niche tools like Pinecone or Qdrant can be "expert" after 5 months
    expert_very_short = [
        s for s in skills
        if s.get("proficiency") == "expert" and 0 < s.get("duration_months", 0) < 3
    ]
    if expert_very_short:
        flags.append("expert_duration_implausible")

    # 2. Career before education (start_date < earliest education end year)
    if ch and edu:
        try:
            first_role_year = int(min(r["start_date"] for r in ch)[:4])
            earliest_edu_end = min(e.get("end_year", 9999) for e in edu)
            if first_role_year < earliest_edu_end - 3:
                flags.append("career_before_education")
        except (ValueError, TypeError, KeyError):
            pass

    # 3. Too-perfect engagement — all key rates at 0.99+
    # Note: offer_acceptance_rate = -1 means no offers → not "perfect"
    _oar = rs.get("offer_acceptance_rate", 0)
    if (rs.get("recruiter_response_rate", 0) >= 0.99
            and rs.get("interview_completion_rate", 0) >= 0.99
            and _oar >= 0.99
            and rs.get("profile_completeness_score", 0) >= 99):
        flags.append("too_perfect")

    # 4. Expert-level claims with 0 duration (literal zero, not just short)
    expert_zero = sum(
        1 for s in skills
        if s.get("proficiency") == "expert" and s.get("duration_months", -1) == 0
    )
    if expert_zero >= 4:
        flags.append("expert_zero_duration")

    return flags


def title_score(raw: dict) -> float:
    """Internal helper: AI/ML title quality, 0–100."""
    title = raw["profile"]["current_title"].lower()
    is_ai = any(re.search(p, title) for p in _AI_ML_PATTERNS)
    if not is_ai:
        return 0.0
    base = 60.0
    for kw, bonus in _SENIORITY_BONUS.items():
        if kw in title:
            base += bonus * 100
    return min(max(base, 0.0), 100.0)


def retrieval_score(raw: dict) -> float:
    """Internal helper: retrieval skill depth, 0–100."""
    skills = raw.get("skills", [])
    skill_map = {s["name"].lower(): s["proficiency"] for s in skills}
    tier1_adv = tier1_all = tier2 = 0
    for name, prof in skill_map.items():
        if any(r in name for r in _RETRIEVAL_TIER1):
            tier1_all += 1
            if prof in ("advanced", "expert"):
                tier1_adv += 1
        elif any(r in name for r in _RETRIEVAL_TIER2):
            tier2 += 1
    return min(tier1_adv * 12 + tier1_all * 4 + tier2 * 2, 100.0)


def behavioral_multiplier(bscore_0_100: float) -> float:
    """Converts 0-100 hireability score to multiplier in HIREABILITY_MULTIPLIER_RANGE."""
    lo, hi = HIREABILITY_MULTIPLIER_RANGE
    return lo + (bscore_0_100 / 100) * (hi - lo)


def final_score(
    sk: float, depth: float, exp: float,
    dom: float, traj: float, qual: float, dem: float,
    beh: float, trap_flags: int = 0,
) -> float:
    """
    Weighted sum × hireability_multiplier × trap_penalty. Returns 0–100.
    All sub-scores are 0–100.
    trap_penalty = 0.2 if trap_flags >= 2, else 1.0.
    """
    ws = (
        WEIGHTS["skill_match"] * sk
        + WEIGHTS["skill_depth"] * depth
        + WEIGHTS["experience"]  * exp
        + WEIGHTS["trajectory"]  * traj
        + WEIGHTS["domain"]      * dom
        + WEIGHTS["quality"]     * qual
        + WEIGHTS["demand"]      * dem
    )
    trap_penalty = 0.2 if trap_flags >= 2 else 1.0
    return ws * behavioral_multiplier(beh) * trap_penalty


# ---------------------------------------------------------------------------
# Full candidate scorer
# ---------------------------------------------------------------------------

def score_candidate(
    raw: dict,
    jd,
    profile: Optional[RuleBasedProfile] = None,
) -> dict:
    """
    Compute all sub-scores for one candidate. Returns a flat dict (DataFrame row).
    jd: ParsedJD or any duck-typed object with must_have_skills, min_years, etc.
    """
    if profile is None:
        profile = rule_parse(raw)

    sk    = skill_score(jd, raw)
    depth = skill_depth_score(jd, raw)
    exp   = experience_score(jd, raw)
    dom   = domain_score(jd, raw)
    traj  = trajectory_score(profile, raw)
    qual  = quality_score(raw)
    dem   = demand_score(raw)
    beh   = behavioral_score(jd, raw)

    trap_flags = extract_trap_flags(raw)
    fs = final_score(sk, depth, exp, dom, traj, qual, dem, beh, trap_flags=len(trap_flags))

    # Diagnostic internals
    ts = title_score(raw)
    rs = retrieval_score(raw)

    return {
        "candidate_id":      raw["candidate_id"],
        "title":             raw["profile"]["current_title"],
        "company":           raw["profile"]["current_company"],
        "yoe":               raw["profile"]["years_of_experience"],
        "country":           raw["profile"]["country"],
        "score":             round(fs, 2),
        # Sub-scores (0-100)
        "skill_score":       round(sk, 1),
        "skill_depth_score": round(depth, 1),
        "experience_score":  round(exp, 1),
        "domain_score":      round(dom, 1),
        "trajectory_score":  round(traj, 1),
        "quality_score":     round(qual, 1),
        "demand_score":      round(dem, 1),
        "behavioral_score":  round(beh, 1),
        "behavioral_mult":   round(behavioral_multiplier(beh), 3),
        # Diagnostic internals
        "title_score":       round(ts, 1),
        "retrieval_score":   round(rs, 1),
        "n_retrieval_adv":   profile.n_retrieval_adv,
        "trajectory_pattern": profile.trajectory.pattern,
        "red_flags":         "|".join(profile.red_flags),
        "trap_flags":        "|".join(trap_flags),
        "trap_flag_count":   len(trap_flags),
        "open_to_work":      raw["redrob_signals"]["open_to_work_flag"],
        "notice_days":       raw["redrob_signals"]["notice_period_days"],
        "resp_rate":         raw["redrob_signals"]["recruiter_response_rate"],
        "github":            raw["redrob_signals"]["github_activity_score"],
    }


# ---------------------------------------------------------------------------
# Batch rank
# ---------------------------------------------------------------------------

def rank_all(
    candidates: list[dict],
    jd,
    jd_embedding: Optional[list[float]] = None,
    emb_cache: Optional[dict] = None,
    verbose: bool = True,
) -> pd.DataFrame:
    """
    Score and rank all candidates. Returns a DataFrame sorted by score descending.
    jd: ParsedJD or duck-typed mock.
    jd_embedding / emb_cache: kept for API compatibility; not used (semantic score removed).
    """
    from src.parsers.candidate_parser import rule_parse as _rule_parse

    rows = []
    for raw in candidates:
        profile = _rule_parse(raw)
        row = score_candidate(raw, jd, profile)
        rows.append(row)

    df = pd.DataFrame(rows)
    df = df.sort_values("score", ascending=False).reset_index(drop=True)
    df["rank"] = df.index + 1
    return df
