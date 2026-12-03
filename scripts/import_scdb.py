"""Create the Atlas SQLite tables and import the modern SCDB 2026-01 vote CSV."""

import argparse
import csv
import hashlib
import io
import re
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parent
DATA = SCRIPTS.parent / "data"
FILE_NAME = "SCDB_2026_01_justiceCentered_Vote.csv"
RELEASE = "SCDB_2026_01"
URL = "https://scdb.la.psu.edu/data/2026-release-01/"
CITATION = (
    "Spaeth, Harold J., Lee Epstein, Michael J. Nelson, Andrew D. Martin, et al. "
    "2026. Supreme Court Database, Version 2026 Release 01. Justice Centered Data, "
    "organized by issue/legal provision (including split votes)."
)
REQUIRED = set(
    "caseId docketId caseIssuesId voteId caseName dateDecision usCite docket "
    "justice justiceName issue vote majority".split()
)


def load_raw(db, data, source_id):
    # Historical CSV releases use Western encodings. Prefer UTF-8 when valid.
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    with io.TextIOWrapper(io.BytesIO(data), encoding=encoding, newline="") as stream:
        reader = csv.reader(stream, strict=True)
        header = next(reader, [])
        missing = REQUIRED.difference(header)
        if missing:
            raise ValueError(f"Missing CSV columns: {', '.join(sorted(missing))}")
        if any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", col) for col in header):
            raise ValueError("Unexpected CSV column name")
        cols = ", ".join(f'"{col}"' for col in header)
        definitions = ", ".join(f'"{col}" TEXT' for col in header)
        db.execute(f"""CREATE TABLE IF NOT EXISTS scdb_raw (
            source_id INTEGER NOT NULL REFERENCES sources, {definitions},
            PRIMARY KEY (source_id, voteId)
        ) WITHOUT ROWID""")
        placeholders = ", ".join("?" for col in header)
        def rows():
            for row in reader:
                if not row:
                    continue
                if len(row) != len(header):
                    raise ValueError(f"Wrong number of columns at CSV line {reader.line_num}")
                yield (source_id, *row)
        db.executemany(f"INSERT INTO scdb_raw(source_id, {cols}) VALUES (?, {placeholders})", rows())
    invalid = db.execute("""
        SELECT voteId FROM scdb_raw WHERE source_id = ? AND
        (caseId = '' OR docketId = '' OR caseIssuesId = ''
         OR substr(voteId, 1, length(caseIssuesId) + 1) != caseIssuesId || '-'
         OR substr(voteId, length(caseIssuesId) + 2) NOT GLOB '[0-9][0-9]-[0-9][0-9]')
        LIMIT 1""", (source_id,)).fetchone()
    if invalid:
        raise ValueError(f"Unexpected SCDB identifiers in vote {invalid[0]!r}")


def load_cases(db, source_id):
    # Reconcile existing hand-entered cases only on exact source facts.
    # The set is fixed before insertion so two SCDB cases never coalesce.
    existing = {}
    for row in db.execute("SELECT id, decision_date, reporter_citation, docket_number FROM cases"):
        case_id, day, cite, docket = row
        if day and cite and docket:
            existing.setdefault((day, cite, docket), []).append(case_id)

    # The first vote in SCDB order represents the first docket/issue for display.
    # All other dockets, issues, names and vote lineups remain in the raw rows.
    records = db.execute("""
        SELECT r.caseId, r.caseName, r.dateDecision, r.usCite, r.docket
        FROM scdb_raw r
        JOIN (SELECT caseId, min(voteId) AS first_vote FROM scdb_raw
              WHERE source_id = ? GROUP BY caseId) first
          ON first.first_vote = r.voteId
        WHERE r.source_id = ? ORDER BY r.caseId""", (source_id, source_id))
    for upstream_id, name, day, cite, docket in records:
        day = datetime.strptime(day, "%m/%d/%Y").date().isoformat() if day else None
        matches = existing.get((day, cite, docket), [])
        if len(matches) > 1:
            raise ValueError(f"Multiple existing Atlas cases match {upstream_id}: {matches}")
        if matches:
            case_id = matches[0]
        else:
            case_id = db.execute("""
                INSERT INTO cases(case_name, decision_date, reporter_citation, docket_number, source_url)
                VALUES (?, ?, ?, ?, ?)""", (name, day, cite or None, docket or None, URL)).lastrowid
        db.execute("INSERT INTO case_sources(source_id, source_case_id, case_id) VALUES (?, ?, ?)",
                   (source_id, upstream_id, case_id))


