"""
LLM Re-ranker — Steps 19-22.

Architecture:
  Step 19: For each top-N candidate, call GPT-4o-mini with a structured rubric prompt.
           Returns technical_fit, domain_fit, trajectory, risk (each 1-5) + reasoning.
  Step 20: Combine hybrid_score (0-100) + rerank_score (4-20 → 0-100) at 50/50.
  Step 21: Compare gold set recall before/after rerank; surface LLM reasoning for misranks.
  Step 22: Pairwise tiebreakers on adjacent top-10 pairs. Bubble-sort until stable.

All LLM calls go through llm.py which caches by SHA-256(prompt) — re-runs are free.
"""

from __future__ import annotations

import json
import re
import time
from typing import Optional

import pandas as pd

from src.utils.llm import call_llm_json

# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------

_JD_TEMPLATE = """\
Role: Senior AI Engineer at Redrob AI (HR-tech product company).

MISSION: Build the retrieval/ranking/matching engine that powers talent search.

MUST-HAVE technical skills:
  Vector databases: Pinecone, Qdrant, FAISS, OpenSearch, Weaviate
  Retrieval: dense retrieval, hybrid search (BM25 + vectors), reranking, semantic search
  Eval: NDCG, MRR, MAP — experience optimising for these metrics
  Python (production-grade, not notebook prototypes)

NICE-TO-HAVE: LangChain/LlamaIndex, ColBERT, SPLADE, query expansion, fine-tuning

EXPERIENCE: 5-9 years total; must include production embedding retrieval systems

DISQUALIFIERS:
  - Pure IT services background (TCS/Infosys/Wipro/Accenture/Cognizant) with no product stint
  - Management track (engineering manager, director) — IC role only
  - Pure academia with no shipped product
  - LangChain wrapper experience only; no pre-LLM IR background
  - Adjacent but unrelated: CV-only, speech-only, pure DevOps
"""


def _format_jd(jd) -> str:
    """Use the structured template if jd is a ParsedJD/mock; fall back to template."""
    # Check if jd has the right attributes (duck-typing)
    if hasattr(jd, "must_have_skills"):
        must = ", ".join(getattr(jd, "must_have_skills", [])[:12])
        nice = ", ".join(getattr(jd, "nice_to_have_skills", [])[:8])
        domains = ", ".join(getattr(jd, "core_domains", []))
        exp = f"{getattr(jd, 'min_years', 5)}-{getattr(jd, 'max_years', 9)} years"
        return (
            f"Role: Senior AI Engineer. Domain: {domains}. Experience: {exp}.\n"
            f"Must-have: {must}.\n"
            f"Nice-to-have: {nice}."
        )
    return _JD_TEMPLATE


def _format_candidate(raw: dict) -> str:
    """
    Build a concise, human-readable candidate summary for the LLM prompt.
    Keeps token cost low while surfacing all signals the rubric needs.
    """
    p = raw["profile"]
    ch = raw.get("career_history", [])
    skills = raw.get("skills", [])
    rs = raw.get("redrob_signals", {})

    adv_skills = [s["name"] for s in skills if s["proficiency"] in ("advanced", "expert")][:10]
    int_skills = [s["name"] for s in skills
                  if s["proficiency"] == "intermediate" and s["name"] not in adv_skills][:6]

    sorted_ch = sorted(ch, key=lambda r: r.get("start_date", ""), reverse=True)
    career_lines = []
    for role in sorted_ch[:4]:
        dur = role.get("duration_months", 0)
        desc = role.get("description", "").strip()[:300]
        career_lines.append(
            f"  {role['title']} @ {role['company']} ({role.get('industry','?')}) "
            f"— {dur}mo\n  {desc}"
        )

    notice = rs.get("notice_period_days", "?")
    open_w  = "yes" if rs.get("open_to_work_flag") else "no"
    github  = rs.get("github_activity_score", 0)

    lines = [
        f"Name/ID: {raw['candidate_id']}",
        f"Current: {p['current_title']} @ {p['current_company']} | YOE: {p['years_of_experience']}y",
        f"Country: {p.get('country','?')} | Notice: {notice}d | Open to work: {open_w} | GitHub: {github}/100",
        f"Summary: {p.get('summary','')[:250]}",
        "",
        "Career history (most recent first):",
        *career_lines,
        "",
        f"Advanced/Expert skills: {', '.join(adv_skills) or 'none listed'}",
        f"Intermediate skills: {', '.join(int_skills) or 'none listed'}",
    ]
    return "\n".join(lines)


