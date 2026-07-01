"""
AI Recruiter — FastAPI backend
Run: uvicorn api:app --reload --port 8000
"""

import json
import os
import re
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Security, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

load_dotenv()

# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

_bearer = HTTPBearer(auto_error=False)

def _require_api_key(
    creds: Optional[HTTPAuthorizationCredentials] = Security(_bearer),
):
    expected = os.getenv("API_KEY", "")
    if not expected:
        return  # API_KEY not configured — open access (dev mode)
    if not creds or creds.credentials != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
sys.path.insert(0, str(Path(__file__).parent))

# ---------------------------------------------------------------------------
# State — no longer pre-loads all candidates.
# DB path: SQL pre-filter runs at rank-time → only survivors fetched.
# File fallback: load once at startup (same as before).
# ---------------------------------------------------------------------------

_STATE: dict = {
    "source":     None,   # "db" | "file"
    "candidates": [],     # populated only for file fallback
    "lookup":     {},     # populated only for file fallback
    "total":      0,      # total candidates known
    "ready":      False,
}

CANDIDATE_PATHS = [
    Path("data/India_runs_data_and_ai_challenge/candidates.jsonl"),
    Path("data/candidates.jsonl"),
    Path("candidates.jsonl"),
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    from db.db import is_available

    if is_available():
        # DB path: just verify connectivity and count — no bulk load
        try:
            import psycopg2
            from db.db import _get_conn
            cur = _get_conn().cursor()
            cur.execute("SELECT COUNT(*) FROM candidates")
            total = cur.fetchone()[0]
            cur.close()
            _STATE["source"] = "db"
            _STATE["total"]  = total
            _STATE["ready"]  = True
            print(f"DB ready — {total:,} candidates (queries run at rank-time)", flush=True)
        except Exception as e:
            print(f"DB check failed ({e}), falling back to local file…", flush=True)

    if not _STATE["ready"]:
        # File fallback: load once
        for p in CANDIDATE_PATHS:
            if p.exists():
                print(f"Loading {p} …", flush=True)
                t0 = time.time()
                with open(p) as f:
                    cands = [json.loads(l) for l in f if l.strip()]
                _STATE["source"]     = "file"
                _STATE["candidates"] = cands
                _STATE["lookup"]     = {c["candidate_id"]: c for c in cands}
                _STATE["total"]      = len(cands)
                _STATE["ready"]      = True
                print(f"Loaded {len(cands):,} candidates from file in {time.time()-t0:.1f}s", flush=True)
                break

    if not _STATE["ready"]:
        print("WARNING: no candidate source found — /api/rank will fail", flush=True)
    yield


app = FastAPI(title="AI Recruiter", lifespan=lifespan)

from fastapi.middleware.cors import CORSMiddleware

_ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "*").split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
    allow_credentials=False,
    max_age=600,
)

# ---------------------------------------------------------------------------
# Static frontend — serves react-frontend/dist/ when built
# ---------------------------------------------------------------------------

from fastapi.staticfiles import StaticFiles

_DIST = Path(__file__).parent / "react-frontend" / "dist"

if _DIST.exists():
    app.mount("/assets", StaticFiles(directory=str(_DIST / "assets")), name="assets")


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class JDRequest(BaseModel):
    title: str = "Senior AI Engineer"
    must_have_skills: list[str] = []
    nice_to_have_skills: list[str] = []
    core_domains: list[str] = ["retrieval", "nlp"]
    min_years: int = 5
    max_years: int = 9
    dealbreaker_company_types: list[str] = ["services"]
    dealbreaker_backgrounds: list[str] = []
    required_experience_types: list[str] = []
    preferred_locations: list[str] = []
    max_notice_days: int = 90
    soft_requirements: list[str] = []
    top_n: int = 100


class ExplainRequest(BaseModel):
    candidate_id: str
    rank: int
    scores: dict          # sub-scores from the rank response
    jd: dict              # full JD payload so the LLM has context


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/api/health")
async def health():
    return {
        "ready":             _STATE["ready"],
        "source":            _STATE["source"],
        "candidates_loaded": _STATE["total"],
    }


