"""
End-to-end pipeline — Step 25.

This module is the importable core. rank.py is the CLI wrapper.

Flow:
  load_jd()           → raw JD text
  get_parsed_jd()     → ParsedJD (LLM-parsed and cached) or mock (no API key)
  load_candidates()   → list[dict] from candidates.jsonl
  hard_filter()       → list[dict] survivors
  load_embeddings()   → pre-computed emb cache (from precompute step)
  score_all()         → ranked DataFrame (10k+ rows)
  rerank()            → merged DataFrame with LLM rubric scores (top-N only)
  build_reasoning()   → str per candidate for the reasoning column
  save_submission()   → outputs/team_xxx.csv in the spec format

Offline contract: during ranking (after precompute), zero network calls are made.
All LLM results live in cache/llm_cache.pkl and cache/candidate_embeddings.pkl.
"""

from __future__ import annotations

import csv
import json
import os
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Optional

import pandas as pd

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

ROOT = Path(__file__).parent.parent
DATA_DIR = ROOT / "data"
OUTPUTS_DIR = ROOT / "outputs"
CACHE_DIR = ROOT / "cache"

HACKATHON_PATHS = [
    DATA_DIR / "[PUB] India_runs_data_and_ai_challenge" / "India_runs_data_and_ai_challenge" / "candidates.jsonl",
    DATA_DIR / "India_runs_data_and_ai_challenge" / "candidates.jsonl",
]

JD_PATHS = [
    DATA_DIR / "India_runs_data_and_ai_challenge" / "job_description.docx",
    DATA_DIR / "job_description.md",
]

PARSED_JD_CACHE = CACHE_DIR / "parsed_jd.json"


# ---------------------------------------------------------------------------
# Step 1: JD loading + parsing
# ---------------------------------------------------------------------------

def load_jd() -> str:
    """Load raw JD text. Tries docx (via textutil) then markdown fallback."""
    for path in JD_PATHS:
        if not path.exists():
            continue
        if path.suffix == ".docx":
            import subprocess, tempfile
            with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as tmp:
                tmp_path = tmp.name
            result = subprocess.run(
                ["textutil", "-convert", "txt", "-stdout", str(path)],
                capture_output=True, text=True
            )
            if result.returncode == 0:
                return result.stdout
        elif path.suffix == ".md":
            return path.read_text()
    raise FileNotFoundError(f"JD not found at any of: {JD_PATHS}")


# Hard-coded mock ParsedJD — from notes/jd_manual_analysis.md
# Used when OPENAI_API_KEY is absent or parse_jd() is skipped.
MOCK_JD = SimpleNamespace(
    must_have_skills=[
        "embeddings", "retrieval", "vector", "faiss", "pinecone", "qdrant",
        "opensearch", "elasticsearch", "weaviate", "semantic search",
        "dense retrieval", "hybrid search", "reranking", "bm25",
        "information retrieval", "learning to rank", "sentence transformers",
        "ndcg", "mrr", "python",
    ],
    nice_to_have_skills=[
        "langchain", "llamaindex", "colbert", "splade", "pgvector",
        "milvus", "ann search", "query expansion", "bi-encoder", "cross-encoder",
        "mlflow", "airflow", "pytorch", "huggingface",
    ],
    core_domains=["retrieval", "nlp", "ranking", "recommendation"],
    min_years=5,
    max_years=9,
    dealbreaker_company_types=["services"],
    dealbreaker_backgrounds=["management", "academia", "non_ai"],
    required_experience_types=["production embeddings", "vector db", "eval frameworks"],
    preferred_locations=["India"],
    max_notice_days=60,
    soft_requirements=["product company experience", "open source contributions"],
)


def get_parsed_jd(jd_text: Optional[str] = None, use_llm: bool = True):
    """
    Returns ParsedJD. Falls back to MOCK_JD if no API key or use_llm=False.
    Caches parsed result to cache/parsed_jd.json — free on re-runs.
    """
    api_key = os.getenv("OPENAI_API_KEY", "")
    has_key = bool(api_key) and not api_key.startswith("your_")

    if not use_llm or not has_key:
        print("JD: using mock ParsedJD (no API key or use_llm=False)")
        return MOCK_JD

    if PARSED_JD_CACHE.exists():
        print(f"JD: loading cached ParsedJD from {PARSED_JD_CACHE}")
        from src.parsers.jd_parser import ParsedJD
        return ParsedJD.model_validate_json(PARSED_JD_CACHE.read_text())

    print("JD: parsing via LLM (gpt-4o-mini)...")
    from src.parsers.jd_parser import parse_jd
    if jd_text is None:
        jd_text = load_jd()
    parsed = parse_jd(jd_text)
    CACHE_DIR.mkdir(exist_ok=True)
    PARSED_JD_CACHE.write_text(parsed.model_dump_json(indent=2))
    return parsed


