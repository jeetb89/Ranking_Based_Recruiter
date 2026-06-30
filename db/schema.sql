-- Run once against your CockroachDB Serverless cluster
-- cockroach sql --url "$DATABASE_URL" < db/schema.sql

CREATE TABLE IF NOT EXISTS candidates (
    candidate_id       TEXT PRIMARY KEY,

    -- Flat profile fields (indexed for fast filter queries)
    anonymized_name    TEXT,
    current_title      TEXT,
    current_company    TEXT,
    country            TEXT,
    location           TEXT,
    years_of_experience FLOAT,
    current_industry   TEXT,
    headline           TEXT,

    -- Full nested document columns (JSONB)
    profile            JSONB NOT NULL DEFAULT '{}',
    career_history     JSONB NOT NULL DEFAULT '[]',
    education          JSONB NOT NULL DEFAULT '[]',
    skills             JSONB NOT NULL DEFAULT '[]',
    certifications     JSONB NOT NULL DEFAULT '[]',
    languages          JSONB NOT NULL DEFAULT '[]',
    redrob_signals     JSONB NOT NULL DEFAULT '{}',

    -- Timestamps
    inserted_at        TIMESTAMPTZ DEFAULT now()
);

-- Indexes for common filter paths
CREATE INDEX IF NOT EXISTS idx_candidates_country   ON candidates (country);
CREATE INDEX IF NOT EXISTS idx_candidates_yoe       ON candidates (years_of_experience);
CREATE INDEX IF NOT EXISTS idx_candidates_industry  ON candidates (current_industry);

-- Table for storing ranked pipeline runs
CREATE TABLE IF NOT EXISTS ranked_runs (
    run_id          TEXT PRIMARY KEY DEFAULT gen_random_uuid()::TEXT,
    jd_title        TEXT,
    jd_payload      JSONB NOT NULL DEFAULT '{}',
    results         JSONB NOT NULL DEFAULT '[]',  -- top-N candidate results
    survivors       INT,
    total_input     INT,
    elapsed_seconds FLOAT,
    created_at      TIMESTAMPTZ DEFAULT now()
);
