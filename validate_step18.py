"""
Step 18 — Validate top-30 without API key.
Uses a mock ParsedJD from manual JD analysis + semantic_score=50 placeholder.
Run from the project root: python validate_step18.py
"""

import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))

# ---------------------------------------------------------------------------
# Mock ParsedJD — built from notes/jd_manual_analysis.md (no API key needed)
# ---------------------------------------------------------------------------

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

# ---------------------------------------------------------------------------
# Load data
# ---------------------------------------------------------------------------

HACKATHON_PATHS = [
    Path("data/[PUB] India_runs_data_and_ai_challenge/India_runs_data_and_ai_challenge/candidates.jsonl"),
    Path("data/India_runs_data_and_ai_challenge/candidates.jsonl"),
]

print("Loading candidates...")
t0 = time.time()
candidates_path = None
for p in HACKATHON_PATHS:
    if p.exists():
        candidates_path = p
        break

if candidates_path is None:
    print("ERROR: Cannot find candidates.jsonl. Tried:")
    for p in HACKATHON_PATHS:
        print(f"  {p}")
    sys.exit(1)

with open(candidates_path) as f:
    all_candidates = [json.loads(l) for l in f]
print(f"Loaded {len(all_candidates):,} candidates in {time.time()-t0:.1f}s")

# ---------------------------------------------------------------------------
# Hard filter (batch_filter — no JD dependency, faster)
# ---------------------------------------------------------------------------

from src.filters.hard_filter import batch_filter

t0 = time.time()
survivors, stats = batch_filter(all_candidates)
print(stats)
print(f"Filter ran in {time.time()-t0:.2f}s\n")

# ---------------------------------------------------------------------------
# Score all survivors (semantic=50 placeholder)
# ---------------------------------------------------------------------------

from src.scoring import rank_all, WEIGHTS

print(f"Active weights: {WEIGHTS}\n")
print(f"Scoring {len(survivors):,} candidates (semantic_score=50 placeholder)...")
t0 = time.time()
ranked_df = rank_all(survivors, MOCK_JD, jd_embedding=None, verbose=False)
print(f"Scored in {time.time()-t0:.1f}s\n")

# ---------------------------------------------------------------------------
# Top-30 display
# ---------------------------------------------------------------------------

display_cols = [
    "rank", "candidate_id", "title", "company", "yoe", "score",
    "semantic_score", "skill_score", "experience_score", "domain_score",
    "trajectory_score", "behavioral_score", "behavioral_mult",
    "retrieval_score", "n_retrieval_adv", "trajectory_pattern", "red_flags",
]

print("=" * 120)
print("TOP 30 CANDIDATES")
print("=" * 120)
pd.set_option("display.max_colwidth", 30)
pd.set_option("display.width", 200)
print(ranked_df.head(30)[display_cols].to_string(index=False))

# ---------------------------------------------------------------------------
# Gold set comparison
# ---------------------------------------------------------------------------

gold_df = pd.read_csv("data/gold_ranking.csv")
gold_top_ids   = set(gold_df[gold_df["tier"] == "top"]["candidate_id"])
gold_bottom_ids = set(gold_df[gold_df["tier"] == "bottom"]["candidate_id"])

top10_ids = set(ranked_df.head(10)["candidate_id"])
top20_ids = set(ranked_df.head(20)["candidate_id"])
top30_ids = set(ranked_df.head(30)["candidate_id"])

recall10 = len(gold_top_ids & top10_ids)
recall20 = len(gold_top_ids & top20_ids)
recall30 = len(gold_top_ids & top30_ids)

print("\n" + "=" * 60)
print("GOLD SET RECALL")
print("=" * 60)
print(f"  Gold top-10 in our top-10 : {recall10}/10  (target: ≥6)")
print(f"  Gold top-10 in our top-20 : {recall20}/10  (target: ≥8)")
print(f"  Gold top-10 in our top-30 : {recall30}/10")

print("\nGold TOP-10 positions in our ranking:")
gold_rows = ranked_df[ranked_df["candidate_id"].isin(gold_top_ids)][
    ["rank", "candidate_id", "title", "company", "yoe", "score",
     "skill_score", "domain_score", "trajectory_score", "retrieval_score", "n_retrieval_adv"]
]
print(gold_rows.sort_values("rank").to_string(index=False))

# ---------------------------------------------------------------------------
# Bottom-5 check (bad sign if in top-30)
# ---------------------------------------------------------------------------

bottom_in_top30 = ranked_df[ranked_df["candidate_id"].isin(gold_bottom_ids) & ranked_df["rank"].le(30)]
if len(bottom_in_top30):
    print("\n⚠  GOLD BOTTOM-5 IN TOP-30 (bad sign):")
    print(bottom_in_top30[["rank", "candidate_id", "title", "company", "score"]].to_string(index=False))
else:
    print("\nGold bottom-5 NOT in top-30 ✓")

# Check if bottom were filtered
bottom_filtered = gold_bottom_ids - set(ranked_df["candidate_id"])
if bottom_filtered:
    print(f"Gold bottom candidates removed by hard filter: {bottom_filtered} ✓")

# ---------------------------------------------------------------------------
# Debug: for any gold-top ranked outside top-30, print all sub-scores
# ---------------------------------------------------------------------------

missed = ranked_df[ranked_df["candidate_id"].isin(gold_top_ids) & ranked_df["rank"].gt(30)]
if len(missed):
    print(f"\n{'='*60}")
    print(f"DEBUG: {len(missed)} gold-top candidate(s) ranked OUTSIDE top-30")
    print("=" * 60)
    debug_cols = [
        "rank", "candidate_id", "title", "company", "yoe", "score",
        "semantic_score", "skill_score", "experience_score", "domain_score",
        "trajectory_score", "behavioral_score", "behavioral_mult",
        "retrieval_score", "n_retrieval_adv", "trajectory_pattern", "red_flags",
    ]
    print(missed[debug_cols].to_string(index=False))
else:
    print("\nAll gold-top candidates in top-30 ✓")

# ---------------------------------------------------------------------------
# Sub-score distribution for top-50
# ---------------------------------------------------------------------------

print("\nSub-score stats (top-50):")
score_cols = ["skill_score", "domain_score", "experience_score",
              "trajectory_score", "behavioral_score", "semantic_score"]
print(ranked_df.head(50)[score_cols].describe().round(1).to_string())