@app.post("/api/explain")
async def explain_candidate(req: ExplainRequest, _=Depends(_require_api_key)):
    """
    Call GPT-4o-mini to produce a rich, fact-grounded explanation of why this
    candidate ranks where they do against the given JD.
    Fetches the full profile from DB so the LLM has real detail to reference.
    """
    import os
    from openai import OpenAI

    # Fetch full profile from DB (or file fallback lookup)
    raw = None
    try:
        from db.db import is_available, get_candidate
        if is_available():
            raw = get_candidate(req.candidate_id)
    except Exception:
        pass

    if raw is None and _STATE.get("lookup"):
        raw = _STATE["lookup"].get(req.candidate_id)

    if raw is None:
        raise HTTPException(404, detail="Candidate not found")

    profile  = raw.get("profile", {})
    skills   = raw.get("skills", [])
    career   = raw.get("career_history", [])
    jd       = req.jd
    scores   = req.scores

    # Build a compact profile summary for the prompt
    top_skills = ", ".join(
        f"{s['name']} ({s.get('proficiency','?')}, {s.get('duration_months',0)}mo)"
        for s in skills[:10]
    )
    career_summary = "; ".join(
        f"{r.get('title','?')} @ {r.get('company','?')} ({r.get('duration_months',0)}mo)"
        for r in career[:5]
    )

    prompt = f"""You are a senior technical recruiter evaluating a candidate for a software engineering role.

JOB DESCRIPTION
Role: {jd.get('title', 'Senior AI Engineer')}
Must-have skills: {', '.join(jd.get('must_have_skills', []))}
Nice-to-have skills: {', '.join(jd.get('nice_to_have_skills', []))}
Experience required: {jd.get('min_years', 5)}–{jd.get('max_years', 9)} years
Max notice period: {jd.get('max_notice_days', 90)} days
Core domains: {', '.join(jd.get('core_domains', []))}

CANDIDATE (Rank #{req.rank})
Title: {profile.get('current_title', '?')}
Company: {profile.get('current_company', '?')}
Experience: {profile.get('years_of_experience', '?')} years
Location: {profile.get('location', '?')}, {profile.get('country', '?')}
Top skills: {top_skills}
Career: {career_summary}
Headline: {profile.get('headline', '')}

ALGORITHMIC SCORES (0–100)
Skill match:    {scores.get('skill_score', '?')}   (33% weight)
Skill depth:    {scores.get('skill_depth_score', '?')}   (22% weight)
Experience fit: {scores.get('experience_score', '?')}   (17% weight)
Trajectory:     {scores.get('trajectory_score', '?')}   (12% weight)
Domain:         {scores.get('domain_score', '?')}   (6% weight)
Quality:        {scores.get('quality_score', '?')}   (5% weight)
Market demand:  {scores.get('demand_score', '?')}   (5% weight)
Hireability:    {scores.get('behavioral_score', '?')}   (multiplier ×0.8–1.0)
Overall score:  {scores.get('score', '?')}

Write a concise 3–4 sentence recruiter briefing explaining:
1. What specifically makes this candidate a strong (or weak) fit — reference named skills, companies, and years
2. One honest concern or gap, if any
3. A hiring recommendation (strong yes / yes with reservations / pass)

Be specific and factual. Do not use generic praise. Reference the actual skill names and companies."""

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key or api_key == "your_openai_key_here":
        raise HTTPException(503, detail="OPENAI_API_KEY not configured")

    client = OpenAI(api_key=api_key)
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        max_tokens=400,
        temperature=0.3,
        messages=[{"role": "user", "content": prompt}],
    )
    explanation = response.choices[0].message.content.strip()

    return {"candidate_id": req.candidate_id, "explanation": explanation}