# ---------------------------------------------------------------------------
# Step 2: Candidate loading
# ---------------------------------------------------------------------------

def load_candidates() -> list[dict]:
    """Load all candidates from candidates.jsonl."""
    for path in HACKATHON_PATHS:
        if path.exists():
            t0 = time.time()
            with open(path) as f:
                cands = [json.loads(line) for line in f]
            print(f"Loaded {len(cands):,} candidates in {time.time()-t0:.1f}s from {path.name}")
            return cands
    raise FileNotFoundError(f"candidates.jsonl not found. Tried: {HACKATHON_PATHS}")


# ---------------------------------------------------------------------------
# Step 3: Hard filter
# ---------------------------------------------------------------------------

def hard_filter(candidates: list[dict]) -> list[dict]:
    from src.filters.hard_filter import batch_filter
    survivors, stats = batch_filter(candidates)
    print(stats)
    return survivors


# ---------------------------------------------------------------------------
# Step 4: Embeddings (pre-computation — requires API key)
# ---------------------------------------------------------------------------

def precompute_embeddings(survivors: list[dict], jd, verbose: bool = True) -> dict:
    """
    Compute and cache embeddings for all survivors + the JD.
    Requires OPENAI_API_KEY. Safe to re-run — skips already-cached candidates.
    """
    from src.embeddings import compute_candidate_embeddings, embed_jd, get_jd_embedding
    from src.parsers.jd_parser import load_jd_text

    print(f"Pre-computing embeddings for {len(survivors):,} candidates...")
    emb_cache = compute_candidate_embeddings(survivors, verbose=verbose)

    jd_text = load_jd()
    jd_emb = get_jd_embedding(jd_text)
    print(f"JD embedding: dim={len(jd_emb)}")

    return emb_cache, jd_emb


def load_precomputed_embeddings() -> tuple[dict, Optional[list[float]]]:
    """
    Load existing embedding caches without making any API calls.
    Returns (candidate_emb_cache, jd_embedding_or_None).
    """
    from src.embeddings import load_candidate_embeddings
    import pickle

    cand_cache = load_candidate_embeddings()

    jd_emb_path = CACHE_DIR / "jd_embedding.pkl"
    jd_emb = None
    if jd_emb_path.exists():
        with open(jd_emb_path, "rb") as f:
            jd_emb = pickle.load(f)

    return cand_cache, jd_emb


# ---------------------------------------------------------------------------
# Step 5: Scoring
# ---------------------------------------------------------------------------

def score_all(survivors: list[dict], jd, jd_emb=None, emb_cache=None) -> pd.DataFrame:
    from src.scoring import rank_all
    n = len(survivors)
    emb_info = f"with {len(emb_cache)} embeddings" if emb_cache else "semantic=50 placeholder"
    print(f"Scoring {n:,} candidates ({emb_info})...")
    t0 = time.time()
    df = rank_all(survivors, jd, jd_embedding=jd_emb, emb_cache=emb_cache, verbose=False)
    print(f"Scored in {time.time()-t0:.1f}s")
    return df


# ---------------------------------------------------------------------------
# Step 6: LLM rerank (pre-computation — requires API key)
# ---------------------------------------------------------------------------

def rerank(survivors: list[dict], ranked_df: pd.DataFrame, jd, top_n: int = 50) -> pd.DataFrame:
    """
    LLM rubric re-rank of top-N. Requires API key.
    All calls are cached — safe to re-run, returns instantly on second run.
    """
    from src.reranker import rerank_top_n, combine_scores
    print(f"Reranking top {top_n} candidates via GPT-4o-mini...")
    t0 = time.time()
    merged = rerank_top_n(survivors, ranked_df, jd, n=top_n, verbose=True)
    final = combine_scores(merged)
    print(f"Rerank done in {time.time()-t0:.1f}s")
    return final


