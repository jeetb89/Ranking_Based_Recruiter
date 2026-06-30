"""
Load candidates.jsonl → CockroachDB Serverless.

Usage:
    python db/ingest.py                        # full 100k load
    python db/ingest.py --limit 1000           # quick test
    python db/ingest.py --resume               # skip already-inserted rows

Requirements:
    DATABASE_URL env var (from .env or export)
    psycopg2-binary installed in venv
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

load_dotenv()

CANDIDATES_PATH = Path(__file__).parent.parent / "data/India_runs_data_and_ai_challenge/candidates.jsonl"
BATCH_SIZE = 500


def get_conn():
    url = os.environ.get("DATABASE_URL")
    if not url:
        sys.exit("ERROR: DATABASE_URL not set. Add it to .env or export it.")
    return psycopg2.connect(url)


def load_existing_ids(cur):
    cur.execute("SELECT candidate_id FROM candidates")
    return {row[0] for row in cur.fetchall()}


def row_from(doc: dict) -> tuple:
    p = doc.get("profile", {})
    return (
        doc["candidate_id"],
        p.get("anonymized_name", ""),
        p.get("current_title", ""),
        p.get("current_company", ""),
        p.get("country", ""),
        p.get("location", ""),
        p.get("years_of_experience"),
        p.get("current_industry", ""),
        p.get("headline", ""),
        json.dumps(p),
        json.dumps(doc.get("career_history", [])),
        json.dumps(doc.get("education", [])),
        json.dumps(doc.get("skills", [])),
        json.dumps(doc.get("certifications", [])),
        json.dumps(doc.get("languages", [])),
        json.dumps(doc.get("redrob_signals", {})),
    )


INSERT_SQL = """
INSERT INTO candidates (
    candidate_id, anonymized_name, current_title, current_company, country, location,
    years_of_experience, current_industry, headline,
    profile, career_history, education, skills,
    certifications, languages, redrob_signals
) VALUES %s
ON CONFLICT (candidate_id) DO NOTHING
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="Max candidates to ingest (0=all)")
    parser.add_argument("--resume", action="store_true", help="Skip already-inserted rows")
    args = parser.parse_args()

    conn = get_conn()
    cur  = conn.cursor()

    existing = set()
    if args.resume:
        print("Fetching existing IDs…")
        existing = load_existing_ids(cur)
        print(f"  {len(existing):,} already in DB — will skip")

    print(f"Reading {CANDIDATES_PATH}…")
    t0 = time.time()
    batch, total, skipped = [], 0, 0

    with open(CANDIDATES_PATH) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            doc = json.loads(line)
            cid = doc.get("candidate_id", "")
            if cid in existing:
                skipped += 1
                continue

            batch.append(row_from(doc))
            total += 1

            if len(batch) >= BATCH_SIZE:
                psycopg2.extras.execute_values(cur, INSERT_SQL, batch, page_size=BATCH_SIZE)
                conn.commit()
                elapsed = time.time() - t0
                rate = total / elapsed
                print(f"  inserted {total:,}  ({rate:.0f}/s)  skipped {skipped:,}", end="\r")
                batch = []

            if args.limit and total >= args.limit:
                break

    if batch:
        psycopg2.extras.execute_values(cur, INSERT_SQL, batch, page_size=BATCH_SIZE)
        conn.commit()

    elapsed = time.time() - t0
    print(f"\nDone: {total:,} inserted, {skipped:,} skipped in {elapsed:.1f}s")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
