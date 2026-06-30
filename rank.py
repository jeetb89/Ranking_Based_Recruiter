#!/usr/bin/env python3
"""
rank.py — submission entry point for the Redrob AI Recruiter pipeline.

Usage (as required by submission_metadata.yaml):
  python rank.py --candidates ./candidates.jsonl --out ./submission.csv

Extended usage:
  python rank.py                         # uses default paths
  python rank.py --precompute            # run online steps (embeddings + rerank cache warmup)
  python rank.py --no-rerank             # hybrid score only (no LLM, fast)
  python rank.py --top-n 100            # rerank pool size (default 50)
  python rank.py --pairwise             # enable Step-22 pairwise tiebreakers

Online vs offline:
  First run  → python rank.py --precompute   (needs OPENAI_API_KEY, ~2-3 min)
  Final run  → python rank.py                (100% offline, <5 min on CPU)
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))


def main():
    parser = argparse.ArgumentParser(description="Redrob AI Recruiter — rank candidates")
    parser.add_argument("--candidates", type=Path, default=None,
                        help="Path to candidates.jsonl (auto-detected if not given)")
    parser.add_argument("--jd", type=Path, default=None,
                        help="Path to job_description.docx or .md (auto-detected if not given)")
    parser.add_argument("--out", type=Path, default=Path("outputs/ranked_candidates.csv"),
                        help="Output CSV path (default: outputs/ranked_candidates.csv)")
    parser.add_argument("--precompute", action="store_true",
                        help="Run online pre-computation: embed candidates + warm LLM rerank cache")
    parser.add_argument("--no-rerank", dest="rerank", action="store_false", default=True,
                        help="Skip LLM rerank; use hybrid score only")
    parser.add_argument("--pairwise", action="store_true",
                        help="Enable pairwise LLM tiebreakers on top-10 (Step 22)")
    parser.add_argument("--top-n", type=int, default=50,
                        help="Number of candidates to pass through LLM reranker (default 50)")
    args = parser.parse_args()

    from dotenv import load_dotenv
    load_dotenv()

    t_start = time.time()

    # ── Precompute mode ─────────────────────────────────────────────────────
    if args.precompute:
        import os
        api_key = os.getenv("OPENAI_API_KEY", "")
        if not api_key or api_key.startswith("your_"):
            print("ERROR: --precompute requires OPENAI_API_KEY in .env")
            sys.exit(1)
        _run_precompute(args)
        print(f"\nPre-computation done in {time.time()-t_start:.0f}s. "
              "Now run: python rank.py --out ./submission.csv")
        return

    # ── Ranking mode (offline) ───────────────────────────────────────────────
    from src.pipeline import run_pipeline

    # Override candidate path if provided
    if args.candidates:
        _patch_candidate_path(args.candidates)

    final_df = run_pipeline(
        top_n_rerank=args.top_n,
        use_rerank=args.rerank,
        use_pairwise=args.pairwise,
        out_path=args.out,
        verbose=True,
    )

    elapsed = time.time() - t_start
    print(f"\nTotal time: {elapsed:.1f}s")
    if elapsed > 300:
        print("⚠  Warning: runtime exceeded 5-minute target")

    print(f"\nTop 5 by final score:")
    rank_col = "final_rank" if "final_rank" in final_df.columns else "rank"
    score_col = "combined_score" if "combined_score" in final_df.columns else "score"
    cols = ["candidate_id", "title", "company", "yoe", score_col]
    print(final_df.head(5)[cols].to_string(index=False))


def _patch_candidate_path(path: Path):
    """Override the auto-detected candidate path in pipeline.py."""
    import src.pipeline as pip
    pip.HACKATHON_PATHS.insert(0, path)


def _run_precompute(args):
    """Online pre-computation: embeddings + LLM rerank cache warmup."""
    import json, time
    from src.pipeline import (
        load_jd, get_parsed_jd, HACKATHON_PATHS, CACHE_DIR,
        hard_filter, precompute_embeddings, MOCK_JD,
    )
    from src.embeddings import compute_candidate_embeddings, get_jd_embedding

    print("=" * 60)
    print("PRE-COMPUTATION MODE")
    print("=" * 60)

    # JD
    jd = get_parsed_jd(use_llm=True)

    # Candidates
    t0 = time.time()
    candidates_path = None
    if args.candidates:
        candidates_path = args.candidates
    else:
        for p in HACKATHON_PATHS:
            if p.exists():
                candidates_path = p
                break
    if candidates_path is None:
        print("ERROR: candidates.jsonl not found"); return

    print(f"Loading candidates from {candidates_path}...")
    with open(candidates_path) as f:
        all_candidates = [json.loads(l) for l in f]
    print(f"  {len(all_candidates):,} candidates loaded in {time.time()-t0:.1f}s")

    # Hard filter
    survivors = hard_filter(all_candidates)

    # Two-pass embedding strategy:
    #   Pass 1 — score all survivors with semantic=50 placeholder (fast, no API)
    #   Pass 2 — embed only top-500 by hybrid score (5 batch calls vs. 101)
    print(f"\nPass 1: scoring all {len(survivors):,} survivors with placeholder semantic...")
    from src.scoring import rank_all as _rank_all
    pre_df = _rank_all(survivors, jd, jd_embedding=None, emb_cache=None, verbose=False)
    top500_ids = set(pre_df.head(500)["candidate_id"].tolist())
    top500 = [c for c in survivors if c["candidate_id"] in top500_ids]
    print(f"Pass 2: batch-embedding top {len(top500)} candidates...")
    emb_cache = compute_candidate_embeddings(top500, verbose=True)

    # Embed JD
    print("Embedding JD...")
    try:
        jd_text = load_jd()
    except FileNotFoundError:
        from src.embeddings import build_jd_text_from_parsed
        jd_text = build_jd_text_from_parsed(jd)
    jd_emb = get_jd_embedding(jd_text)
    print(f"  JD embedding dim={len(jd_emb)}")

    # Warm LLM rerank cache — score all survivors, then rerank top-50
    from src.scoring import rank_all
    from src.reranker import rerank_top_n, combine_scores

    print("\nScoring to get top candidates for rerank cache warmup...")
    ranked_df = rank_all(survivors, jd, jd_embedding=jd_emb, emb_cache=emb_cache)

    print(f"Warming LLM rerank cache for top {args.top_n}...")
    rerank_top_n(all_candidates, ranked_df, jd, n=args.top_n, verbose=True)

    print("\nAll caches warmed. Subsequent runs are fully offline.")


if __name__ == "__main__":
    main()