# ---------------------------------------------------------------------------
# Step 23: Reasoning builder
# ---------------------------------------------------------------------------

def _adv_skills(raw: dict) -> list[str]:
    return [s["name"] for s in raw.get("skills", [])
            if s.get("proficiency") in ("advanced", "expert")][:6]


def build_reasoning(row: pd.Series, raw: Optional[dict] = None) -> str:
    """
    Build a specific, fact-grounded reasoning string for the submission CSV.

    Stage 4 requirements (sampled and checked by organizers):
      - References specific facts from the profile (title, company, named skills, YOE)
      - Connects to JD requirements, not generic praise
      - Acknowledges honest concerns where present
      - No hallucination — every claim must exist in the profile
      - Variation — must differ substantively between candidates
      - Rank-consistent tone

    If LLM rerank ran, uses that reasoning as the backbone.
    Otherwise builds from sub-scores + raw profile signals.
    """
    has_rerank = (
        "reasoning" in row
        and pd.notna(row.get("reasoning"))
        and str(row.get("reasoning", "")).strip()
    )

    title   = str(row.get("title", ""))
    company = str(row.get("company", ""))
    yoe     = row.get("yoe", 0)
    n_adv   = int(row.get("n_retrieval_adv", 0))
    notice  = int(row.get("notice_days", 60))
    traj    = row.get("trajectory_pattern", "flat")
    beh     = row.get("behavioral_score", 50)
    domain  = row.get("domain_score", 0)
    exp_s   = row.get("experience_score", 0)

    # Pull named retrieval skills from raw profile for specificity
    named_skills = []
    if raw:
        named_skills = [
            s["name"] for s in raw.get("skills", [])
            if s.get("proficiency") in ("advanced", "expert")
            and any(kw in s["name"].lower() for kw in (
                "retrieval", "search", "vector", "faiss", "qdrant", "elasticsearch",
                "opensearch", "weaviate", "pinecone", "bm25", "embedding",
                "ranking", "rerank", "information retrieval", "learning to rank",
                "semantic", "pgvector", "milvus",
            ))
        ][:4]

    # --- Sentence 1: role fit with specific profile facts -------------------
    if has_rerank:
        llm_text = str(row["reasoning"]).strip()
        sent1 = llm_text.split(". ")[0].rstrip(".")[:150]
    else:
        skill_detail = (
            f"with {n_adv} advanced retrieval skills"
            + (f" ({', '.join(named_skills[:3])})" if named_skills else "")
        ) if n_adv >= 3 else (
            f"with {yoe:.1f}y ML experience"
        )
        traj_phrase = {
            "strong_growth": "strong seniority growth",
            "growth": "clear upward trajectory",
            "services_to_product": "services-to-product transition",
            "flat": "stable tenure",
            "management_shift": "management-track background",
            "research_drift": "research-heavy background",
        }.get(traj, "mixed trajectory")
        sent1 = f"{title} at {company} ({yoe:.1f}y), {skill_detail}, {traj_phrase}"

    # --- Sentence 2: availability + honest concerns -------------------------
    concerns = []
    if notice > 90:
        concerns.append(f"{notice}d notice period")
    if beh < 60:
        concerns.append("lower platform engagement")
    if exp_s < 60:
        concerns.append(f"experience ({yoe:.1f}y) outside preferred range")
    if domain < 80:
        concerns.append("domain is adjacent rather than core retrieval")

    if concerns:
        sent2 = f"Note: {'; '.join(concerns)}."
    elif notice <= 30:
        sent2 = f"Available quickly ({notice}d notice), open to work."
    elif beh >= 85:
        sent2 = f"Strong engagement signals — {notice}d notice."
    else:
        sent2 = f"{notice}d notice; response rate {row.get('resp_rate', 0):.0%}."

    return f"{sent1}. {sent2}"


# ---------------------------------------------------------------------------
# Step 24: Portfolio labels
# ---------------------------------------------------------------------------