@app.post("/api/rank")
async def rank_candidates(req: JDRequest, _=Depends(_require_api_key)):
    if not _STATE["ready"]:
        raise HTTPException(503, detail="No candidate source available")
    if not req.must_have_skills:
        raise HTTPException(400, detail="must_have_skills cannot be empty")

    jd = SimpleNamespace(
        must_have_skills=req.must_have_skills,
        nice_to_have_skills=req.nice_to_have_skills,
        core_domains=req.core_domains,
        min_years=req.min_years,
        max_years=req.max_years,
        dealbreaker_company_types=req.dealbreaker_company_types,
        dealbreaker_backgrounds=req.dealbreaker_backgrounds,
        required_experience_types=req.required_experience_types,
        preferred_locations=req.preferred_locations,
        max_notice_days=req.max_notice_days,
        soft_requirements=req.soft_requirements,
    )

    from src.filters.hard_filter import batch_filter, apply_hard_filters
    from src.scoring import rank_all
    from src.pipeline import build_reasoning
    import asyncio, json as _json
    from fastapi.responses import StreamingResponse

    def _emit(obj: dict) -> str:
        return f"data: {_json.dumps(obj)}\n\n"

    PROF_ORDER = {"expert": 4, "advanced": 3, "intermediate": 2, "beginner": 1}

    def _build_results(top_df, lookup):
        results = []
        for _, row in top_df.iterrows():
            cid     = str(row["candidate_id"])
            raw     = lookup.get(cid) or {}
            profile = raw.get("profile", {})
            rs      = raw.get("redrob_signals", {})
            skills  = raw.get("skills", [])
            edu     = raw.get("education", [])
            career  = raw.get("career_history", [])
            top_skills = sorted(
                [s for s in skills if s.get("name")],
                key=lambda s: (PROF_ORDER.get(s.get("proficiency", ""), 0), s.get("endorsements", 0)),
                reverse=True,
            )[:8]
            sal = rs.get("expected_salary_range_inr_lpa", {})
            results.append({
                "rank":               int(row["rank"]),
                "candidate_id":       cid,
                "name":               profile.get("anonymized_name", ""),
                "headline":           profile.get("headline", ""),
                "summary":            profile.get("summary", ""),
                "title":              str(row.get("title", "")),
                "company":            str(row.get("company", "")),
                "location":           profile.get("location", ""),
                "country":            str(row.get("country", "")),
                "industry":           profile.get("current_industry", ""),
                "company_size":       profile.get("current_company_size", ""),
                "yoe":                round(float(row.get("yoe", 0)), 1),
                "score":              round(float(row.get("score", 0)), 1),
                "skill_score":        round(float(row.get("skill_score", 0)), 1),
                "skill_depth_score":  round(float(row.get("skill_depth_score", 0)), 1),
                "experience_score":   round(float(row.get("experience_score", 0)), 1),
                "domain_score":       round(float(row.get("domain_score", 0)), 1),
                "trajectory_score":   round(float(row.get("trajectory_score", 0)), 1),
                "quality_score":      round(float(row.get("quality_score", 0)), 1),
                "demand_score":       round(float(row.get("demand_score", 0)), 1),
                "behavioral_score":   round(float(row.get("behavioral_score", 0)), 1),
                "notice_days":        int(row.get("notice_days", 60)),
                "open_to_work":       bool(row.get("open_to_work", False)),
                "work_mode":          rs.get("preferred_work_mode", ""),
                "willing_to_relocate": bool(rs.get("willing_to_relocate", False)),
                "salary_min":         float(sal.get("min", 0)),
                "salary_max":         float(sal.get("max", 0)),
                "verified_email":     bool(rs.get("verified_email", False)),
                "verified_phone":     bool(rs.get("verified_phone", False)),
                "linkedin_connected": bool(rs.get("linkedin_connected", False)),
                "github_score":       float(rs.get("github_activity_score", -1)),
                "top_skills":         top_skills,
                "education":          edu[:3],
                "career_history":     career[:5],
                "n_retrieval_adv":    int(row.get("n_retrieval_adv", 0)),
                "trajectory_pattern": str(row.get("trajectory_pattern", "flat")),
                "reasoning":          build_reasoning(row, raw) if raw else "",
            })
        return results

    async def event_stream():
        loop = asyncio.get_event_loop()
        t0   = time.time()
        try:
            # ── Stage 1: fetch ────────────────────────────────────
            yield _emit({"type": "stage", "step": 1, "label": "Fetching candidates",
                         "total": _STATE["total"]})

            if _STATE["source"] == "db":
                from db.db import get_prefiltered_candidates
                pre_candidates, total_input = await loop.run_in_executor(
                    None,
                    lambda: get_prefiltered_candidates(
                        min_yoe=max(req.min_years - 2, 0),
                        must_have_skills=req.must_have_skills,
                    ),
                )
            else:
                pre_candidates = _STATE["candidates"]
                total_input    = _STATE["total"]

            # ── Stage 2: hard filter (JD-aware first, then profile quality) ─
            yield _emit({"type": "stage", "step": 2, "label": "Hard filter",
                         "total": len(pre_candidates)})

            # JD-aware pass first (fast: YOE floor + must-have keyword check + dealbreakers)
            # Running this before batch_filter avoids heavy honeypot/title analysis on
            # candidates that would be dropped by simple JD criteria anyway.
            jd_filtered = await loop.run_in_executor(
                None, lambda: apply_hard_filters(pre_candidates, jd)
            )
            # Profile quality pass on the smaller JD-filtered pool
            survivors, stats = await loop.run_in_executor(
                None, lambda: batch_filter(jd_filtered)
            )
            yield _emit({"type": "filtered", "step": 2,
                         "passed": len(survivors),
                         "dropped": stats.total - len(survivors)})

            # ── Stage 3: score ────────────────────────────────────
            yield _emit({"type": "stage", "step": 3, "label": "Scoring candidates",
                         "total": len(survivors)})

            df = await loop.run_in_executor(
                None,
                lambda: rank_all(survivors, jd, jd_embedding=None, emb_cache=None, verbose=False),
            )
            elapsed = round(time.time() - t0, 1)

            lookup = ({c["candidate_id"]: c for c in pre_candidates}
                      if _STATE["source"] == "db" else _STATE["lookup"])

            top_n  = min(max(req.top_n, 1), 100)
            top_df = df.head(top_n).copy().reset_index(drop=True)
            top_df["rank"] = top_df.index + 1
            results = _build_results(top_df, lookup)

            # ── Persist (best-effort) ─────────────────────────────
            try:
                from db.db import is_available, save_ranked_run
                if is_available():
                    await loop.run_in_executor(None, lambda: save_ranked_run(
                        jd_title=req.title,
                        jd_payload=req.model_dump(),
                        results=results,
                        survivors=len(survivors),
                        total_input=total_input,
                        elapsed_seconds=elapsed,
                    ))
            except Exception:
                pass

            yield _emit({"type": "done", "payload": {
                "elapsed_seconds": elapsed,
                "total_input":     total_input,
                "survivors":       len(survivors),
                "returned":        len(results),
                "filter_summary":  str(stats),
                "results":         results,
            }})

        except Exception as exc:
            yield _emit({"type": "error", "detail": str(exc)})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/candidates", status_code=201)
