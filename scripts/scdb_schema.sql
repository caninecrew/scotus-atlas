CREATE TABLE IF NOT EXISTS cases (
    id INTEGER PRIMARY KEY,
    case_name TEXT NOT NULL,
    docket_number TEXT,
    decision_date TEXT,
    reporter_citation TEXT,
    source_url TEXT
);

CREATE TABLE IF NOT EXISTS sources (
    source_id INTEGER PRIMARY KEY,
    citation TEXT NOT NULL,
    url TEXT NOT NULL,
    release_id TEXT,
    file_name TEXT,
    sha256 TEXT,
    imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (release_id, file_name)
);

-- The same Atlas case can be identified in multiple source files.
CREATE TABLE IF NOT EXISTS case_sources (
    source_id INTEGER NOT NULL REFERENCES sources,
    source_case_id TEXT NOT NULL,
    case_id INTEGER NOT NULL REFERENCES cases(id),
    PRIMARY KEY (source_id, source_case_id),
    UNIQUE (source_id, case_id)
);

-- Some legacy records supply case facts but have no justice or vote ID.
-- Retain all of their original CSV fields, including the missing-value markers.
CREATE TABLE IF NOT EXISTS scdb_case_only_raw (
    source_id INTEGER NOT NULL REFERENCES sources,
    source_case_id TEXT NOT NULL,
    record_json TEXT NOT NULL,
    PRIMARY KEY (source_id, source_case_id)
);

CREATE TABLE IF NOT EXISTS justices (
    justice_id INTEGER PRIMARY KEY,
    scdb_justice_id TEXT NOT NULL UNIQUE,
    scdb_name TEXT
);

-- The raw table, created from the CSV header, retains every original column.
CREATE TABLE IF NOT EXISTS votes (
    source_id INTEGER NOT NULL REFERENCES sources,
    source_vote_id TEXT NOT NULL,
    case_id INTEGER NOT NULL REFERENCES cases(id),
    justice_id INTEGER REFERENCES justices,
    source_docket_id TEXT NOT NULL,
    docket_number TEXT,
    source_issue_id TEXT NOT NULL,
    issue_code TEXT,
    lineup_id TEXT NOT NULL,
    vote_code TEXT,
    majority_code TEXT,
    PRIMARY KEY (source_id, source_vote_id),
    FOREIGN KEY (source_id, source_vote_id) REFERENCES scdb_raw(source_id, voteId),
    FOREIGN KEY (source_id, case_id) REFERENCES case_sources(source_id, case_id)
);
CREATE INDEX IF NOT EXISTS votes_by_case ON votes(case_id, lineup_id);
CREATE INDEX IF NOT EXISTS votes_by_justice ON votes(justice_id, case_id);

-- Each relationship can carry its own evidence, opinion role and pinpoint.
CREATE TABLE IF NOT EXISTS case_citations (
    citing_case_id INTEGER NOT NULL REFERENCES cases(id),
    cited_case_id INTEGER NOT NULL REFERENCES cases(id),
    source_id INTEGER NOT NULL REFERENCES sources,
    locator TEXT NOT NULL,
    opinion_role TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (citing_case_id, cited_case_id, source_id, locator, opinion_role)
);
CREATE INDEX IF NOT EXISTS cited_by ON case_citations(cited_case_id);

-- Source lookups for page generation and exports. A vote's source record
-- also locates its original justice name, issue, and majority/dissent codes.
CREATE VIEW IF NOT EXISTS citations AS
SELECT 'case' AS record_type, CAST(case_id AS TEXT) AS record_id,
       source_id, 'caseId' AS locator_type, source_case_id AS locator
FROM case_sources
UNION ALL
SELECT 'vote', source_vote_id, source_id, 'voteId', source_vote_id FROM votes
UNION ALL
SELECT 'justice', CAST(justice_id AS TEXT), source_id, 'voteId', min(source_vote_id)
FROM votes WHERE justice_id IS NOT NULL GROUP BY source_id, justice_id;
