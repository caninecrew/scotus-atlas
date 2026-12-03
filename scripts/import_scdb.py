"""Import a supported SCDB justice-centered CSV into the Atlas SQLite database."""

import argparse
import csv
import hashlib
import io
import json
import re
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import NamedTuple


SCRIPTS = Path(__file__).resolve().parent
DATA = SCRIPTS.parent / "data"
MODERN_FILE = "SCDB_2026_01_justiceCentered_Vote.csv"
LEGACY_FILE = "SCDB_Legacy_07_justiceCentered_Citation.csv"


class Release(NamedTuple):
    release_id: str
    url: str
    citation: str


RELEASES = {
    MODERN_FILE: Release(
        "SCDB_2026_01", "https://scdb.la.psu.edu/data/2026-release-01/",
        "Spaeth, Harold J., Lee Epstein, Michael J. Nelson, Andrew D. Martin, et al. "
        "2026. Supreme Court Database, Version 2026 Release 01. Justice Centered Data, "
        "organized by issue/legal provision (including split votes).",
    ),
    LEGACY_FILE: Release(
        "SCDB_Legacy_07", "https://scdb.la.psu.edu/data/scdb-legacy-07/",
        "Spaeth, Harold J., Lee Epstein, Michael J. Nelson, Andrew D. Martin, et al. "
        "2021. Supreme Court Database, Version SCDB Legacy 07. "
        "Justice Centered Data, organized by Supreme Court citation.",
    ),
}
REQUIRED = set(
    "caseId docketId caseIssuesId voteId caseName dateDecision usCite docket "
    "justice justiceName issue vote majority".split()
)


def load_raw(db, data, source_id, *, legacy):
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
        # Keep release-specific columns when adding a second file to an existing database.
        stored = {row[1] for row in db.execute("PRAGMA table_info(scdb_raw)")}
        for col in header:
            if col not in stored:
                db.execute(f'ALTER TABLE scdb_raw ADD COLUMN "{col}" TEXT')
        placeholders = ", ".join("?" for col in header)
        vote_id_position = header.index("voteId")
        missing_codes = {"", "-99", "NULL", "NA"}

        def rows():
            for row in reader:
                if not row:
                    continue
                if len(row) != len(header):
                    raise ValueError(f"Wrong number of columns at CSV line {reader.line_num}")
                if legacy and row[vote_id_position].strip().upper() in missing_codes:
                    record = dict(zip(header, row))
                    if (record["caseId"].strip().upper() in missing_codes
                            or any(record[k].strip().upper() not in missing_codes
                                   for k in ("justice", "vote"))):
                        raise ValueError(f"Unidentified vote at CSV line {reader.line_num}")
                    db.execute("""
                        INSERT INTO scdb_case_only_raw(source_id, source_case_id, record_json)
                        VALUES (?, ?, ?)""", (source_id, record["caseId"], json.dumps(record)))
                    continue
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


def load_cases(db, source_id, source_url):
    # Reconcile existing hand-entered cases only on exact source facts.
    # The set is fixed before insertion so two SCDB cases never coalesce.
    existing = {}
    for row in db.execute("""
        SELECT id, decision_date, reporter_citation, docket_number FROM cases
        WHERE id NOT IN (SELECT case_id FROM case_sources)
    """):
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
        WHERE r.source_id = ?
        UNION ALL
        SELECT p.source_case_id, json_extract(p.record_json, '$.caseName'),
               json_extract(p.record_json, '$.dateDecision'), json_extract(p.record_json, '$.usCite'),
               json_extract(p.record_json, '$.docket')
        FROM scdb_case_only_raw p WHERE p.source_id = ?
          AND p.source_case_id NOT IN (SELECT caseId FROM scdb_raw WHERE source_id = ?)
        ORDER BY 1""", (source_id,) * 4)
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
                VALUES (?, ?, ?, ?, ?)""", (name, day, cite or None, docket or None, source_url)).lastrowid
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
    raw, vote_cases = db.execute("""
        SELECT count(*), count(DISTINCT caseId) FROM scdb_raw WHERE source_id = ?
    """, (source_id,)).fetchone()
    case_only = db.execute("""
        SELECT count(*) FROM scdb_case_only_raw WHERE source_id = ?
    """, (source_id,)).fetchone()[0]
    distinct_cases = db.execute("""
        SELECT count(*) FROM (
            SELECT caseId FROM scdb_raw WHERE source_id = ?
            UNION SELECT source_case_id FROM scdb_case_only_raw WHERE source_id = ?
        )""", (source_id, source_id)).fetchone()[0]
    votes, justices, linked_cases = db.execute("""
        SELECT count(*), count(DISTINCT justice_id), count(DISTINCT case_id)
        FROM votes WHERE source_id = ?""", (source_id,)).fetchone()
    cases = db.execute("SELECT count(*) FROM case_sources WHERE source_id = ?", (source_id,)).fetchone()[0]
    if not distinct_cases or votes != raw or cases != distinct_cases or linked_cases != vote_cases:
        raise ValueError("Case or vote counts do not match the raw CSV")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("A database relationship failed its foreign-key check")
    return cases, votes, justices, case_only


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=DATA / "raw" / "scdb" / MODERN_FILE,
                        help="SCDB 2026-01 vote CSV (default) or Legacy 07 justice-centered citation CSV")
    parser.add_argument("--db", type=Path, default=DATA / "atlas.sqlite3")
    args = parser.parse_args()
    file_name = args.csv.name
    release = RELEASES.get(file_name)
    if release is None:
        raise ValueError(f"Expected one of these SCDB files: {', '.join(RELEASES)}")
    data = args.csv.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    schema = (SCRIPTS / "scdb_schema.sql").read_text(encoding="utf-8")
    args.db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(args.db, timeout=60)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript("BEGIN IMMEDIATE;\n" + schema)
        prior = db.execute("SELECT source_id, sha256 FROM sources WHERE release_id = ? AND file_name = ?",
                           (release.release_id, file_name)).fetchone()
        if prior:
            source_id, prior_hash = prior
            if prior_hash != digest:
                raise ValueError("The CSV differs from the file already imported for this release")
        else:
            source_id = db.execute("""
                INSERT INTO sources(citation, url, release_id, file_name, sha256) VALUES (?, ?, ?, ?, ?)
                """, (release.citation, release.url, release.release_id, file_name, digest)).lastrowid
            load_raw(db, data, source_id, legacy=(file_name == LEGACY_FILE))
            load_cases(db, source_id, release.url)
            load_votes(db, source_id)
        cases, votes, justices, case_only = verify(db, source_id)
    print(f"{release.release_id} — {'Already imported' if prior else 'Imported'} and verified: "
          f"{cases:,} cases, {votes:,} vote records, {justices:,} identified justices.")
    print(f"Database: {args.db.resolve()}\nSource SHA-256: {digest}")
    if case_only:
        print(f"Preserved {case_only:,} source records with no individual vote.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, csv.Error, sqlite3.Error) as exc:
        sys.exit(f"Import failed: {exc}")