async def submit_candidate(payload: dict, _=Depends(_require_api_key)):
    """
    Accept a candidate submission from the resume form.
    Validates required fields, fills in system-default redrob_signals,
    inserts into CockroachDB, and returns the generated candidate_id.
    """
    import uuid
    from datetime import date

    # Required profile fields
    profile = payload.get("profile", {})
    required = ["current_title", "years_of_experience", "country"]
    missing = [f for f in required if not profile.get(f)]
    if missing:
        raise HTTPException(400, detail=f"Missing required fields: {missing}")

    # Generate a stable candidate_id
    candidate_id = "CAND_" + uuid.uuid4().hex[:8].upper()
    today = date.today().isoformat()

    # Compute completeness before building redrob_signals
    completeness_score, completeness_breakdown = _compute_completeness(payload)

    # System-default redrob_signals (platform would populate these over time)
    submitted_signals = payload.get("redrob_signals", {})
    redrob_signals = {
        "profile_completeness_score": completeness_score,
        "signup_date":                today,
        "last_active_date":           today,
        "open_to_work_flag":          submitted_signals.get("open_to_work_flag", True),
        "profile_views_received_30d": 0,
        "applications_submitted_30d": 0,
        "recruiter_response_rate":    0.5,
        "avg_response_time_hours":    24.0,
        "skill_assessment_scores":    {},
        "connection_count":           0,
        "endorsements_received":      sum(s.get("endorsements", 0) for s in payload.get("skills", [])),
        "notice_period_days":         submitted_signals.get("notice_period_days", 60),
        "expected_salary_range_inr_lpa": submitted_signals.get("expected_salary_range_inr_lpa", {"min": 0, "max": 0}),
        "preferred_work_mode":        submitted_signals.get("preferred_work_mode", "hybrid"),
        "willing_to_relocate":        submitted_signals.get("willing_to_relocate", False),
        "github_activity_score":      submitted_signals.get("github_activity_score", -1),
        "search_appearance_30d":      0,
        "saved_by_recruiters_30d":    0,
        "interview_completion_rate":  0.8,
        "offer_acceptance_rate":      -1,  # no prior offers yet
        "verified_email":             False,
        "verified_phone":             False,
        "linkedin_connected":         submitted_signals.get("linkedin_connected", False),
    }

    doc = {
        "candidate_id":   candidate_id,
        "profile":        profile,
        "career_history": payload.get("career_history", []),
        "education":      payload.get("education", []),
        "skills":         payload.get("skills", []),
        "certifications": payload.get("certifications", []),
        "languages":      payload.get("languages", []),
        "redrob_signals": redrob_signals,
    }

    try:
        from db.db import is_available, _get_conn
        import psycopg2, psycopg2.extras

        if not is_available():
            raise HTTPException(503, detail="Database not available")

        p = doc["profile"]
        row = [(
            candidate_id,
            p.get("anonymized_name", ""),
            p.get("current_title", ""),
            p.get("current_company", ""),
            p.get("country", ""),
            p.get("location", ""),
            p.get("years_of_experience"),
            p.get("current_industry", ""),
            p.get("headline", ""),
            json.dumps(p),
            json.dumps(doc["career_history"]),
            json.dumps(doc["education"]),
            json.dumps(doc["skills"]),
            json.dumps(doc["certifications"]),
            json.dumps(doc["languages"]),
            json.dumps(redrob_signals),
        )]

        # CockroachDB uses optimistic concurrency and may abort transactions
        # under write contention — retry up to 5 times with exponential backoff.
        max_retries = 5
        for attempt in range(max_retries):
            try:
                conn = _get_conn()
                cur  = conn.cursor()
                psycopg2.extras.execute_values(cur, """
                    INSERT INTO candidates (
                        candidate_id, anonymized_name, current_title, current_company, country, location,
                        years_of_experience, current_industry, headline,
                        profile, career_history, education, skills,
                        certifications, languages, redrob_signals
                    ) VALUES %s
                    ON CONFLICT (candidate_id) DO NOTHING
                """, row)
                conn.commit()
                cur.close()
                break  # success
            except psycopg2.errors.SerializationFailure:
                # SQLSTATE 40001 — CockroachDB transaction retry required
                try:
                    conn.rollback()
                except Exception:
                    pass
                if attempt == max_retries - 1:
                    raise
                import time as _time
                _time.sleep(0.1 * (2 ** attempt))  # 100ms, 200ms, 400ms, 800ms
            except Exception:
                try:
                    conn.rollback()
                except Exception:
                    pass
                raise
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, detail=f"DB insert failed: {e}")

    return {
        "candidate_id":          candidate_id,
        "message":               "Profile submitted successfully",
        "completeness_score":    completeness_score,
        "completeness_breakdown": completeness_breakdown,
    }


