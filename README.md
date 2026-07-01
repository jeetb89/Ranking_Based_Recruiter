# AI Based Recruiter

A full-stack AI recruiting tool that ranks candidates against a job description using a multi-signal scoring pipeline. Includes a React web UI, a FastAPI backend, and a CockroachDB store.

---

## What It Does

**Problem**: Keyword matching promotes candidates who listed many AI buzzwords — HR Managers and Accountants can outrank real engineers if they copied the right terms. Counting keywords doesn't measure fit.

**Solution**: A three-stage pipeline that evaluates *retrieval depth*, *career trajectory*, *domain alignment*, and *hireability signals* — not keyword frequency. The scoring is fully JD-aware: switching from a Search Engineering JD to a Computer Vision JD produces a different ranking from the same candidate pool.

---

## Architecture

```
Job Description (form / upload / paste)
        │
        ▼  LLM-parsed if file/text submitted
┌────────────────────────────────────────────────────┐
│  STAGE 1 — Hard Filter  (JD-aware + profile rules) │
│                                                    │
│  Pass 1 (JD-aware, fast):                          │
│  • Drop if YOE < min_years − 2                     │
│  • Drop if no must-have skill appears in text       │
│  • Drop if dealbreaker_company_types matched        │
│  • Drop if dealbreaker_backgrounds matched          │
│                                                    │
│  Pass 2 (profile quality):                         │
│  • Honeypot detection (expert claims + 0 months)   │
│  • Non-ML title exclusion                          │
│  • Services-only with no ML signal                 │
│                                                    │
│  ~10% of candidates survive                        │
└────────────────────────┬───────────────────────────┘
                         │
                         ▼
┌────────────────────────────────────────────────────┐
│  STAGE 2 — Hybrid Scorer  (7 sub-scores, 0–100)   │
│                                                    │
│  skill_match    33%  must-have keyword coverage +  │
│                      JD domain density             │
│  skill_depth    22%  duration × proficiency ×      │
│                      endorsements for JD skills    │
│  experience     17%  years vs JD range (decay)     │
│  trajectory     12%  seniority growth, tenure,     │
│                      production deployment signal  │
│  domain          6%  JD domain alignment           │
│  quality         5%  completeness + verifications  │
│  demand          5%  profile views + recruiter     │
│                      saves + GitHub activity score │
│                                                    │
│  final = weighted_sum × hireability_mult [0.8–1.0] │
│        × trap_penalty (0.2 if honeypot flags ≥ 2)  │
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
| Backend | FastAPI, Python 3.11+, Uvicorn |
| Database | CockroachDB (PostgreSQL-compatible) |
| LLM | OpenAI GPT-4o-mini (JD parsing + candidate reasoning) |
| Scoring | Pure Python — pandas, no ML inference at rank-time |

---

## Running Locally

**Prerequisites**: Python 3.11+, Node 20+, a CockroachDB instance (or local `candidates.jsonl`).

### 1. Backend

```bash
python3 -m venv venv
source venv/bin/activate

pip install -r requirements.txt

cp .env.example .env
# Edit .env:
#   DATABASE_URL=postgresql://...   (CockroachDB connection string)
#   OPENAI_API_KEY=sk-...           (for JD parsing + LLM reasoning)
#   API_KEY=...                     (shared secret, required by all /api/* routes)

uvicorn api:app --reload --port 8000
```

The API starts at `http://localhost:8000`. On startup it connects to CockroachDB and prints the candidate count. Falls back to a local `candidates.jsonl` file if `DATABASE_URL` is not set.

### 2. Frontend

```bash
cd react-frontend
npm install
npm run dev         # dev server at http://localhost:5173
```

For production build (served by FastAPI at `/`):

```bash
npm run build       # requires Node 20+
```

### 3. Ingest candidates (first time)

```bash
python db/ingest.py data/India_runs_data_and_ai_challenge/candidates.jsonl
```

---

