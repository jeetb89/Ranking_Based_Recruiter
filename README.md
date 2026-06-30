# AI Based Recruiter

A full-stack AI recruiting tool that ranks candidates against a job description using a multi-signal scoring pipeline. Includes a React web UI, a FastAPI backend, and a CockroachDB store.

---

## What It Does

**Problem**: Keyword matching promotes candidates who listed many AI buzzwords — HR Managers and Accountants can outrank real engineers if they copied the right terms. Counting keywords doesn't measure fit.

**Solution**: A three-stage pipeline that evaluates *retrieval depth*, *career trajectory*, *domain alignment*, and *hireability signals* — not keyword frequency.

---

## Architecture

```
Job Description (form / file / paste)
        │
        ▼
┌────────────────────────────────────────────────────┐
│  STAGE 1 — Hard Filter  (SQL + Python, <1s)        │
│  • SQL pre-filter: yoe, non-ML title exclusion,    │
│    skill keyword presence                           │
│  • Python: honeypot detection (10 "expert" skills, │
│    0 months used), services-only check             │
│  ~10% of candidates survive                        │
└────────────────────────┬───────────────────────────┘
                         │
                         ▼
┌────────────────────────────────────────────────────┐
│  STAGE 2 — Hybrid Scorer  (8 sub-scores, 0–100)   │
│                                                    │
│  skill_match    30%  must-have keyword coverage    │
│  skill_depth    20%  duration × proficiency ×      │
│                      endorsements for IR skills    │
│  experience     15%  years vs JD range (decay)     │
│  trajectory     10%  seniority growth, tenure      │
│  semantic       10%  embedding cosine similarity   │
│  domain          5%  retrieval/NLP alignment       │
│  quality         5%  completeness + verifications  │
│  demand          5%  profile views / recruiter     │
│                      saves / search appearances    │
│                                                    │
│  final = weighted_sum × hireability_mult [0.8–1.0] │
└────────────────────────┬───────────────────────────┘
                         │ top 100
                         ▼
┌────────────────────────────────────────────────────┐
│  STAGE 3 — LLM Reasoning  (on-demand, per click)  │
│  GPT-4o-mini produces a recruiter briefing per     │
│  candidate using full profile + JD context         │
└────────────────────────────────────────────────────┘
```

---

## Stack

| Layer | Technology |
|---|---|
| Frontend | React 18, Vite, MUI v9, Redux Toolkit |
| Backend | FastAPI, Python 3.11, Uvicorn |
| Database | CockroachDB (PostgreSQL-compatible) |
| LLM | OpenAI GPT-4o-mini (candidate reasoning) |
| Scoring | Pure Python — pandas, numpy, no ML inference at rank-time |

---

## Running Locally

**Prerequisites**: Python 3.11+, Node 20+, a CockroachDB instance (or local `candidates.jsonl`).

### 1. Backend

```bash
# Create and activate venv
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env:
#   DATABASE_URL=postgresql://...   (CockroachDB connection string)
#   OPENAI_API_KEY=sk-...           (for LLM candidate reasoning)

# Start API server
uvicorn api:app --reload --port 8000
```

The API starts at `http://localhost:8000`. On startup it connects to CockroachDB and reports how many candidates are loaded. Falls back to a local `candidates.jsonl` if `DATABASE_URL` is not set.

### 2. Frontend

```bash
cd react-frontend
nvm use 20          # Node 20 required
npm install
npm run dev         # dev server at http://localhost:5173
```

Vite proxies `/api/*` to `localhost:8000` — no CORS config needed.

### 3. Ingest candidates (first time)

```bash
# Load candidates.jsonl into CockroachDB
python db/ingest.py data/India_runs_data_and_ai_challenge/candidates.jsonl
```

---

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Backend status + candidate count |
| `POST` | `/api/rank` | Rank candidates against a JD payload |
| `POST` | `/api/parse-jd` | Extract structured JD fields from text or `.docx` file |
| `POST` | `/api/explain` | GPT-4o-mini reasoning for a specific ranked candidate |
| `POST` | `/api/candidates` | Submit a new candidate profile via the resume form |
| `GET` | `/api/runs` | Recent ranking run history |

### `POST /api/rank` payload

```json
{
  "title": "Senior AI Engineer",
  "must_have_skills": ["embeddings", "retrieval", "semantic search"],
  "nice_to_have_skills": ["langchain", "colbert"],
  "core_domains": ["retrieval", "nlp"],
  "min_years": 5,
  "max_years": 9,
  "dealbreaker_company_types": ["services"],
  "max_notice_days": 90,
  "top_n": 100
}
```

---

## Web UI

**Rank Candidates tab**

- Build a JD via form (skills, years, domains, notice period) or paste / upload a `.docx`
- Click **Rank** to score all candidates — results appear ranked with sub-score breakdowns
- Click any candidate card to open the detail view: 8 score bars with weights, algorithmic reasoning, and a GPT-4o-mini recruiter briefing

**Submit Resume tab**