_RUBRIC_PROMPT = """\
You are a senior technical recruiter evaluating a candidate for an AI engineering role.
Be precise and critical — the top 100 will be submitted from 100,000 candidates.

=== JOB REQUIREMENTS ===
{jd_text}

=== CANDIDATE ===
{candidate_text}

=== SCORING RUBRIC ===
Score each dimension 1–5. Be strict.

technical_fit (1-5):
  5 = Has used the exact stack (vector DBs + retrieval eval + dense/hybrid search) in production
  4 = Has most of the stack in production; one or two gaps
  3 = Adjacent stack (general ML/NLP) but no clear retrieval/search work
  2 = Some ML work but no retrieval signal; mostly framework usage
  1 = No evidence of relevant technical skills

domain_fit (1-5):
  5 = Core work is retrieval/ranking/recommendation/search — same domain as the role
  4 = Strong NLP with some retrieval exposure
  3 = General ML/data science; retrieval is peripheral
  2 = Adjacent AI (CV, speech, analytics) with no retrieval
  1 = Not AI/ML; or pure IT services with no product work

trajectory (1-5):
  5 = Clear growth in seniority + deepening specialisation in retrieval/AI
  4 = Steady progression, consistent AI focus
  3 = Stable but flat; no clear growth signal
  2 = Lateral moves, domain drift, or gap > 6 months
  1 = Management shift away from IC, services-only, or declining trajectory

risk (1-5):
  5 = No concerns — product company, strong signals, low notice, engaged
  4 = Minor concern (e.g. slightly long notice, one services stint in past)
  3 = Moderate concern (e.g. recent management role, services-heavy, inactive)
  2 = Significant concern (e.g. pure services, LangChain-only, no prod deployment)
  1 = Major red flag (disqualifier company, no relevant skills, honeypot signals)

Return ONLY valid JSON (no markdown, no extra text):
{{"technical_fit": <int 1-5>, "domain_fit": <int 1-5>, "trajectory": <int 1-5>, "risk": <int 1-5>, "reasoning": "<2-3 sentences explaining the scores>"}}
"""

_PAIRWISE_PROMPT = """\
You are a senior technical recruiter. Two candidates are both strong finalists for a Senior AI Engineer role (retrieval/ranking/search systems).

=== JOB ===
{jd_text}

=== CANDIDATE A (currently ranked #{rank_a}) ===
{cand_a_text}

=== CANDIDATE B (currently ranked #{rank_b}) ===
{cand_b_text}

Which candidate is a better fit for this specific role?
Answer with exactly one letter (A or B) followed by a single sentence explaining why.
Focus on retrieval/search relevance, production experience, and growth trajectory.

Example: "A — deeper production retrieval stack with FAISS and dense search at scale."
"""


# ---------------------------------------------------------------------------
# Step 19 — LLM rubric scoring
# ---------------------------------------------------------------------------

def rerank_candidate(raw: dict, jd, verbose: bool = False) -> dict:
    """
    Call LLM rubric for one candidate. Returns the raw JSON response dict
    with an added 'rerank_score' (sum of 4 dimensions, 4-20).
    Cached via llm.py hash — re-runs are free.
    """
    jd_text = _format_jd(jd)
    cand_text = _format_candidate(raw)
    prompt = _RUBRIC_PROMPT.format(jd_text=jd_text, candidate_text=cand_text)

    try:
        result = call_llm_json(prompt, model="gpt-4o-mini", temperature=0)
    except Exception as e:
        if verbose:
            print(f"  LLM error for {raw['candidate_id']}: {e}")
        return {
            "technical_fit": 3, "domain_fit": 3,
            "trajectory": 3, "risk": 3,
            "reasoning": f"LLM call failed: {e}",
            "rerank_score": 12,
        }

    # Clamp values to valid range
    for key in ("technical_fit", "domain_fit", "trajectory", "risk"):
        result[key] = max(1, min(5, int(result.get(key, 3))))

    result["rerank_score"] = (
        result["technical_fit"] + result["domain_fit"]
        + result["trajectory"] + result["risk"]
    )
    return result


