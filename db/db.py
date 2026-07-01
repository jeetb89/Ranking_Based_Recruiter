"""
Database helpers — CockroachDB (PostgreSQL-compatible).
Falls back gracefully when DATABASE_URL is not set (pipeline still works from local JSONL).
"""

import json
import os
from typing import Optional

_conn = None

# Non-ML titles that can be filtered in SQL (mirrors hard_filter._NON_ML_TITLES)
_NON_ML_TITLES_SQL = (
    "marketing manager", "hr manager", "human resources", "content writer",
    "graphic designer", "accountant", "civil engineer", "mechanical engineer",
    "sales executive", "operations manager", "customer support",
    "project manager", "business analyst", "java developer",
    "frontend engineer", "react developer", "angular developer",
    "ios developer", "android developer", "mobile developer",
    "qa engineer", "test engineer", "scrum master",
)


def _get_conn():
    global _conn
    if _conn is None or _conn.closed:
        import psycopg2
        url = os.environ.get("DATABASE_URL")
        if not url:
            raise RuntimeError("DATABASE_URL not set")
        _conn = psycopg2.connect(url)
        _conn.autocommit = False
    return _conn


def is_available() -> bool:
    try:
        _get_conn()
        return True
    except Exception:
        return False


# ── Smart pre-filter (replaces full table scan) ───────────────

def get_prefiltered_candidates(
    min_yoe: float = 3.0,
    must_have_skills=None,
) -> tuple:
    """
    Push the cheap hard-filter rules into SQL so only ~10-20k rows
    come over the wire instead of all 100k.

    SQL handles:
      1. years_of_experience >= min_yoe      (indexed flat column)
      2. current_title not in non-ML titles  (indexed flat column)
      3. At least one must-have skill keyword (skills JSONB scan)

    Python (hard_filter.py) then handles:
      4. Honeypot detection (date math — too complex for SQL)
      5. Services-only check + JD must-have skill text search

    Returns (candidates_list, total_in_db).
    """
    conn = _get_conn()
    cur  = conn.cursor()

    # Total count (cheap — uses stats, not a scan)
    cur.execute("SELECT COUNT(*) FROM candidates")
    total = cur.fetchone()[0]

    # Build WHERE clauses
    params: list = []
    where = ["years_of_experience >= %s"]
    params.append(min_yoe)

    # Exclude obvious non-ML titles
    where.append("lower(current_title) != ALL(%s)")
    params.append(list(_NON_ML_TITLES_SQL))

    # Must-have skills: at least one keyword appears in any skill name
    if must_have_skills:
        skill_conditions = " OR ".join(
            "EXISTS (SELECT 1 FROM jsonb_array_elements(skills) s "
            f"WHERE lower(s->>'name') LIKE %s)"
            for _ in must_have_skills
        )
        where.append(f"({skill_conditions})")
        for kw in must_have_skills:
            params.append(f"%{kw.lower()}%")

    sql = f"""
        SELECT candidate_id, anonymized_name, profile, career_history, education,
               skills, certifications, languages, redrob_signals
        FROM candidates
        WHERE {' AND '.join(where)}
    """

    cur.execute(sql, params)
    rows = cur.fetchall()
    cur.close()
    return [_row_to_doc(r) for r in rows], total


# ── Single-record lookup ──────────────────────────────────────

def get_candidate(candidate_id: str) -> Optional[dict]:
    conn = _get_conn()
    cur  = conn.cursor()
    cur.execute("""
        SELECT candidate_id, anonymized_name, profile, career_history, education,
               skills, certifications, languages, redrob_signals
        FROM candidates WHERE candidate_id = %s
    """, (candidate_id,))
    row = cur.fetchone()
    cur.close()
    return _row_to_doc(row) if row else None


def get_candidates_by_ids(ids: list[str]) -> list[dict]:
    if not ids:
        return []
    conn = _get_conn()
    cur  = conn.cursor()
    cur.execute("""
        SELECT candidate_id, anonymized_name, profile, career_history, education,
               skills, certifications, languages, redrob_signals
        FROM candidates WHERE candidate_id = ANY(%s)
    """, (ids,))
    rows = cur.fetchall()
    cur.close()
    return [_row_to_doc(r) for r in rows]


def get_all_candidates() -> list[dict]:
    """Full scan — only used if no JD context is available."""
    conn = _get_conn()
    cur  = conn.cursor()
    cur.execute("""
        SELECT candidate_id, anonymized_name, profile, career_history, education,
               skills, certifications, languages, redrob_signals
        FROM candidates
    """)
    rows = cur.fetchall()
    cur.close()
    return [_row_to_doc(r) for r in rows]


def _row_to_doc(row) -> dict:
    cid, name, profile, ch, edu, skills, certs, langs, rs = row
    doc_profile = _j(profile)
    # Keep the flat column authoritative; backfill profile dict if missing
    if name and not doc_profile.get("anonymized_name"):
        doc_profile["anonymized_name"] = name
    return {
        "candidate_id":   cid,
        "anonymized_name": name or doc_profile.get("anonymized_name", ""),
        "profile":        doc_profile,
        "career_history": _j(ch),
        "education":      _j(edu),
        "skills":         _j(skills),
        "certifications": _j(certs),
        "languages":      _j(langs),
        "redrob_signals": _j(rs),
    }


def _j(val):
    if isinstance(val, str):
        return json.loads(val)
    return val


# ── Write ─────────────────────────────────────────────────────

def save_ranked_run(
    jd_title: str,
    jd_payload: dict,
    results: list[dict],
    survivors: int,
    total_input: int,
    elapsed_seconds: float,
) -> str:
    """Persist a ranking run; returns the run_id."""
    conn = _get_conn()
    cur  = conn.cursor()
    cur.execute("""
        INSERT INTO ranked_runs
            (jd_title, jd_payload, results, survivors, total_input, elapsed_seconds)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING run_id
    """, (
        jd_title,
        json.dumps(jd_payload),
        json.dumps(results),
        survivors,
        total_input,
        elapsed_seconds,
    ))
    run_id = cur.fetchone()[0]
    conn.commit()
    cur.close()
    return run_id


def get_recent_runs(limit: int = 10) -> list[dict]:
    conn = _get_conn()
    cur  = conn.cursor()
    cur.execute("""
        SELECT run_id, jd_title, survivors, total_input, elapsed_seconds, created_at
        FROM ranked_runs
        ORDER BY created_at DESC
        LIMIT %s
    """, (limit,))
    cols = ["run_id", "jd_title", "survivors", "total_input", "elapsed_seconds", "created_at"]
    rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    cur.close()
    return rows
