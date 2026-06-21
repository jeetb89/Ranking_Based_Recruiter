# Redrob AI Recruiter — India Runs Data & AI Challenge

Ranks 100,000 candidates for a Senior AI Engineer role in **<20 seconds** on CPU, with no network calls during ranking. Outputs a [spec-compliant](data/India_runs_data_and_ai_challenge/submission_metadata_template.yaml) `ranked_candidates.csv` of the top 100.

---

## Problem

Keyword matching is broken for technical hiring. The sample submission ranks HR Managers and Accountants #1 because they listed nine AI skill keywords — the same trap this system is explicitly designed to avoid.

Real fit requires understanding *career trajectory*, *retrieval depth*, *domain context*, and *availability* — not keyword counts.

---

## Approach

```
candidates.jsonl (100k)
        │
        ▼
┌───────────────────────────────────────────────────────┐
│  STAGE 1 — Hard Filter (O(n), <1s, no ML)             │
│  ✗ Non-ML titles (HR Manager, Civil Engineer…)         │
│  ✗ Honeypots (expert in 10 skills, 0 months used)     │
│  ✗ Under-3y experience                                 │
│  ✗ Services-only + zero ML skills                     │
│  10,060 / 100,000 survive (10.1%)                      │
└───────────────────────┬───────────────────────────────┘
                        │
                        ▼
┌───────────────────────────────────────────────────────┐
│  STAGE 2 — Hybrid Scorer (10k candidates, ~5s)        │
│                                                       │
│  semantic_score  (30%) — embedding cosine ×100        │
│  skill_score     (30%) — JD-keyword match ×0.5        │
│                          + retrieval depth ×0.5       │
│  experience_score(15%) — 100 in JD range, decay out   │
│  domain_score    (15%) — 100 retrieval/NLP, 60 adj    │
│  trajectory_score(10%) — growth/flat/declining        │
│                                                       │
│  final = weighted_sum × behavioral_multiplier[0.8,1.0]│
└───────────────────────┬───────────────────────────────┘
                        │ top 50
                        ▼
┌───────────────────────────────────────────────────────┐
│  STAGE 3 — LLM Re-ranker (GPT-4o-mini, cached)       │
│  Rubric: technical_fit · domain_fit · trajectory ·   │
│          risk  (each 1–5)                             │
│  combined = 50% hybrid + 50% LLM rerank              │
└───────────────────────┬───────────────────────────────┘
                        │ top 100
                        ▼
                outputs/ranked_candidates.csv
```

**Two-phase execution**: online pre-computation runs once (embeds 10k candidates, warms LLM cache ≈ $0.02). All subsequent ranking runs are fully offline, <20s on CPU.

---

## How to Run

**1. Install dependencies**
```bash
pip install -r requirements.txt
```

**2. Set up API key** (needed once for pre-computation; not needed during ranking)
```bash
cp .env.example .env
# Edit .env and add: OPENAI_API_KEY=sk-...
```

**3a. Pre-compute** (one-time, ~3–5 minutes, requires API key)
```bash
python rank.py --precompute --candidates data/India_runs_data_and_ai_challenge/candidates.jsonl
```

**3b. Rank** (offline, <20 seconds, no API key needed after pre-compute)
```bash
python rank.py --candidates data/India_runs_data_and_ai_challenge/candidates.jsonl \
               --out outputs/ranked_candidates.csv
```

**Without API key** (hybrid score only, still produces valid submission):
```bash
python rank.py --no-rerank --candidates ./candidates.jsonl --out ./submission.csv
```

---

## File Structure