def rerank_top_n(
    candidates: list[dict],
    ranked_df: pd.DataFrame,
    jd,
    n: int = 50,
    verbose: bool = True,
    delay_s: float = 0.05,
) -> pd.DataFrame:
    """
    Step 19: Score the top-N candidates from ranked_df using the LLM rubric.
    Returns a DataFrame with rubric scores merged in, sorted by rerank_score desc.

    candidates: full list of raw dicts (needed to build prompts)
    ranked_df:  DataFrame from rank_all(), sorted by hybrid score
    n:          how many to rerank
    delay_s:    politeness delay between API calls (llm.py caches, so 0 on re-runs)
    """
    top_n_df = ranked_df.head(n).copy()
    cand_lookup = {c["candidate_id"]: c for c in candidates}

    if verbose:
        print(f"Reranking top {n} candidates via GPT-4o-mini rubric...")

    rows = []
    for i, row in top_n_df.iterrows():
        cid = row["candidate_id"]
        raw = cand_lookup.get(cid)
        if raw is None:
            continue

        result = rerank_candidate(raw, jd, verbose=verbose)
        rows.append({
            "candidate_id": cid,
            "technical_fit": result["technical_fit"],
            "domain_fit_llm": result["domain_fit"],
            "trajectory_llm": result["trajectory"],
            "risk": result["risk"],
            "rerank_score": result["rerank_score"],
            "reasoning": result.get("reasoning", ""),
        })

        if verbose and (len(rows) % 10 == 0):
            print(f"  {len(rows)}/{n} done")

        if delay_s > 0:
            time.sleep(delay_s)

    rerank_df = pd.DataFrame(rows)
    return top_n_df.merge(rerank_df, on="candidate_id", how="left")


# ---------------------------------------------------------------------------
# Step 20 — Combine hybrid + rerank scores
# ---------------------------------------------------------------------------

def _normalize_rerank(rerank_score: float) -> float:
    """Map rerank_score [4, 20] → [0, 100]."""
    return (rerank_score - 4) / 16 * 100


def combine_scores(merged_df: pd.DataFrame, hybrid_col: str = "score") -> pd.DataFrame:
    """
    Step 20: new_final = 0.5 × normalized_hybrid + 0.5 × normalized_rerank.
    Returns merged_df with 'combined_score' added, sorted by combined_score desc.
    """
    df = merged_df.copy()

    # Hybrid score is already 0-100 from scoring.py — use directly, no min-max rescaling.
    # Min-max over a small cohort (top-50) would stretch a 3-point real gap to 0-100,
    # giving LLM scores artificial dominance over meaningful hybrid differences.
    norm_hybrid = df[hybrid_col].clip(0, 100)

    norm_rerank = df["rerank_score"].apply(_normalize_rerank)

    df["norm_hybrid"]  = norm_hybrid.round(1)
    df["norm_rerank"]  = norm_rerank.round(1)
    df["combined_score"] = (0.5 * norm_hybrid + 0.5 * norm_rerank).round(2)

    df = df.sort_values("combined_score", ascending=False).reset_index(drop=True)
    df["final_rank"] = df.index + 1
    return df


# ---------------------------------------------------------------------------
# Step 21 — Gold set comparison
# ---------------------------------------------------------------------------

def compare_with_gold(
    before_df: pd.DataFrame,
    after_df: pd.DataFrame,
    gold_top_ids: set[str],
    gold_bottom_ids: set[str],
) -> None:
    """
    Step 21: Print recall comparison before/after rerank.
    Surfaces LLM reasoning for gold candidates ranked lower than expected.
    """
    def recall_at(df: pd.DataFrame, gold_ids: set, k: int, rank_col: str = "rank") -> int:
        top_k = set(df[df[rank_col] <= k]["candidate_id"])
        return len(gold_ids & top_k)

    print("=" * 70)
    print("STEP 21 — GOLD SET COMPARISON: BEFORE vs. AFTER RERANK")
    print("=" * 70)

    for k in (10, 20, 30):
        b = recall_at(before_df, gold_top_ids, k)
        a = recall_at(after_df,  gold_top_ids, k, rank_col="final_rank")
        arrow = "↑" if a > b else ("↓" if a < b else "→")
        print(f"  Gold top-10 in top-{k:2d}:  {b}/10 → {a}/10  {arrow}")

    print()

    # Show gold candidates and their new positions + reasoning
    gold_in_after = after_df[after_df["candidate_id"].isin(gold_top_ids)][
        ["final_rank", "candidate_id", "title", "company",
         "combined_score", "norm_hybrid", "norm_rerank",
         "technical_fit", "domain_fit_llm", "trajectory_llm", "risk",
         "reasoning"]
    ].sort_values("final_rank")

    print("Gold TOP-10 in final ranking:")
    for _, row in gold_in_after.iterrows():
        print(
            f"  #{int(row['final_rank']):3d}  {row['candidate_id']}  "
            f"{row['title'][:30]:<30} @ {row['company']:<14} "
            f"combined={row['combined_score']:.1f}  "
            f"(hybrid={row['norm_hybrid']:.0f}, rerank={row['norm_rerank']:.0f})  "
            f"TF={row['technical_fit']} DF={row['domain_fit_llm']} "
            f"TR={row['trajectory_llm']} R={row['risk']}"
        )
        print(f"       {row['reasoning'][:120]}")

    # Detect regressions
    missed = after_df[
        after_df["candidate_id"].isin(gold_top_ids) & (after_df["final_rank"] > 30)
    ]
    if len(missed):
        print(f"\n⚠  {len(missed)} gold-top candidate(s) ranked outside top-30 after rerank:")
        for _, row in missed.iterrows():
            print(f"  #{int(row['final_rank'])} {row['candidate_id']} — {row['reasoning'][:100]}")
        print("\n  → Check if rubric anchors are miscalibrated (see notes/rubric_calibration.md)")

    # Bottom-5 check
    bottom_in_top30 = after_df[
        after_df["candidate_id"].isin(gold_bottom_ids) & (after_df["final_rank"] <= 30)
    ]
    if len(bottom_in_top30):
        print(f"\n⚠  Gold bottom-5 in top-30 after rerank:")
        print(bottom_in_top30[["final_rank", "candidate_id", "title", "reasoning"]].to_string(index=False))
    else:
        print("\nGold bottom-5 not in top-30 ✓")


