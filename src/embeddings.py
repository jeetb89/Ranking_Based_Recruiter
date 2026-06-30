"""
Embeddings — Step 12.

Pre-computes and caches embeddings for the JD and all candidates that passed the hard filter.
No API calls happen during ranking — this module is run once during pre-computation.

The embedding text is constructed from structured candidate data (title, career descriptions,
advanced skills) rather than the raw profile dump — cleaner signal, fewer tokens.
"""

from __future__ import annotations

import json
import math
import pickle
from pathlib import Path
from typing import Optional

from src.utils.llm import get_embedding, batch_embed_texts

CACHE_DIR = Path(__file__).parent.parent / "cache"
EMB_CACHE_PATH = CACHE_DIR / "candidate_embeddings.pkl"
JD_EMB_CACHE_PATH = CACHE_DIR / "jd_embedding.pkl"


# ---------------------------------------------------------------------------
# Text construction
# ---------------------------------------------------------------------------

def embed_candidate(raw: dict) -> list[float]:
    """
    Step 16 interface: embed a candidate. Thin wrapper around get_embedding
    using the structured candidate text format.
    """
    return get_embedding(build_candidate_text(raw))


def embed_jd(jd) -> list[float]:
    """
    Step 16 interface: embed a ParsedJD object.
    Uses a structured string: Role, must-haves, domain.
    """
    text = build_jd_text_from_parsed(jd)
    return get_embedding(text)


def build_candidate_text(raw: dict) -> str:
    """
    Structured embedding text — spec format:
    "Experience: {years}y. Skills: {skills}. Companies: {companies}. {descriptions}"
    """
    p = raw["profile"]
    ch = raw.get("career_history", [])
    skills = raw.get("skills", [])

    adv_skills = [s["name"] for s in skills if s["proficiency"] in ("advanced", "expert")][:12]
    all_skill_names = [s["name"] for s in skills if s["proficiency"] in ("advanced", "expert", "intermediate")][:20]
    companies = [r["company"] for r in ch][:5]

    sorted_ch = sorted(ch, key=lambda r: r.get("start_date", ""), reverse=True)
    career_parts = []
    for role in sorted_ch[:4]:
        desc = role.get("description", "").strip()[:350]
        career_parts.append(f"{role['title']} at {role['company']}: {desc}")

    text = (
        f"Experience: {p['years_of_experience']}y. "
        f"Title: {p['current_title']}. "
        f"Skills: {', '.join(all_skill_names)}. "
        f"Advanced: {', '.join(adv_skills)}. "
        f"Companies: {', '.join(companies)}. "
        f"Industry: {p.get('current_industry', '')}. "
        f"Summary: {p.get('summary', '')[:250]}\n"
        + "\n".join(career_parts)
    )
    return text[:2000]


def build_jd_text_from_parsed(jd) -> str:
    """
    Spec format for JD embedding:
    "Role: {title}. Must have: {skills}. Domain: {domain}. ..."
    Works with ParsedJD objects or any duck-typed object with the right attributes.
    """
    must = ", ".join(getattr(jd, "must_have_skills", [])[:15])
    nice = ", ".join(getattr(jd, "nice_to_have_skills", [])[:8])
    domains = ", ".join(getattr(jd, "core_domains", []))
    exp = f"{getattr(jd, 'min_years', 5)}-{getattr(jd, 'max_years', 9)} years"
    req_exp = ", ".join(getattr(jd, "required_experience_types", [])[:5])

    return (
        f"Role: Senior AI Engineer. "
        f"Must have: {must}. "
        f"Domain: {domains}. "
        f"Experience: {exp}. "
        f"Nice to have: {nice}. "
        f"Required experience types: {req_exp}."
    )[:1500]


def build_jd_text(jd_raw: str) -> str:
    """Build embedding text from raw JD string (used when ParsedJD not available)."""
    return jd_raw[:2500]


# ---------------------------------------------------------------------------
# Cosine similarity
# ---------------------------------------------------------------------------

def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


# ---------------------------------------------------------------------------
# JD embedding
# ---------------------------------------------------------------------------

def get_jd_embedding(jd_text: str, model: str = "text-embedding-3-small") -> list[float]:
    """Embed the JD requirements. Cached on disk."""
    if JD_EMB_CACHE_PATH.exists():
        with open(JD_EMB_CACHE_PATH, "rb") as f:
            return pickle.load(f)

    emb = get_embedding(build_jd_text(jd_text), model=model)

    JD_EMB_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(JD_EMB_CACHE_PATH, "wb") as f:
        pickle.dump(emb, f)

    return emb


# ---------------------------------------------------------------------------
# Candidate embeddings — batch with progress
# ---------------------------------------------------------------------------

def load_candidate_embeddings() -> dict[str, list[float]]:
    """Load the pre-computed candidate embedding cache. Returns {} if not yet computed."""
    if EMB_CACHE_PATH.exists():
        with open(EMB_CACHE_PATH, "rb") as f:
            return pickle.load(f)
    return {}


def save_candidate_embeddings(cache: dict[str, list[float]]) -> None:
    EMB_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(EMB_CACHE_PATH, "wb") as f:
        pickle.dump(cache, f)


def compute_candidate_embeddings(
    candidates: list[dict],
    model: str = "text-embedding-3-small",
    batch_size: int = 100,
    verbose: bool = True,
) -> dict[str, list[float]]:
    """
    Compute embeddings for all candidates using batched API calls.
    Skips already-cached candidates. Returns candidate_id → embedding dict.

    One API call per batch_size texts (default 100), so 500 candidates → 5 API calls
    instead of 500 sequential calls.
    """
    cache = load_candidate_embeddings()
    to_compute = [c for c in candidates if c["candidate_id"] not in cache]

    if verbose:
        print(f"Embedding: {len(cache)} already cached, {len(to_compute)} to compute")

    if not to_compute:
        return cache

    ids = [c["candidate_id"] for c in to_compute]
    texts = [build_candidate_text(c) for c in to_compute]

    if verbose:
        n_batches = math.ceil(len(texts) / batch_size)
        print(f"  {len(texts)} candidates → {n_batches} API batch call(s) of up to {batch_size}")

    embeddings = batch_embed_texts(texts, model=model, batch_size=batch_size)

    for cid, emb in zip(ids, embeddings):
        cache[cid] = emb

    save_candidate_embeddings(cache)
    if verbose:
        print(f"  Saved {len(cache)} embeddings to cache")
    return cache


def compute_similarities(
    candidates: list[dict],
    jd_embedding: list[float],
    emb_cache: Optional[dict[str, list[float]]] = None,
) -> dict[str, float]:
    """
    Compute cosine similarity between each candidate and the JD.
    Returns {candidate_id: similarity_score}.
    """
    if emb_cache is None:
        emb_cache = load_candidate_embeddings()

    return {
        raw["candidate_id"]: cosine(emb_cache[raw["candidate_id"]], jd_embedding)
        for raw in candidates
        if raw["candidate_id"] in emb_cache
    }
