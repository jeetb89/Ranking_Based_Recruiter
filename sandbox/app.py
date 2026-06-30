"""
Redrob AI Recruiter — Sandbox Demo
HuggingFace Spaces / Streamlit Cloud entry point.

Accepts a small candidates.jsonl upload (≤100 candidates), runs the full
pipeline in no-rerank mode (no API key required), and returns a ranked CSV.
"""

import io
import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

# Make src/ importable when running from sandbox/
sys.path.insert(0, str(Path(__file__).parent.parent))

st.set_page_config(
    page_title="Redrob AI Recruiter — Demo",
    page_icon="🎯",
    layout="wide",
)

st.title("🎯 Redrob AI Recruiter — Candidate Ranking Demo")
st.caption(
    "India Runs Data & AI Challenge · Ranks candidates for a Senior AI Engineer role · "
    "No API key required · CPU-only · <30s on 100 candidates"
)

# ---------------------------------------------------------------------------
# Sidebar — info
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("How it works")
    st.markdown("""
**Stage 1 — Hard Filter**
Removes honeypots, non-ML titles, under-3y candidates, services-only with no ML skills.

**Stage 2 — Hybrid Scorer (8 signals)**
- `skill_match` (30%) — JD keyword + assessment validation
- `skill_depth` (20%) — duration × proficiency × endorsements
- `experience` (15%) — years vs JD range
- `trajectory` (10%) — seniority growth, job-hopping penalty
- `semantic` (10%) — embedding similarity
- `domain`, `quality`, `demand` (5% each)

**Stage 3 — LLM Re-rank** *(skipped in demo — no API key)*
GPT-4o-mini rubric on top-50; combined 50%/50% with hybrid score.

**Output**: top-100 ranked CSV, spec-compliant.
""")
    st.divider()
    st.markdown("**Compute budget**: ≤5 min · ≤16 GB · CPU only · no network during ranking")

# ---------------------------------------------------------------------------
# File upload
# ---------------------------------------------------------------------------
st.subheader("Upload candidates")
st.info(
    "Upload a `candidates.jsonl` file (one JSON object per line). "
    "For the demo, ≤100 candidates recommended. The full 100k file works but takes longer."
)

uploaded = st.file_uploader(
    "candidates.jsonl",
    type=["jsonl", "json"],
    help="Each line must be a JSON object with the Redrob candidate schema.",
)

top_n = st.slider("Return top N candidates", min_value=10, max_value=100, value=100, step=10)

run = st.button("▶ Rank candidates", type="primary", disabled=uploaded is None)

# ---------------------------------------------------------------------------
# Run pipeline
# ---------------------------------------------------------------------------
if run and uploaded is not None:
    with st.spinner("Loading candidates…"):
        raw_bytes = uploaded.read().decode("utf-8")
        candidates = []
        errors = []
        for i, line in enumerate(raw_bytes.splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            try:
                candidates.append(json.loads(line))
            except json.JSONDecodeError as e:
                errors.append(f"Line {i}: {e}")

        if errors:
            st.warning(f"Skipped {len(errors)} malformed lines: {errors[:3]}")

        if not candidates:
            st.error("No valid candidates found in the file.")
            st.stop()

    st.success(f"Loaded **{len(candidates):,}** candidates.")

    with st.spinner("Running pipeline (hard filter → hybrid score)…"):
        import time
        t0 = time.time()

        from src.filters.hard_filter import batch_filter
        from src.pipeline import MOCK_JD, save_submission
        from src.scoring import rank_all

        survivors, stats = batch_filter(candidates)
        df = rank_all(survivors, MOCK_JD, jd_embedding=None, emb_cache=None, verbose=False)

        elapsed = time.time() - t0

    st.success(
        f"Done in **{elapsed:.1f}s** — "
        f"{len(survivors):,}/{len(candidates):,} passed filter, "
        f"returning top {min(top_n, len(df))}."
    )

    # Filter stats
    with st.expander("Filter breakdown"):
        st.text(str(stats))

    # Top results table
    top_df = df.head(top_n).copy().reset_index(drop=True)
    top_df["rank"] = top_df.index + 1

    display_cols = [
        "rank", "candidate_id", "title", "company", "yoe",
        "skill_score", "skill_depth_score", "experience_score",
        "trajectory_score", "domain_score", "behavioral_score", "score",
    ]
    display_cols = [c for c in display_cols if c in top_df.columns]

    st.subheader(f"Top {min(top_n, len(top_df))} candidates")
    st.dataframe(
        top_df[display_cols].style.background_gradient(subset=["score"], cmap="Greens"),
        use_container_width=True,
        hide_index=True,
    )

    # Build submission CSV in memory
    cand_lookup = {c["candidate_id"]: c for c in candidates}
    out_buf = io.StringIO()

    import csv
    from src.pipeline import build_reasoning

    s_max, s_min = top_df["score"].max(), top_df["score"].min()
    if s_max > s_min:
        top_df["norm_score"] = 0.10 + (top_df["score"] - s_min) / (s_max - s_min) * 0.89
    else:
        top_df["norm_score"] = 0.99

    rows = []
    for rank_i, (_, row) in enumerate(top_df.iterrows(), start=1):
        cid = row["candidate_id"]
        reasoning = build_reasoning(row, cand_lookup.get(cid))
        rows.append({
            "candidate_id": cid,
            "rank": rank_i,
            "score": round(float(row["norm_score"]), 6),
            "reasoning": reasoning,
        })

    writer = csv.DictWriter(out_buf, fieldnames=["candidate_id", "rank", "score", "reasoning"])
    writer.writeheader()
    writer.writerows(rows)

    st.download_button(
        label="⬇ Download ranked_candidates.csv",
        data=out_buf.getvalue().encode("utf-8"),
        file_name="ranked_candidates.csv",
        mime="text/csv",
    )

    # Score distribution
    st.subheader("Score distribution")
    st.bar_chart(top_df.set_index("rank")["score"])
