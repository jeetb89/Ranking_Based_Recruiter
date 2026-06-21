"""
Full pipeline validation: Steps 18-22.
  Step 18: Hard filter → hybrid score → top-30 inspection
  Step 19: LLM rubric rerank of top 50
  Step 20: Combine hybrid + rerank (50/50)
  Step 21: Gold set comparison before/after
  Step 22: Pairwise tiebreakers on top 10

Run from project root: python validate_pipeline.py [--skip-rerank] [--skip-pairwise]
API key required for Steps 19-22. Without it, script stops after Step 18.
"""

import argparse
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))

parser = argparse.ArgumentParser()
parser.add_argument("--skip-rerank",   action="store_true", help="Stop after Step 18")
parser.add_argument("--skip-pairwise", action="store_true", help="Skip Step 22")
parser.add_argument("--top-n", type=int, default=50, help="How many candidates to rerank (default 50)")
args = parser.parse_args()

# ---------------------------------------------------------------------------
# Mock ParsedJD — from notes/jd_manual_analysis.md (no API key needed)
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
# Step 11/15: Hard filter
# ---------------------------------------------------------------------------

from src.filters.hard_filter import batch_filter

t0 = time.time()
survivors, stats = batch_filter(all_candidates)
print(stats)
print(f"Filter ran in {time.time()-t0:.2f}s\n")

# ---------------------------------------------------------------------------
# Step 18: Score all survivors
# ---------------------------------------------------------------------------

from src.scoring import rank_all, WEIGHTS

print(f"Active weights: {WEIGHTS}")
print(f"Scoring {len(survivors):,} candidates (semantic_score=50 placeholder)...")
t0 = time.time()
ranked_df = rank_all(survivors, MOCK_JD, jd_embedding=None, verbose=False)
print(f"Scored in {time.time()-t0:.1f}s\n")

# Gold set
gold_df = pd.read_csv("data/gold_ranking.csv")
gold_top_ids    = set(gold_df[gold_df["tier"] == "top"]["candidate_id"])
gold_bottom_ids = set(gold_df[gold_df["tier"] == "bottom"]["candidate_id"])

# ── Top-30 display ──────────────────────────────────────────────────────────
display_cols = [
    "rank", "candidate_id", "title", "company", "yoe", "score",
    "semantic_score", "skill_score", "experience_score", "domain_score",
    "trajectory_score", "behavioral_score", "behavioral_mult",
    "retrieval_score", "n_retrieval_adv", "trajectory_pattern",
]
pd.set_option("display.max_colwidth", 30)
pd.set_option("display.width", 220)
print("=" * 120)
print("STEP 18 — TOP 30 (hybrid scorer, no LLM rerank yet)")
print("=" * 120)
print(ranked_df.head(30)[display_cols].to_string(index=False))

# ── Recall ──────────────────────────────────────────────────────────────────
print("\n" + "=" * 60)
print("STEP 18 RECALL")
print("=" * 60)
for k in (10, 20, 30):
    ids_k = set(ranked_df.head(k)["candidate_id"])
    print(f"  Gold top-10 in our top-{k:2d}: {len(gold_top_ids & ids_k)}/10"
          + ("  (target ≥6)" if k == 10 else ("  (target ≥8)" if k == 20 else "")))

print("\nGold TOP-10 positions:")
gold_pos = ranked_df[ranked_df["candidate_id"].isin(gold_top_ids)][
    ["rank", "candidate_id", "title", "company", "yoe", "score",
     "skill_score", "domain_score", "retrieval_score", "n_retrieval_adv"]
].sort_values("rank")
print(gold_pos.to_string(index=False))

bottom_in30 = ranked_df[ranked_df["candidate_id"].isin(gold_bottom_ids) & ranked_df["rank"].le(30)]
if len(bottom_in30):
    print(f"\n⚠  Gold bottom-5 in top-30: {len(bottom_in30)} (BAD)")
else:
    print("\nGold bottom-5 not in top-30 ✓")

# Debug: any gold-top outside top-30
missed = ranked_df[ranked_df["candidate_id"].isin(gold_top_ids) & ranked_df["rank"].gt(30)]
if len(missed):
    print(f"\nDEBUG — {len(missed)} gold-top candidate(s) outside top-30:")
    print(missed[display_cols].to_string(index=False))

if args.skip_rerank:
    print("\n[--skip-rerank] Stopping after Step 18.")
    sys.exit(0)

# ---------------------------------------------------------------------------
# Check API key before LLM calls
# ---------------------------------------------------------------------------

import os
from dotenv import load_dotenv
load_dotenv()

api_key = os.getenv("OPENAI_API_KEY", "")
if not api_key or api_key.startswith("your_"):
    print("\n⚠  OPENAI_API_KEY not set in .env — skipping Steps 19-22.")
    print("   Set the key and re-run to enable LLM reranking.")
    sys.exit(0)

# ---------------------------------------------------------------------------
# Step 19: LLM rubric rerank of top-N
# ---------------------------------------------------------------------------

from src.reranker import rerank_top_n, combine_scores, compare_with_gold, pairwise_tiebreak

print(f"\n{'='*60}")
print(f"STEP 19 — LLM RUBRIC RERANK (top {args.top_n})")
print("=" * 60)
t0 = time.time()
merged_df = rerank_top_n(survivors, ranked_df, MOCK_JD, n=args.top_n, verbose=True)
print(f"Rerank done in {time.time()-t0:.1f}s\n")

# Show rerank scores for top-30
rerank_cols = [
    "candidate_id", "title", "company", "score",
    "technical_fit", "domain_fit_llm", "trajectory_llm", "risk", "rerank_score",
    "reasoning",
]
pd.set_option("display.max_colwidth", 60)
print("Top 30 — LLM rubric scores:")
print(merged_df.head(30)[rerank_cols].to_string(index=False))

# ---------------------------------------------------------------------------
# Step 20: Combine scores
# ---------------------------------------------------------------------------

print(f"\n{'='*60}")
print("STEP 20 — COMBINED SCORE (50% hybrid + 50% rerank)")
print("=" * 60)
final_df = combine_scores(merged_df, hybrid_col="score")

combined_display = [
    "final_rank", "candidate_id", "title", "company", "yoe",
    "combined_score", "norm_hybrid", "norm_rerank",
    "technical_fit", "domain_fit_llm", "trajectory_llm", "risk",
]
print(final_df.head(30)[combined_display].to_string(index=False))

# ---------------------------------------------------------------------------
# Step 21: Compare gold set
# ---------------------------------------------------------------------------

compare_with_gold(ranked_df, final_df, gold_top_ids, gold_bottom_ids)

# ---------------------------------------------------------------------------
# Step 22: Pairwise tiebreakers (optional)
# ---------------------------------------------------------------------------

if not args.skip_pairwise:
    final_df = pairwise_tiebreak(
        final_df, survivors, MOCK_JD, top_k=10, max_rounds=3, verbose=True
    )
    print("\nFinal top-10 after pairwise tiebreakers:")
    print(final_df.head(10)[
        ["pairwise_rank", "candidate_id", "title", "company", "combined_score"]
    ].to_string(index=False))

# ---------------------------------------------------------------------------
# Sub-score distribution (top-50)
# ---------------------------------------------------------------------------

print("\nSub-score stats — top-50 (hybrid scorer):")
score_cols = ["skill_score", "domain_score", "experience_score",
              "trajectory_score", "behavioral_score", "semantic_score"]
print(ranked_df.head(50)[score_cols].describe().round(1).to_string())