def load_votes(db, source_id):
    db.execute("""
        INSERT INTO justices(scdb_justice_id, scdb_name)
        SELECT justice, min(nullif(justiceName, '')) FROM scdb_raw
        WHERE source_id = ? AND CAST(justice AS INTEGER) > 0 GROUP BY justice
        ON CONFLICT(scdb_justice_id) DO NOTHING""", (source_id,))
    db.execute("""
        INSERT INTO votes(source_id, source_vote_id, case_id, justice_id, source_docket_id,
                          docket_number, source_issue_id, issue_code, lineup_id, vote_code, majority_code)
        SELECT r.source_id, r.voteId, c.case_id, j.justice_id, r.docketId, nullif(r.docket, ''),
               r.caseIssuesId, nullif(r.issue, ''), substr(r.voteId, 1, length(r.voteId) - 3),
               nullif(r.vote, ''), nullif(r.majority, '')
        FROM scdb_raw r JOIN case_sources c
          ON c.source_id = r.source_id AND c.source_case_id = r.caseId
        LEFT JOIN justices j ON j.scdb_justice_id = r.justice
        WHERE r.source_id = ?""", (source_id,))


def verify(db, source_id):
    raw, distinct_cases = db.execute(
        "SELECT count(*), count(DISTINCT caseId) FROM scdb_raw WHERE source_id = ?", (source_id,)
    ).fetchone()
    votes, justices, linked_cases = db.execute("""
        SELECT count(*), count(DISTINCT justice_id), count(DISTINCT case_id)
        FROM votes WHERE source_id = ?""", (source_id,)).fetchone()
    cases = db.execute("SELECT count(*) FROM case_sources WHERE source_id = ?", (source_id,)).fetchone()[0]
    if not raw or votes != raw or cases != distinct_cases or linked_cases != cases:
        raise ValueError("Case or vote counts do not match the raw CSV")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("A database relationship failed its foreign-key check")
    return cases, votes, justices


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=DATA / "raw" / "scdb" / FILE_NAME)
    parser.add_argument("--db", type=Path, default=DATA / "atlas.sqlite3")
    args = parser.parse_args()
    if args.csv.name != FILE_NAME:
        raise ValueError(f"This importer is for {FILE_NAME}")
    data = args.csv.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    schema = (SCRIPTS / "scdb_schema.sql").read_text(encoding="utf-8")
    args.db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(args.db, timeout=60)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript("BEGIN IMMEDIATE;\n" + schema)
        prior = db.execute("SELECT source_id, sha256 FROM sources WHERE release_id = ? AND file_name = ?",
                           (RELEASE, FILE_NAME)).fetchone()
        if prior:
            source_id, prior_hash = prior
            if prior_hash != digest:
                raise ValueError("The CSV differs from the file already imported for this release")
        else:
            source_id = db.execute("""
                INSERT INTO sources(citation, url, release_id, file_name, sha256) VALUES (?, ?, ?, ?, ?)
                """, (CITATION, URL, RELEASE, FILE_NAME, digest)).lastrowid
            load_raw(db, data, source_id)
            load_cases(db, source_id)
            load_votes(db, source_id)
        cases, votes, justices = verify(db, source_id)
    print(f"{'Already imported' if prior else 'Imported'} and verified: "
          f"{cases:,} cases, {votes:,} vote records, {justices:,} identified justices.")
    print(f"Database: {args.db.resolve()}\nSource SHA-256: {digest}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, csv.Error, sqlite3.Error) as exc:
        sys.exit(f"Import failed: {exc}")