def _compute_completeness(payload: dict) -> tuple[float, dict]:
    """
    Granular profile completeness — 0 to 100.
    Returns (score, breakdown_dict) so the response can explain what's missing.

    Sections and max points:
      profile basics     — 25 pts  (title, summary length, headline, location, company)
      skills             — 25 pts  (count, proficiency detail, duration)
      career history     — 25 pts  (count, descriptions, duration filled)
      education          — 10 pts  (count, field, grade)
      extra              — 10 pts  (certifications, languages, LinkedIn, GitHub)
      preferences        — 5 pts   (notice, salary, work mode)
    Total max: 100
    """
    p    = payload.get("profile", {})
    sk   = payload.get("skills", [])
    ch   = payload.get("career_history", [])
    edu  = payload.get("education", [])
    certs = payload.get("certifications", [])
    langs = payload.get("languages", [])
    rs   = payload.get("redrob_signals", {})
    breakdown = {}

    # ── Profile basics (25 pts) ──────────────────────────────
    pts = 0.0
    if p.get("current_title"):        pts += 5
    summary = p.get("summary", "")
    if len(summary) >= 200:           pts += 8   # detailed summary
    elif len(summary) >= 80:          pts += 4   # short summary
    if p.get("headline"):             pts += 4
    if p.get("location"):             pts += 4
    if p.get("current_company"):      pts += 4
    breakdown["profile_basics"] = {"earned": round(pts), "max": 25}

    total = pts

    # ── Skills (25 pts) ──────────────────────────────────────
    pts = 0.0
    n_skills = len([s for s in sk if s.get("name", "").strip()])
    if n_skills >= 10:                pts += 8
    elif n_skills >= 5:               pts += 5
    elif n_skills >= 1:               pts += 2
    # Skills with duration filled
    with_duration = sum(1 for s in sk if s.get("duration_months", 0) > 0)
    if with_duration >= 5:            pts += 7
    elif with_duration >= 2:          pts += 4
    # Skills with advanced/expert proficiency
    adv_count = sum(1 for s in sk if s.get("proficiency") in ("advanced", "expert"))
    if adv_count >= 3:                pts += 6
    elif adv_count >= 1:              pts += 3
    # Endorsements present
    with_endorsements = sum(1 for s in sk if s.get("endorsements", 0) > 0)
    if with_endorsements >= 3:        pts += 4
    elif with_endorsements >= 1:      pts += 2
    breakdown["skills"] = {"earned": round(pts), "max": 25}
    total += pts

    # ── Career history (25 pts) ──────────────────────────────
    pts = 0.0
    valid_roles = [r for r in ch if r.get("company", "").strip()]
    n_roles = len(valid_roles)
    if n_roles >= 3:                  pts += 8
    elif n_roles >= 2:                pts += 5
    elif n_roles >= 1:                pts += 2
    # Roles with descriptions
    with_desc = sum(1 for r in valid_roles if len(r.get("description", "")) >= 80)
    if with_desc >= 2:                pts += 9
    elif with_desc >= 1:              pts += 5
    # Roles with dates + duration
    with_dates = sum(1 for r in valid_roles if r.get("start_date") and r.get("duration_months", 0) > 0)
    if with_dates >= 2:               pts += 8
    elif with_dates >= 1:             pts += 4
    breakdown["career_history"] = {"earned": round(pts), "max": 25}
    total += pts

    # ── Education (10 pts) ───────────────────────────────────
    pts = 0.0
    valid_edu = [e for e in edu if e.get("institution", "").strip()]
    if valid_edu:                     pts += 4
    if any(e.get("field_of_study") for e in valid_edu): pts += 3
    if any(e.get("grade") for e in valid_edu):          pts += 3
    breakdown["education"] = {"earned": round(pts), "max": 10}
    total += pts

    # ── Extra (10 pts) ───────────────────────────────────────
    pts = 0.0
    if certs:                         pts += 3
    if langs:                         pts += 2
    if rs.get("linkedin_connected"):  pts += 3
    if rs.get("github_activity_score", -1) >= 0: pts += 2
    breakdown["extra"] = {"earned": round(pts), "max": 10}
    total += pts

    # ── Preferences (5 pts) ──────────────────────────────────
    pts = 0.0
    if rs.get("notice_period_days"):  pts += 2
    sal = rs.get("expected_salary_range_inr_lpa", {})
    if sal.get("min") or sal.get("max"): pts += 2
    if rs.get("preferred_work_mode"): pts += 1
    breakdown["preferences"] = {"earned": round(pts), "max": 5}
    total += pts

    final = round(min(total, 100.0), 1)
    breakdown["total"] = final
    return final, breakdown