- 6-step wizard: Profile → Skills → Career → Education → Preferences → Review
- Submitted profiles are inserted into CockroachDB with a generated `CAND_XXXXXXXX` ID
- Returns a profile completeness score (0–100) broken down by section

---

## Scoring Details

### Hard Filter (Stage 1)

Removes candidates before scoring to keep ranking fast:

- **Non-ML titles**: HR Manager, Accountant, Civil Engineer, Frontend Engineer, etc.
- **Honeypots**: Profiles claiming expert-level in 10+ skills but 0 months of use
- **Under-experience**: Below `min_years - 2` years
- **Services-only with no ML skills**: TCS/Infosys/Wipro profiles with no retrieval or NLP keywords

### Sub-score Breakdown

| Score | Weight | What it measures |
|---|---|---|
| `skill_match` | 30% | Fraction of must-have skills present, validated against assessment scores |
| `skill_depth` | 20% | For retrieval/IR skills: duration × proficiency tier × endorsements |
| `experience` | 15% | Linear score in `[min, max]` range, decay outside |
| `trajectory` | 10% | Seniority growth across roles, tenure stability, product vs services weight |
| `semantic` | 10% | Cosine similarity of candidate embedding to JD embedding (50-point neutral when not pre-computed) |
| `domain` | 5% | Retrieval/NLP domain = 100, adjacent = 60, unrelated = 20 |
| `quality` | 5% | Profile completeness + verified email/phone + assessed skills coverage |
| `demand` | 5% | Platform signals: profile views, saves, search appearances in last 30 days |

**Hireability multiplier** `[0.8–1.0]`: applied on top of the weighted sum. Factors in open-to-work flag, notice period, response rate, and interview completion rate. Capped at 20% downside so strong technical candidates aren't buried by engagement noise.

---

## File Structure

```
Ai-recruiter/
├── api.py                         # FastAPI app — all HTTP endpoints
├── rank.py                        # CLI entry point for offline ranking
├── src/
│   ├── pipeline.py                # Orchestrator: filter → score → rerank → save
│   ├── scoring.py                 # 8 sub-scores + hireability multiplier
│   ├── filters/
│   │   └── hard_filter.py         # Stage 1 rule-based filter (O(n), <1s)
│   ├── embeddings.py              # Embedding text builders + cosine similarity
│   ├── reranker.py                # LLM rubric-based reranker (cached)
│   └── parsers/
│       ├── jd_parser.py           # JD text → ParsedJD struct (LLM-assisted)
│       └── candidate_parser.py    # Candidate → RuleBasedProfile + trajectory
├── db/
│   ├── db.py                      # CockroachDB connection + query helpers
│   ├── ingest.py                  # Bulk-load candidates.jsonl → DB
│   └── schema.sql                 # Table definitions
├── react-frontend/
│   ├── src/
│   │   ├── App.jsx                # Layout + Redux dispatch wiring
│   │   ├── store/                 # Redux Toolkit slices (health, rank, ui)
│   │   ├── theme.js               # MUI dark theme (amber primary)
│   │   └── components/
│   │       ├── Header.jsx         # Nav + health status dot
│   │       ├── Sidebar.jsx        # JD form (build / upload / paste tabs)
│   │       ├── ResultsPanel.jsx   # Ranked candidate list
│   │       ├── CandidateCard.jsx  # Compact candidate row
│   │       ├── CandidateDetail.jsx # Full detail + LLM reasoning
│   │       ├── SubmitResume.jsx   # 6-step resume submission wizard
│   │       └── TagInput.jsx       # MUI Autocomplete tag input
├── notebooks/                     # EDA and pipeline exploration
├── sandbox/                       # Streamlit demo (HuggingFace Spaces)
├── outputs/
│   └── ranked_candidates.csv      # Submission output (top 100)
├── submission_metadata.yaml
├── requirements.txt
└── .env.example
```

---

## CLI (Offline Ranking)

```bash
# Rank without the web UI — produces outputs/ranked_candidates.csv
python rank.py --candidates data/India_runs_data_and_ai_challenge/candidates.jsonl \
               --out outputs/ranked_candidates.csv

# Skip LLM reranker (hybrid scores only)
python rank.py --no-rerank --candidates ./candidates.jsonl --out ./submission.csv

# Validate output format
python data/India_runs_data_and_ai_challenge/validate_submission.py outputs/ranked_candidates.csv

# Run pipeline validation against gold set
python validate_pipeline.py --skip-rerank
```

---

## Known Limitations

- **Semantic scores default to 50** until embeddings are pre-computed via `python rank.py --precompute`. The hybrid scorer is calibrated to work without them, but real embeddings improve recall.
- **LLM reasoning requires `OPENAI_API_KEY`**. The `/api/explain` endpoint returns `503` if the key is absent or placeholder.
- **Hard filter is aggressive** (~89% drop rate on 100k candidates). Deliberate — all gold-bottom candidates are removed here. Risk: unconventional titles for strong candidates may be filtered; every drop includes a reason string for inspection.
- **Scoring weights are hand-tuned** on a small gold set. A learned ranker (LambdaMART, ListNet) trained on 500+ recruiter judgements would outperform the current weighted formula.