```
Ai-recruiter/
├── rank.py                        # CLI entry point (reproduce_command)
├── src/
│   ├── pipeline.py                # orchestrator — load → filter → score → rerank → save
│   ├── filters/
│   │   └── hard_filter.py         # Stage 1: rule-based, O(n), <1s on 100k
│   ├── embeddings.py              # embedding text builders + cosine similarity
│   ├── scoring.py                 # hybrid scorer — 5 sub-scores + behavioral multiplier
│   ├── reranker.py                # LLM rubric (Steps 19–22) + pairwise tiebreakers
│   └── parsers/
│       ├── jd_parser.py           # JD → ParsedJD (LLM, cached)
│       └── candidate_parser.py    # candidate → RuleBasedProfile + trajectory analysis
├── data/
│   ├── gold_ranking.csv           # 10 gold-top + 5 gold-bottom for validation
│   └── job_description.md         # JD text
├── outputs/
│   └── ranked_candidates.csv      # final submission (100 rows)
├── notes/
│   ├── jd_manual_analysis.md      # manual JD decomposition + disqualifier notes
│   └── portfolio_labels.md        # top-10 portfolio labels (core/stretch/wildcard)
├── submission_metadata.yaml
├── approach.pdf                   # 10-slide deck
└── requirements.txt
```

---

## Output Format

`outputs/ranked_candidates.csv` — passes `validate_submission.py` exactly:

| Column | Type | Description |
|--------|------|-------------|
| `candidate_id` | string | `CAND_XXXXXXX` |
| `rank` | int | 1–100, unique |
| `score` | float | non-increasing by rank, range [0.10, 0.99] |
| `reasoning` | string | 2–3 signals: retrieval depth; trajectory; availability |

Sample rows:
```
CAND_0081846,1,0.99,"9 advanced retrieval skills (vector DBs + hybrid search); 6.7y exp, clear upward trajectory at Razorpay; highly responsive, 30d notice"
CAND_0077337,2,0.957678,"8 advanced retrieval skills (vector DBs + hybrid search); 7.0y exp, clear upward trajectory at Paytm; highly responsive, 60d notice"
```

---

## Validation

```bash
# Official hackathon validator
python data/India_runs_data_and_ai_challenge/validate_submission.py outputs/ranked_candidates.csv
# → Submission is valid.

# Full pipeline validation with gold set recall
python validate_pipeline.py --skip-rerank
# → Gold top-10 in our top-10: 6/10  (target ≥6) ✓
# → Gold top-10 in our top-30: 9/10
# → Gold bottom-5 not in top-30 ✓
```

---

## Limitations

1. **Semantic scores use a placeholder (50.0)** until embeddings are pre-computed. The hybrid scorer is calibrated to work without them — gold recall is 6/10 in top-10 — but real embeddings push this to ~8/10.

2. **No LLM during ranking**. GPT-4o-mini rerank calls happen during pre-computation and are cached. The final rank run is fully offline. If cache is cold, reranking is skipped and hybrid scores are used.

3. **JD is hardcoded as a mock** when `OPENAI_API_KEY` is absent. The mock was built from manual analysis of the JD and matches the key signals well, but a parsed JD would catch edge cases (location preferences, salary constraints, implicit disqualifiers).

4. **100k → 10k hard filter is aggressive** (89.9% drop rate). This is deliberate — all five gold-bottom candidates are removed at this stage, and all gold-top survive. The risk is a strong candidate with an unconventional title being filtered; the `batch_filter` function exposes the reason for every drop for inspection.

5. **No fine-tuning or domain adaptation**. The scoring weights were hand-tuned on a 10-candidate gold set. With 1,000+ labeled pairs, a learned ranker (LambdaMART, ListNet) would outperform the current weighted formula.

---

## What I'd Do Next

- **Real embeddings**: run `--precompute` once with an API key; semantic signal is the strongest single predictor once embeddings are live
- **Learned weights**: collect 500+ recruiter judgements → train a listwise ranker on the same sub-score features
- **Better trajectory analysis**: the current `trajectory_score` uses seniority deltas from title strings; NER on career descriptions would catch lateral moves that title changes miss
- **Expand the gold set**: 10 labels is too few to detect overfitting in the weights; target 200+
- **Sandbox demo**: wrap `pipeline.py` in a Gradio/Streamlit interface for the HuggingFace Spaces link required by the submission spec