@app.get("/api/runs")
async def list_runs(_=Depends(_require_api_key)):
    try:
        from db.db import is_available, get_recent_runs
        if is_available():
            return {"runs": get_recent_runs(20)}
    except Exception:
        pass
    return {"runs": []}


@app.post("/api/parse-jd")
async def parse_jd(file: Optional[UploadFile] = File(None), text: str = Form(""), _=Depends(_require_api_key)):
    raw_text = text

    if file and file.filename:
        content = await file.read()
        fname   = file.filename.lower()
        if fname.endswith(".docx"):
            import subprocess, tempfile, os
            with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp:
                tmp.write(content)
                tmp_path = tmp.name
            try:
                r = subprocess.run(
                    ["textutil", "-convert", "txt", "-stdout", tmp_path],
                    capture_output=True, text=True, timeout=10,
                )
                raw_text = r.stdout if r.returncode == 0 else content.decode("utf-8", errors="ignore")
            except Exception:
                raw_text = content.decode("utf-8", errors="ignore")
            finally:
                try: os.unlink(tmp_path)
                except Exception: pass
        else:
            raw_text = content.decode("utf-8", errors="ignore")

    return _parse_jd_text(raw_text)


# ---------------------------------------------------------------------------
# JD text parser — LLM-powered with regex fallback
# ---------------------------------------------------------------------------

