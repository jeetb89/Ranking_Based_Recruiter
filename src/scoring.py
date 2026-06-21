"""
Scoring — Steps 13 & 17.

Hybrid multi-signal ranker. Each sub-score is 0–100.
Weights are a config dict — change the dict to retune without touching logic.

Sub-scores (0–100 each):
  semantic_score   — cosine similarity × 100
  skill_score      — % must-haves matched ×70 + % nice-to-haves ×30
  experience_score — 100 in range, linearly decays outside
  domain_score     — 100 retrieval/NLP, 60 adjacent, 30 unrelated
  trajectory_score — 100 growing, 60 flat, 30 declining

Final = weighted_sum(sub-scores) × behavioral_multiplier [0.5–1.0]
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
    "semantic":   0.30,
    "skill":      0.30,
    "experience": 0.15,
    "domain":     0.15,
    "trajectory": 0.10,
}

# Behavioral is a multiplier [0.5, 1.0], not a weighted term
# — keeps engagement signals impactful without distorting sub-score inspection
BEHAVIORAL_MULTIPLIER_RANGE = (0.8, 1.0)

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


def skill_score(jd, raw: dict) -> float:
    """
    50% JD-keyword match + 50% retrieval depth (retrieval_score).
    JD-keyword match = must-haves×70 + nice-to-haves×30, capped at 100.
    retrieval_score captures actual retrieval tooling depth independently of JD phrasing.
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
    ret = retrieval_score(raw)  # 0-100 from tiered retrieval skill detection
    return 0.5 * jd_match + 0.5 * ret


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
    100 if retrieval/NLP domain; 60 if adjacent (general ML, data eng);
    30 if unrelated (CV-only, speech-only). Returns 0–100.
    Penalises CV/speech without retrieval — explicit JD disqualifier.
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

    # Exact match: retrieval/NLP focused
    if ret_hits >= 4 or (ret_hits >= 2 and nlp_hits >= 2):
        base = 100.0
    elif ret_hits >= 1 or nlp_hits >= 3:
        base = 80.0
    elif nlp_hits >= 1 or de_hits >= 2:
        base = 60.0   # adjacent
    else:
        base = 30.0   # unrelated

    # Penalty: strong CV/speech with no retrieval
    if (cv_hits + sp_hits) > ret_hits + 1 and ret_hits < 2:
        base = min(base, 40.0)

    return base


def trajectory_score(profile: RuleBasedProfile) -> float:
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

    return max(base, 0.0)


def behavioral_score(raw: dict) -> float:
    """
    Engagement + availability signals. Returns 0–100.
    Used as multiplier [0.5, 1.0], NOT as a weighted sub-score term.
    """
    rs = raw["redrob_signals"]
    last_active = date.fromisoformat(rs["last_active_date"])
    days_inactive = (TODAY - last_active).days

    recency    = max(0.0, 1.0 - days_inactive / 180)
    resp       = rs["recruiter_response_rate"]
    notice     = rs["notice_period_days"]
    notice_s   = 1.0 if notice <= 30 else (0.7 if notice <= 60 else (0.4 if notice <= 90 else 0.1))
    open_bonus = 0.15 if rs["open_to_work_flag"] else 0.0
    gh         = rs["github_activity_score"]
    gh_s       = min(gh / 100 * 0.15, 0.15) if gh > 0 else 0.0
    icr        = rs.get("interview_completion_rate", 0.8)

    raw_score = recency * 0.35 + resp * 0.25 + notice_s * 0.15 + open_bonus + gh_s + icr * 0.1
    return min(raw_score, 1.0) * 100  # 0-100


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
    """Converts 0-100 behavioral score to multiplier [0.5, 1.0]."""
    lo, hi = BEHAVIORAL_MULTIPLIER_RANGE
    return lo + (bscore_0_100 / 100) * (hi - lo)


def final_score(sem: float, sk: float, exp: float, dom: float, traj: float, beh: float) -> float:
    """
    Weighted sum of sub-scores (all 0-100) × behavioral multiplier.
    Returns 0-100.
    """
    ws = (
        WEIGHTS["semantic"]   * sem
        + WEIGHTS["skill"]    * sk
        + WEIGHTS["experience"] * exp
        + WEIGHTS["domain"]   * dom
        + WEIGHTS["trajectory"] * traj
    )
    return ws * behavioral_multiplier(beh)


# ---------------------------------------------------------------------------
# Full candidate scorer
# ---------------------------------------------------------------------------

def score_candidate(
    raw: dict,
    jd,
    sem: float,  # semantic_score 0-100; pass 50.0 as neutral when embeddings unavailable
    profile: Optional[RuleBasedProfile] = None,
) -> dict:
    """
    Compute all sub-scores for one candidate. Returns a flat dict (DataFrame row).
    jd: ParsedJD or any duck-typed object with must_have_skills, min_years, etc.
    sem: precomputed semantic_score (call semantic_score(jd_emb, cand_emb) before this).
    """
    if profile is None:
        profile = rule_parse(raw)

    sk   = skill_score(jd, raw)
    exp  = experience_score(jd, raw)
    dom  = domain_score(jd, raw)
    traj = trajectory_score(profile)
    beh  = behavioral_score(raw)
    fs   = final_score(sem, sk, exp, dom, traj, beh)

    # Internal diagnostics kept for debugging
    ts = title_score(raw)
    rs = retrieval_score(raw)

    return {
        "candidate_id":     raw["candidate_id"],
        "title":            raw["profile"]["current_title"],
        "company":          raw["profile"]["current_company"],
        "yoe":              raw["profile"]["years_of_experience"],
        "country":          raw["profile"]["country"],
        "score":            round(fs, 2),
        # Spec sub-scores (0-100)
        "semantic_score":   round(sem, 1),
        "skill_score":      round(sk, 1),
        "experience_score": round(exp, 1),
        "domain_score":     round(dom, 1),
        "trajectory_score": round(traj, 1),
        "behavioral_score": round(beh, 1),
        "behavioral_mult":  round(behavioral_multiplier(beh), 3),
        # Diagnostic internals
        "title_score":      round(ts, 1),
        "retrieval_score":  round(rs, 1),
        "n_retrieval_adv":  profile.n_retrieval_adv,
        "trajectory_pattern": profile.trajectory.pattern,
        "red_flags":        "|".join(profile.red_flags),
        "open_to_work":     raw["redrob_signals"]["open_to_work_flag"],
        "notice_days":      raw["redrob_signals"]["notice_period_days"],
        "resp_rate":        raw["redrob_signals"]["recruiter_response_rate"],
        "github":           raw["redrob_signals"]["github_activity_score"],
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
    jd_embedding: if provided, computes semantic_score via cosine; pass None to use 50.0 placeholder.
    """
    from src.parsers.candidate_parser import rule_parse as _rule_parse

    if jd_embedding is not None:
        similarities = compute_similarities(candidates, jd_embedding, emb_cache)
    else:
        similarities = {}

    rows = []
    for raw in candidates:
        cid = raw["candidate_id"]
        # 50.0 = neutral placeholder when embeddings not available
        raw_sim = similarities.get(cid, 0.5)  # cosine, not yet ×100
        sem = raw_sim * 100 if cid in similarities else 50.0
        profile = _rule_parse(raw)
        row = score_candidate(raw, jd, sem, profile)
        rows.append(row)

    df = pd.DataFrame(rows)
    df = df.sort_values("score", ascending=False).reset_index(drop=True)
    df["rank"] = df.index + 1
    return df