PORTFOLIO_LABELS: dict[str, tuple[str, str]] = {
    # candidate_id: (label, one-sentence justification)
    "CAND_0081846": (
        "core_fit",
        "Lead AI Engineer at Razorpay with 9 adv retrieval skills (IR, pgvector, LTR, Elasticsearch); "
        "exact stack and domain match at an Indian fintech product company.",
    ),
    "CAND_0077337": (
        "core_fit",
        "Staff MLE at Paytm with 8 adv retrieval skills including Qdrant, BM25, and Semantic Search; "
        "strong growth trajectory at India's largest fintech.",
    ),
    "CAND_0018499": (
        "core_fit",
        "Senior MLE at Zomato with 7 adv retrieval skills (Weaviate, Pinecone, LTR, Milvus); "
        "15-day notice period makes them the fastest-available strong candidate.",
    ),
    "CAND_0071974": (
        "core_fit",
        "Senior AI Engineer at Netflix with 9 adv retrieval skills; deepest retrieval specialisation "
        "in the pool but behavioral signals are slightly lower — still a top-tier hire.",
    ),
    "CAND_0044855": (
        "core_fit",
        "Senior Data Scientist at Flipkart with 7 adv retrieval skills including LTR and OpenSearch; "
        "'Data Scientist' title understates retrieval depth — descriptions reveal IR-first work.",
    ),
    "CAND_0075574": (
        "core_fit",
        "MLE at Haptik (conversational AI) with 7 adv retrieval skills; domain is directly adjacent "
        "to HR-tech search, and Haptik's production retrieval demands are identical to Redrob's.",
    ),
    "CAND_0076163": (
        "core_fit",
        "NLP Engineer at Ola with 6 adv retrieval skills; strong semantic search and embedding "
        "background at a high-scale Indian product company.",
    ),
    "CAND_0062247": (
        "stretch",
        "AI Engineer at Google with 6 adv retrieval skills; high technical ceiling but mega-corp "
        "background may mean slower execution pace than a startup hiring cycle demands.",
    ),
    "CAND_0079387": (
        "stretch",
        "AI Engineer at Microsoft with 5 adv retrieval skills; solid skills but fewer specialised "
        "retrieval tools than others at this rank — one tier short of core stack coverage.",
    ),
    "CAND_0099806": (
        "wildcard",
        "AI Engineer at Mad Street Den with 8 adv retrieval skills at only 4.6 years YOE; "
        "exceptional retrieval depth for the experience level — a fast-ramp hire with upside.",
    ),
}


def get_portfolio_label(candidate_id: str) -> tuple[str, str]:
    """Return (label, justification) for a candidate. Defaults to 'core_fit'."""
    return PORTFOLIO_LABELS.get(candidate_id, ("core_fit", "Strong retrieval + domain fit."))


# ---------------------------------------------------------------------------
# Step 23 + submission save
# ---------------------------------------------------------------------------

def save_submission(
    final_df: pd.DataFrame,
    cand_lookup: dict[str, dict],
    out_path: Path,
    top_n: int = 100,
) -> None:
    """
    Write the submission CSV. Validates against the spec rules before saving.
    Columns: candidate_id, rank, score, reasoning
    Scores: normalised to [0, 1], non-increasing by rank.
    """
    OUTPUTS_DIR.mkdir(exist_ok=True)

    score_col = "combined_score" if "combined_score" in final_df.columns else "score"
    rank_col  = "final_rank"     if "final_rank"     in final_df.columns else "rank"

    top100 = final_df.head(top_n).copy().reset_index(drop=True)

    # Normalise score to [0, 1] — validator requires non-increasing, no range constraint
    s_max = top100[score_col].max()
    s_min = top100[score_col].min()
    if s_max > s_min:
        top100["norm_score"] = (top100[score_col] - s_min) / (s_max - s_min)
    else:
        top100["norm_score"] = 1.0

    # Re-scale to [0.10, 0.99] matching sample_submission spacing
    top100["norm_score"] = 0.10 + top100["norm_score"] * 0.89
    # Ensure strict non-increasing (break any ties with tiny epsilon)
    for i in range(1, len(top100)):
        if top100.loc[i, "norm_score"] >= top100.loc[i-1, "norm_score"]:
            top100.loc[i, "norm_score"] = top100.loc[i-1, "norm_score"] - 1e-6

    rows = []
    for rank_i, (_, row) in enumerate(top100.iterrows(), start=1):
        cid = row["candidate_id"]
        raw = cand_lookup.get(cid)
        reasoning = build_reasoning(row, raw)
        rows.append({
            "candidate_id": cid,
            "rank": rank_i,
            "score": round(float(row["norm_score"]), 6),
            "reasoning": reasoning,
        })

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["candidate_id", "rank", "score", "reasoning"])
        writer.writeheader()
        writer.writerows(rows)

    print(f"Saved {len(rows)} rows → {out_path}")

    # Quick sanity check against official validator
    _validate(out_path)


