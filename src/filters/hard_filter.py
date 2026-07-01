"""
Hard Filter — Step 11.

Eliminates clear no-fits before any embedding or LLM work.
Fast: pure Python, no network calls, runs on all 100k candidates in <5s.

Design philosophy:
  Only discard on clear signals that are unambiguously disqualifying.
  Marginal cases stay in — they get down-weighted by scoring, not dropped.
  When in doubt, keep.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import NamedTuple

# ---------------------------------------------------------------------------
# Constants (mirrors candidate_parser.py — keep in sync)
# ---------------------------------------------------------------------------

_AI_ML_PATTERNS = [
    r"ml engineer", r"machine learning engineer", r"ai engineer",
    r"nlp engineer", r"data scientist", r"applied ml", r"applied scientist",
    r"ai research", r"ai specialist", r"deep learning engineer",
    r"research engineer", r"staff machine learning", r"lead ai",
    r"senior ml", r"senior ai", r"senior nlp", r"senior data scientist",
    r"principal ml", r"principal ai",
]

# Adjacent roles — not ideal but not auto-reject (domain scoring will down-weight)
_ADJACENT_PATTERNS = [
    r"data engineer", r"ml ops", r"mlops", r"ml platform",
    r"cloud engineer", r"software engineer", r"backend engineer",
    r"full.?stack", r"devops",
]

_SERVICES_COMPANIES = {
    "tcs", "infosys", "wipro", "accenture", "cognizant", "capgemini",
    "hcl", "mphasis", "tech mahindra", "hexaware", "mindtree",
    "l&t infotech", "ltimindtree",
}

_SERVICES_INDUSTRIES = {
    "it services", "consulting", "paper products", "manufacturing", "conglomerate",
}

_PRODUCT_INDUSTRIES = {
    "software", "fintech", "e-commerce", "saas", "adtech", "edtech",
    "food delivery", "gaming", "healthtech", "transportation", "internet",
    "conversational ai", "ai/ml", "insurance tech", "hrtech", "voice ai",
    "media", "proptech", "logistics", "mobility",
}

_NON_ML_TITLES = {
    "marketing manager", "hr manager", "human resources", "content writer",
    "graphic designer", "accountant", "civil engineer", "mechanical engineer",
    "sales executive", "operations manager", "customer support",
    "project manager", "business analyst", "java developer",
    "frontend engineer", "react developer", "angular developer",
    "ios developer", "android developer", "mobile developer",
    "qa engineer", "test engineer", "scrum master",
}


# ---------------------------------------------------------------------------
# Honeypot detection (Step 7 from spec — don't rank honeypots)
# ---------------------------------------------------------------------------

_TODAY = None

def _get_today():
    global _TODAY
    if _TODAY is None:
        from datetime import date
        _TODAY = date(2026, 6, 12)
    return _TODAY


def _detect_honeypot(raw: dict) -> bool:
    """
    Returns True if the profile shows honeypot signals.

    Three patterns detected:
    1. Expert in 4+ skills with 0 duration_months (classic honeypot)
    2. Stated YOE >> sum of career history durations (impossible math)
    3. Date-based timeline inconsistency:
       a. duration_months in a role differs from actual date span by >24 months
       b. Earliest career start date implies far fewer years than claimed YOE (>4y gap)
    """
    from datetime import date

    skills = raw.get("skills", [])
    ch = raw.get("career_history", [])
    yoe = raw["profile"]["years_of_experience"]
    today = _get_today()

    # Pattern 1: expert in many skills with 0 duration
    expert_zero = sum(
        1 for s in skills
        if s.get("proficiency") == "expert" and s.get("duration_months", 0) == 0
    )
    if expert_zero >= 4:
        return True

    # Pattern 2: YOE >> sum of career history (allow 1.5× for overlapping roles)
    total_months = sum(r.get("duration_months", 0) for r in ch)
    if total_months > 0 and yoe * 12 > total_months * 1.5 + 18:
        return True

    # Pattern 3a: duration_months wildly mismatches actual start→end date span
    for r in ch:
        sd = r.get("start_date")
        ed = r.get("end_date")
        dur = r.get("duration_months", 0)
        if not sd:
            continue
        try:
            start = date.fromisoformat(sd)
            end = date.fromisoformat(ed) if ed else today
            actual = (end.year - start.year) * 12 + (end.month - start.month)
            if abs(actual - dur) > 24:
                return True
        except (ValueError, TypeError):
            pass

    # Pattern 3b: earliest career start implies 4+ fewer years than claimed YOE
    if ch:
        try:
            starts = [date.fromisoformat(r["start_date"]) for r in ch if r.get("start_date")]
            if starts:
                implied_yoe = (today - min(starts)).days / 365.25
                if yoe - implied_yoe > 4:
                    return True
        except (ValueError, TypeError):
            pass

    return False


# ---------------------------------------------------------------------------
# Filter logic
# ---------------------------------------------------------------------------

class FilterResult(NamedTuple):
    passed: bool
    reason: str  # why it was dropped (empty if passed)


def _title_class(title: str) -> str:
    """Returns 'ml', 'adjacent', or 'non_ml'."""
    t = title.lower()
    if t in _NON_ML_TITLES:
        return "non_ml"
    if any(re.search(p, t) for p in _AI_ML_PATTERNS):
        return "ml"
    if any(re.search(p, t) for p in _ADJACENT_PATTERNS):
        return "adjacent"
    return "non_ml"


def _career_has_product(career_history: list[dict]) -> bool:
    return any(r.get("industry", "").lower() in _PRODUCT_INDUSTRIES for r in career_history)


def _career_is_services_only(career_history: list[dict]) -> bool:
    if not career_history:
        return False
    return all(
        r.get("industry", "").lower() in _SERVICES_INDUSTRIES
        or r.get("company", "").lower() in _SERVICES_COMPANIES
        for r in career_history
    )


def apply(raw: dict) -> FilterResult:
    """
    Returns FilterResult(passed=True) if the candidate should proceed to scoring.

    Drop rules (in priority order):
      1. Honeypot — always drop
      2. Non-ML title — drop (keyword stuffing trap)
      3. Under 3 years total experience — too junior even for consideration
      4. Services-only + no retrieval-adjacent skills + non-AI history — drop
         (must clear ALL three conditions to drop; services alone is not enough)
    """
    p = raw["profile"]
    yoe = p["years_of_experience"]
    title = p["current_title"]
    ch = raw.get("career_history", [])
    skills = raw.get("skills", [])
    skill_names_lower = {s["name"].lower() for s in skills}

    # Rule 1: Honeypot
    if _detect_honeypot(raw):
        return FilterResult(False, "honeypot")

    # Rule 2: Clear non-ML title (HR Manager, Civil Engineer, etc.)
    tc = _title_class(title)
    if tc == "non_ml":
        return FilterResult(False, f"non_ml_title:{title}")

    # Rule 3: Hard experience floor
    if yoe < 3.0:
        return FilterResult(False, f"under_3y_exp:{yoe}")

    # Rule 4: Services-only AND no technical signal at all
    # We only drop if BOTH services-only AND no ML-relevant skills exist at all
    if _career_is_services_only(ch) and not _career_has_product(ch):
        has_any_ml_skill = any(
            kw in skill_names_lower
            for kw in {
                "machine learning", "deep learning", "pytorch", "tensorflow",
                "elasticsearch", "faiss", "qdrant", "nlp", "bert", "transformer",
                "recommendation", "ranking", "retrieval", "vector",
            }
        )
        if not has_any_ml_skill:
            return FilterResult(False, "services_only_no_ml_skills")

    return FilterResult(True, "")


# ---------------------------------------------------------------------------
# Batch filter
# ---------------------------------------------------------------------------

@dataclass
class FilterStats:
    total: int
    passed: int
    dropped_honeypot: int
    dropped_non_ml: int
    dropped_too_junior: int
    dropped_services_no_skills: int

    @property
    def pass_rate(self) -> float:
        return self.passed / self.total if self.total else 0.0

    def __str__(self) -> str:
        return (
            f"Filter results: {self.passed}/{self.total} passed ({self.pass_rate:.1%})\n"
            f"  Dropped — honeypot:          {self.dropped_honeypot}\n"
            f"  Dropped — non-ML title:      {self.dropped_non_ml}\n"
            f"  Dropped — under 3y exp:      {self.dropped_too_junior}\n"
            f"  Dropped — services+no skills:{self.dropped_services_no_skills}"
        )


_MANAGEMENT_TITLE_KEYWORDS = {
    "manager", "director", "vp", "vice president", "head of", "chief",
    "cto", "ceo", "engineering manager", "em ", "em,",
}

_ACADEMIA_INDUSTRIES = {"academia", "research", "university", "education", "higher education"}


def apply_hard_filters(candidates: list[dict], jd) -> list[dict]:
    """
    Step 15 interface: takes raw candidate dicts + a ParsedJD (or duck-typed object).

    Rules:
      1. Drop if total YOE is more than 2 years below jd.min_years.
      2. Drop if candidate matches NONE of jd.must_have_skills (case-insensitive substring).
      3. Drop if jd.dealbreaker_company_types includes "services" and candidate is services-only.
      4. Drop if jd.dealbreaker_backgrounds includes "management" and current title is managerial.
      5. Drop if jd.dealbreaker_backgrounds includes "academia" and all career is academic.
      6. All other cases pass — they get penalised in scoring instead.

    Prints: "X candidates in, Y candidates after filter."
    """
    n_in = len(candidates)
    must_haves_lower = [s.lower() for s in (jd.must_have_skills or [])]
    min_years = getattr(jd, "min_years", 5)
    dealbreaker_types = {t.lower() for t in getattr(jd, "dealbreaker_company_types", [])}
    dealbreaker_bgs = {b.lower() for b in getattr(jd, "dealbreaker_backgrounds", [])}

    survivors = []
    for raw in candidates:
        yoe = raw["profile"]["years_of_experience"]
        ch = raw.get("career_history", [])

        # Rule 1: too far below minimum experience
        if yoe < min_years - 2:
            continue

        # Rule 2: no must-have skill matched at all
        if must_haves_lower:
            all_text = (
                " ".join(s["name"].lower() for s in raw.get("skills", []))
                + " "
                + " ".join(r.get("description", "").lower() for r in ch)
            )
            if not any(mh in all_text for mh in must_haves_lower):
                continue

        # Rule 3: services-only dealbreaker
        if "services" in dealbreaker_types and _career_is_services_only(ch):
            continue

        # Rule 4: management background dealbreaker
        if "management" in dealbreaker_bgs:
            title = raw["profile"].get("current_title", "").lower()
            if any(kw in title for kw in _MANAGEMENT_TITLE_KEYWORDS):
                continue

        # Rule 5: pure academia dealbreaker
        if "academia" in dealbreaker_bgs and ch:
            industries = {r.get("industry", "").lower() for r in ch if r.get("industry")}
            if industries and industries.issubset(_ACADEMIA_INDUSTRIES):
                continue

        survivors.append(raw)

    print(f"{n_in} candidates in, {len(survivors)} candidates after filter.")
    return survivors


def batch_filter(candidates: list[dict]) -> tuple[list[dict], FilterStats]:
    """
    Filter a list of raw candidate dicts.
    Returns (survivors, stats).
    """
    passed, stats = [], FilterStats(
        total=len(candidates),
        passed=0,
        dropped_honeypot=0,
        dropped_non_ml=0,
        dropped_too_junior=0,
        dropped_services_no_skills=0,
    )

    for raw in candidates:
        result = apply(raw)
        if result.passed:
            passed.append(raw)
            stats.passed += 1
        else:
            reason = result.reason
            if reason.startswith("honeypot"):
                stats.dropped_honeypot += 1
            elif reason.startswith("non_ml"):
                stats.dropped_non_ml += 1
            elif reason.startswith("under_3"):
                stats.dropped_too_junior += 1
            else:
                stats.dropped_services_no_skills += 1

    return passed, stats