_JD_PARSE_PROMPT = """\
You are an expert technical recruiter. Extract structured information from the job description below.

Return ONLY valid JSON with exactly these keys (no markdown, no explanation):

{{
  "title": "<job title, e.g. Senior ML Engineer>",
  "must_have_skills": ["skill1", "skill2", ...],
  "nice_to_have_skills": ["skill1", "skill2", ...],
  "core_domains": ["<one or more of: retrieval, nlp, cv, speech, data_eng>"],
  "min_years": <integer>,
  "max_years": <integer>,
  "max_notice_days": <integer, default 60>,
  "preferred_locations": ["city or country if mentioned", ...],
  "dealbreaker_company_types": ["services" if pure IT services background is disqualifying, else []],
  "dealbreaker_backgrounds": ["management" if IC-only role, "academia" if pure academia is disqualifying, else []]
}}

Rules:
- must_have_skills: concrete tools, languages, frameworks explicitly required — not soft skills
- nice_to_have_skills: explicitly listed as preferred/bonus/plus — not inferred
- core_domains: choose from exactly [retrieval, nlp, cv, speech, data_eng] based on what the role primarily works on
- min_years / max_years: extract from "X-Y years" or "X+ years" patterns; default 5/9 if absent
- max_notice_days: extract from "X day notice" or "immediate joiner"; default 60
- preferred_locations: only if the JD explicitly names a city/country/region as required or preferred
- dealbreaker_company_types: include "services" only if the JD explicitly disqualifies pure IT services backgrounds
- dealbreaker_backgrounds: include "management" only if role is explicitly IC-only; include "academia" only if pure academia background is explicitly disqualifying

JOB DESCRIPTION:
---
{text}
---"""

_DOMAIN_POOL_FALLBACK = {
    "retrieval": ["retrieval", "search", "ranking", "recommendation", "vector"],
    "nlp":       ["nlp", "natural language", "bert", "transformer", "language model", "llm"],
    "cv":        ["computer vision", "image classification", "object detection", "opencv"],
    "speech":    ["speech", "asr", "tts", "audio"],
    "data_eng":  ["data pipeline", "etl", "airflow", "spark", "kafka", "dbt"],
}