## API Endpoints

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/api/health` | — | Backend status |
| `POST` | `/api/rank` | Bearer | Rank candidates against a JD; SSE stream |
| `POST` | `/api/parse-jd` | Bearer | LLM-extract structured fields from JD text or file |
| `POST` | `/api/explain` | Bearer | GPT-4o-mini recruiter briefing for a ranked candidate |
| `POST` | `/api/candidates` | Bearer | Submit a new candidate profile |
| `GET` | `/api/runs` | Bearer | Recent ranking run history |

All protected routes require `Authorization: Bearer <API_KEY>`.

### `POST /api/rank` payload

```json
{
  "title": "Senior NLP Engineer",
  "must_have_skills": ["python", "pytorch", "huggingface", "rag pipelines"],
  "nice_to_have_skills": ["langchain", "pinecone", "mlflow"],
  "core_domains": ["nlp"],
  "min_years": 4,
  "max_years": 8,
  "dealbreaker_company_types": ["services"],
  "dealbreaker_backgrounds": ["management"],
  "preferred_locations": ["Bangalore"],
  "max_notice_days": 60,
  "top_n": 100
}
```

The response is a **Server-Sent Events** stream with events:

| `type` | Payload | When |
|---|---|---|
| `stage` | `{step, label, total}` | At each pipeline stage |
| `filtered` | `{passed, dropped}` | After hard filter |
| `done` | Full results payload | Ranking complete |
| `error` | `{detail}` | On exception |

### `POST /api/parse-jd`

Accepts either a file upload (`multipart/form-data`, field `file`, supports `.txt`/`.md`/`.docx`) or pasted text (`field text`). Uses GPT-4o-mini to extract all structured JD fields. Falls back to regex heuristics if OpenAI is unavailable.

Returns the same shape as the `POST /api/rank` payload (minus `top_n`).

---

## Web UI

### Rank Candidates tab

**Build Form** — fill in job title, must-have skills, nice-to-have skills, experience range, domains, notice period, preferred locations, and dealbreakers. Six preset JD templates (Search/Retrieval, NLP/LLM, Computer Vision, Data Engineering, MLOps, Speech) auto-fill the entire form for common roles.

**Upload File** / **Paste Text** — drop a `.docx`, `.txt`, or `.md` JD file, or paste raw text. The backend sends it to GPT-4o-mini which extracts and fills all form fields automatically, including skills the fixed keyword pool would miss.

Clicking **Rank Candidates** streams live progress (fetch → filter → score) and renders the top-N results sorted by final score.

Each candidate card shows: rank, score, title, company, YOE, top skills, and key signals (open to work, notice days, GitHub score). Clicking a card opens the detail view with:

- 7 score bars with percentage weights
- Algorithmic reasoning sentence per sub-score
- GPT-4o-mini recruiter briefing (fetched on open)

### Submit Application tab

Six-step wizard with per-step validation (required fields enforced before advancing):

1. **Profile** — title, years of experience, country (all required)
2. **Skills** — name, proficiency, duration, endorsements (at least one required)
3. **Career** — roles with company, title, industry, dates, description (at least one required)
4. **Education** — institution, degree, field, grade
5. **Preferences** — notice period, salary, work mode, GitHub score, open-to-work
6. **Review** — summary before submit

Submitted profiles are stored in CockroachDB with a generated `CAND_XXXXXXXX` ID and a computed completeness score (0–100) broken down by section.

---

## Scoring Details

### Sub-score weights

| Score | Weight | What it measures |
|---|---|---|
| `skill_match` | 33% | Must-have coverage + JD domain keyword density. Both halves are JD-aware — switching domains changes what keywords score. Assessment scores from the platform adjust ±15 pts. |
| `skill_depth` | 22% | For JD-relevant skills only: `duration × proficiency × endorsements`. Self-reported durations are capped at total career length to prevent inflation. |
| `experience` | 17% | Linear 100 within `[min_years, max_years]`, −18/yr below min, −10/yr above max (floor 10). |
| `trajectory` | 12% | Seniority growth across roles, tenure stability (job-hopping penalty), product vs services history, and a production deployment signal scanned from career descriptions. |
| `domain` | 6% | JD primary domain keyword hits: 4+ hits → 100, 2–3 → 85, 1 → 70. Penalises heavy signal in domains the JD didn't ask for. |
| `quality` | 5% | Verified email/phone/LinkedIn (30 pts), profile completeness score (30 pts), skill assessment coverage and average (40 pts). Missing completeness defaults to 0, not 50. |
| `demand` | 5% | Profile views (25%), recruiter saves (25%), search appearances (15%), connection count (10%), GitHub activity score (25%). GitHub score is 0–100 from the platform; −1 (no account) counts as 0. |

**Hireability multiplier** `[0.8–1.0]`: applied on top of the weighted sum. Uses open-to-work flag, notice period vs JD max, recruiter response rate, interview completion rate, offer acceptance rate, and location match against JD's `preferred_locations`. Capped at 20% downside so strong technical candidates aren't buried by engagement noise.

**Trap penalty** `0.2×`: applied when ≥ 2 data integrity flags fire (expert + 0 duration, career starting before graduation, all-perfect engagement rates, etc.).

### Hard Filter

JD-aware pass runs first (fast O(n), no parsing):
- YOE more than 2 years below `min_years` → drop
- No must-have skill appears anywhere in skills or career text → drop
- `dealbreaker_company_types = ["services"]` + career is services-only → drop
- `dealbreaker_backgrounds = ["management"]` + current title is managerial → drop
- `dealbreaker_backgrounds = ["academia"]` + all career is academic → drop

Profile quality pass runs on the smaller JD-filtered pool:
- Non-ML title (HR Manager, Civil Engineer, Frontend Engineer, etc.) → drop
- Honeypot: 4+ expert skills with 0 duration → drop
- Services-only with no ML signal → drop

### JD-aware Scoring

All sub-scores adapt to the JD's `core_domains`. A Computer Vision JD scores candidates on CV-specific depth terms (PyTorch, OpenCV, YOLO, object detection, etc.); a Speech JD scores on Whisper, Kaldi, ASR, TTS keywords. Domain keyword saturation threshold scales with the keyword pool size (15% of pool = full score, minimum 8 hits) to prevent premature saturation.

---

## File Structure

```
Ai-recruiter/
├── api.py                          # FastAPI app — all HTTP endpoints + LLM JD parser
├── rank.py                         # CLI entry point for offline ranking
├── src/
│   ├── pipeline.py                 # Orchestrator: filter → score → rerank
│   ├── scoring.py                  # 7 sub-scores + hireability multiplier + trap flags
│   ├── reranker.py                 # LLM rubric reranker (GPT-4o-mini, cached)
│   ├── embeddings.py               # Cosine similarity helpers
│   ├── filters/
│   │   └── hard_filter.py          # Stage 1 filter — JD-aware pass + profile quality pass
│   └── parsers/
│       ├── jd_parser.py            # ParsedJD dataclass
│       └── candidate_parser.py     # RuleBasedProfile + LLMEnrichedProfile + trajectory
├── db/
│   ├── db.py                       # CockroachDB helpers (pre-filter query, retry logic)
│   ├── ingest.py                   # Bulk-load candidates.jsonl → DB
│   └── schema.sql                  # Table definitions
├── react-frontend/
│   ├── src/
│   │   ├── App.jsx
│   │   ├── api.js                  # apiFetch wrapper (auth header injection)
│   │   ├── theme.js                # MUI dark theme (amber primary)
│   │   ├── store/
│   │   │   ├── rankSlice.js        # SSE stream consumer + Redux state
│   │   │   ├── healthSlice.js      # /api/health polling
│   │   │   └── uiSlice.js
│   │   └── components/
│   │       ├── Header.jsx          # Nav + connection status
│   │       ├── Sidebar.jsx         # JD form with presets / upload / paste tabs
│   │       ├── ResultsPanel.jsx    # Ranked list + live progress
│   │       ├── CandidateCard.jsx   # Compact result row
│   │       ├── CandidateDetail.jsx # Score bars + LLM briefing
│   │       ├── SubmitResume.jsx    # 6-step application wizard (step validation)
│   │       └── TagInput.jsx        # Tag chip input (skills, domains, locations)
├── notebooks/                      # EDA and pipeline exploration
├── sandbox/                        # Streamlit demo
├── outputs/
│   └── ranked_candidates.csv       # Submission output (top 100)
├── submission_metadata.yaml
├── requirements.txt
└── .env.example
```

---

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | Recommended | CockroachDB connection string. Falls back to `candidates.jsonl` if absent. |
| `OPENAI_API_KEY` | Recommended | Used by `/api/parse-jd` (JD extraction) and `/api/explain` (candidate briefings). Both endpoints degrade gracefully without it. |
| `API_KEY` | Production | Shared secret for `Authorization: Bearer` header. All `/api/*` routes require it when set. Leave unset for open local dev. |
| `ALLOWED_ORIGINS` | Production | Comma-separated list of allowed CORS origins, e.g. `https://myapp.vercel.app`. Defaults to `*`. |

---

## CLI (Offline Ranking)

```bash
# Rank without the web UI — produces outputs/ranked_candidates.csv
python rank.py --candidates data/India_runs_data_and_ai_challenge/candidates.jsonl \
               --out outputs/ranked_candidates.csv

# Skip LLM reranker (hybrid scores only)
python rank.py --no-rerank --candidates ./candidates.jsonl --out ./submission.csv

# Run pipeline validation against gold set
python validate_pipeline.py --skip-rerank
```

---

## Known Limitations

- **LLM reasoning requires `OPENAI_API_KEY`**. `/api/explain` returns `503` if absent; `/api/parse-jd` falls back to regex heuristics.
- **Hard filter drops ~89% of candidates** by design — all gold-bottom candidates are removed here. Unconventional titles for strong candidates may be filtered. Every rejection includes a reason string for inspection.
- **Scoring weights are hand-tuned** on a small gold set. A learned ranker (LambdaMART, ListNet) trained on 500+ recruiter judgements would outperform the current weighted formula.
- **LLM cache (`cache/candidate_llm_parse.json`)** is a flat JSON file — fine for development, not suitable for concurrent production load. The in-memory singleton avoids repeated disk reads within a single process.
- **CockroachDB retry** — the candidate submit endpoint retries up to 5× on `SerializationFailure` (transaction contention under concurrent writes). Read-path queries do not retry automatically.