def _validate(path: Path) -> None:
    """Run the official validate_submission.py logic inline."""
    import re as _re

    CANDIDATE_ID_PATTERN = _re.compile(r"^CAND_[0-9]{7}$")
    errors = []

    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        if header != ["candidate_id", "rank", "score", "reasoning"]:
            errors.append(f"Bad header: {header}")
        rows = [r for r in reader if any(c.strip() for c in r)]

    if len(rows) != 100:
        errors.append(f"Expected 100 data rows, got {len(rows)}")

    by_rank = []
    for r in rows:
        if len(r) != 4:
            errors.append(f"Row has {len(r)} columns: {r[:2]}")
            continue
        cid, rank_s, score_s, _ = r
        if not CANDIDATE_ID_PATTERN.match(cid.strip()):
            errors.append(f"Bad candidate_id: {cid!r}")
        by_rank.append((int(rank_s), float(score_s)))

    by_rank.sort()
    for i in range(len(by_rank) - 1):
        if by_rank[i][1] < by_rank[i+1][1]:
            errors.append(f"Scores not non-increasing at ranks {by_rank[i][0]}/{by_rank[i+1][0]}")

    if errors:
        print(f"⚠  Validation issues ({len(errors)}):")
        for e in errors:
            print(f"   {e}")
    else:
        print("✓  Submission passes official validator checks.")


# ---------------------------------------------------------------------------
# Top-level orchestrator
# ---------------------------------------------------------------------------

def run_pipeline(
    top_n_rerank: int = 50,
    top_n_submit: int = 100,
    use_rerank: bool = True,
    use_pairwise: bool = False,
    out_path: Optional[Path] = None,
    verbose: bool = True,
) -> pd.DataFrame:
    """
    Full pipeline. Returns the final ranked DataFrame.
    Saves submission CSV to out_path (default: outputs/ranked_candidates.csv).
    """
    from dotenv import load_dotenv
    load_dotenv()

    api_key = os.getenv("OPENAI_API_KEY", "")
    has_key = bool(api_key) and not api_key.startswith("your_")

    if out_path is None:
        out_path = OUTPUTS_DIR / "ranked_candidates.csv"

    # 1. JD
    jd = get_parsed_jd(use_llm=has_key)

    # 2. Candidates
    candidates = load_candidates()
    cand_lookup = {c["candidate_id"]: c for c in candidates}

    # 3. Hard filter
    survivors = hard_filter(candidates)

    # 4. Embeddings (offline: load from cache)
    emb_cache, jd_emb = load_precomputed_embeddings()
    if verbose:
        cached = len(emb_cache)
        covered = sum(1 for c in survivors if c["candidate_id"] in emb_cache)
        print(f"Embeddings: {cached} in cache, {covered}/{len(survivors)} survivors covered")
        if jd_emb:
            print(f"JD embedding: dim={len(jd_emb)}")
        else:
            print("JD embedding: not cached — using semantic_score=50 placeholder")

    # 5. Score all
    ranked_df = score_all(survivors, jd, jd_emb=jd_emb, emb_cache=emb_cache if emb_cache else None)

    # 6. Rerank (if API key available and enabled)
    final_df = ranked_df  # default: hybrid score only
    if use_rerank and has_key:
        final_df = rerank(survivors, ranked_df, jd, top_n=top_n_rerank)
    elif use_rerank and not has_key:
        print("Rerank skipped (no API key). Using hybrid score only.")

    # 7. Optional pairwise tiebreakers
    if use_pairwise and has_key:
        from src.reranker import pairwise_tiebreak
        final_df = pairwise_tiebreak(final_df, survivors, jd, top_k=10, verbose=verbose)

    # 8. Save submission
    save_submission(final_df, cand_lookup, out_path, top_n=top_n_submit)

    return final_df