def _parse_jd_text_regex(text: str) -> dict:
    """Fast regex+keyword fallback — used when OpenAI is unavailable."""
    tl = text.lower()
    min_y, max_y = 5, 9
    for pat in [r"(\d+)\s*[\-–]\s*(\d+)\s+years?", r"(\d+)\+\s+years?"]:
        m = re.search(pat, tl)
        if m:
            min_y = int(m.group(1))
            max_y = int(m.group(2)) if len(m.groups()) >= 2 else min_y + 4
            break

    # Extract skills: any word/phrase in title-case or adjacent to keywords
    words = re.findall(r"[A-Za-z][A-Za-z0-9\-\+\.#]+(?: [A-Za-z][A-Za-z0-9\-\+\.#]+)?", text)
    tech_words = {
        w.lower() for w in words
        if len(w) >= 3 and not w.lower() in {
            "the", "and", "for", "with", "that", "this", "you", "are", "will",
            "our", "your", "have", "work", "team", "role", "must", "good",
        }
    }
    must = sorted(tech_words)[:20]

    domains = [d for d, kws in _DOMAIN_POOL_FALLBACK.items() if any(k in tl for k in kws)]
    if not domains:
        domains = ["retrieval", "nlp"]

    notice = 60
    nm = re.search(r"(\d+)\s*-?\s*day[s]?\s+notice", tl)
    if nm:
        notice = int(nm.group(1))

    disq_types = []
    if any(w in tl for w in ["tcs", "infosys", "wipro", "accenture", "cognizant", "services only"]):
        disq_types = ["services"]

    return {
        "title": "",
        "min_years": min_y, "max_years": max_y,
        "must_have_skills": must, "nice_to_have_skills": [],
        "core_domains": domains, "max_notice_days": notice,
        "preferred_locations": [],
        "dealbreaker_company_types": disq_types, "dealbreaker_backgrounds": [],
    }


def _parse_jd_text(text: str) -> dict:
    """
    Parse a JD using GPT-4o-mini for accurate, context-aware extraction.
    Falls back to regex heuristics if OpenAI is not configured or call fails.
    """
    api_key = os.getenv("OPENAI_API_KEY", "")
    if not api_key or api_key == "your_openai_key_here":
        return _parse_jd_text_regex(text)

    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key)

        # Truncate to ~4000 tokens worth of text to keep cost low
        truncated = text[:12000]

        response = client.chat.completions.create(
            model="gpt-4o-mini",
            temperature=0,
            max_tokens=600,
            messages=[{
                "role": "user",
                "content": _JD_PARSE_PROMPT.format(text=truncated),
            }],
        )
        raw = response.choices[0].message.content.strip()

        # Strip markdown code fences if model wraps in ```json
        if raw.startswith("```"):
            raw = re.sub(r"^```[a-z]*\n?", "", raw)
            raw = re.sub(r"\n?```$", "", raw)

        parsed = json.loads(raw)

        # Validate / sanitise
        valid_domains = {"retrieval", "nlp", "cv", "speech", "data_eng"}
        domains = [d for d in parsed.get("core_domains", []) if d in valid_domains]
        if not domains:
            domains = ["retrieval", "nlp"]

        return {
            "title":                     str(parsed.get("title", ""))[:100],
            "min_years":                 int(parsed.get("min_years", 5)),
            "max_years":                 int(parsed.get("max_years", 9)),
            "must_have_skills":          [str(s) for s in parsed.get("must_have_skills", [])][:30],
            "nice_to_have_skills":       [str(s) for s in parsed.get("nice_to_have_skills", [])][:20],
            "core_domains":              domains,
            "max_notice_days":           int(parsed.get("max_notice_days", 60)),
            "preferred_locations":       [str(s) for s in parsed.get("preferred_locations", [])][:10],
            "dealbreaker_company_types": [str(s) for s in parsed.get("dealbreaker_company_types", [])],
            "dealbreaker_backgrounds":   [str(s) for s in parsed.get("dealbreaker_backgrounds", [])],
        }

    except Exception:
        # Any failure (network, parse error, quota) → fall back to regex
        return _parse_jd_text_regex(text)


# ---------------------------------------------------------------------------
# SPA catch-all — MUST be last so /api/* routes take priority
# ---------------------------------------------------------------------------

@app.get("/")
@app.get("/{full_path:path}")
async def serve_spa(full_path: str = ""):
    if full_path:
        candidate = _DIST / full_path
        if candidate.exists() and candidate.is_file():
            from fastapi.responses import FileResponse
            return FileResponse(str(candidate))
    index = _DIST / "index.html"
    if index.exists():
        from fastapi.responses import FileResponse
        return FileResponse(str(index))
    return HTMLResponse("<h1>Frontend not built — run: cd react-frontend && npm run build</h1>", status_code=503)