# ---------------------------------------------------------------------------
# Step 22 — Pairwise tiebreakers for top-10
# ---------------------------------------------------------------------------

def _pairwise_compare(raw_a: dict, raw_b: dict, rank_a: int, rank_b: int, jd) -> str:
    """
    Ask the LLM: A or B? Returns 'A' or 'B'.
    Cached by llm.py — same pair+jd is free on re-run.
    """
    jd_text = _format_jd(jd)
    prompt = _PAIRWISE_PROMPT.format(
        jd_text=jd_text,
        rank_a=rank_a,
        cand_a_text=_format_candidate(raw_a),
        rank_b=rank_b,
        cand_b_text=_format_candidate(raw_b),
    )
    try:
        from src.utils.llm import call_llm
        resp = call_llm(prompt, model="gpt-4o-mini", temperature=0).strip()
        # Extract first letter
        m = re.match(r"^([AB])", resp.upper())
        winner = m.group(1) if m else "A"
        return winner, resp[:120]
    except Exception as e:
        return "A", f"error: {e}"


def pairwise_tiebreak(
    final_df: pd.DataFrame,
    candidates: list[dict],
    jd,
    top_k: int = 10,
    max_rounds: int = 3,
    verbose: bool = True,
) -> pd.DataFrame:
    """
    Step 22: Bubble-sort the top-K by pairwise LLM comparisons on adjacent pairs.
    Runs until no swaps occur or max_rounds is reached.

    Returns the reordered DataFrame with 'pairwise_rank' column.
    """
    cand_lookup = {c["candidate_id"]: c for c in candidates}
    top_rows = final_df.head(top_k).copy().reset_index(drop=True)

    if verbose:
        print(f"\nStep 22 — Pairwise tiebreakers for top {top_k}...")

    for round_n in range(1, max_rounds + 1):
        swaps = 0
        for i in range(len(top_rows) - 1):
            cid_a = top_rows.loc[i,   "candidate_id"]
            cid_b = top_rows.loc[i+1, "candidate_id"]
            raw_a = cand_lookup.get(cid_a)
            raw_b = cand_lookup.get(cid_b)
            if raw_a is None or raw_b is None:
                continue

            winner, explanation = _pairwise_compare(raw_a, raw_b, i+1, i+2, jd)

            if winner == "B":
                # Swap rows
                top_rows.loc[i],   top_rows.loc[i+1] = (
                    top_rows.loc[i+1].copy(), top_rows.loc[i].copy()
                )
                swaps += 1
                if verbose:
                    print(f"  Round {round_n} pair {i+1}v{i+2}: B wins → {cid_b} moves up")
                    print(f"    {explanation}")

        if verbose:
            print(f"  Round {round_n}: {swaps} swaps")
        if swaps == 0:
            break

    top_rows = top_rows.reset_index(drop=True)
    top_rows["pairwise_rank"] = top_rows.index + 1

    rest = final_df.iloc[top_k:].copy()
    rest["pairwise_rank"] = range(top_k + 1, len(final_df) + 1)

    return pd.concat([top_rows, rest], ignore_index=True)
