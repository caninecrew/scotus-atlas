"""Read-only health check for the two SCDB releases imported into SCOTUS Atlas."""

import argparse
import csv
import hashlib
import io
import json
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from datetime import datetime
from pathlib import Path

from import_scdb import DATA, LEGACY_FILE, MODERN_FILE, RELEASES


# Distinct cases, rows carrying a vote ID, and case-only rows in each release.
EXPECTED = {MODERN_FILE: (9409, 126237, 0), LEGACY_FILE: (19886, 172188, 25)}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def open_archive(root, name, digest):
    candidates = sorted(root.rglob(name))
    check(candidates, f"missing archived {name} under {root}")
    for path in candidates:
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() == digest:
            for encoding in ("utf-8-sig", "cp1252", "latin-1"):
                try:
                    data.decode(encoding)
                except UnicodeDecodeError:
                    continue
                return io.TextIOWrapper(io.BytesIO(data), encoding=encoding, newline="")
    raise ValueError(f"SHA-256 mismatch for {name}; none of the archived copies match the import")


def compare_csv(db, source_id, stream):
    reader = csv.reader(stream, strict=True)
    header = next(reader, [])
    stored = {col[1] for col in db.execute("PRAGMA table_info(scdb_raw)")}
    check(header and set(header) <= stored, "CSV header does not match the archive table")
    columns = ", ".join('"' + col.replace('"', '""') + '"' for col in header)
    query = f"SELECT {columns} FROM scdb_raw WHERE source_id = ? AND voteId = ?"
    case_i, vote_i = header.index("caseId"), header.index("voteId")
    metadata = [header.index(col) for col in ("caseName", "dateDecision", "usCite", "docket")]
    cases, votes, case_only = {}, set(), set()

    for row in reader:
        if not row:
            continue
        check(len(row) == len(header), f"malformed CSV record at line {reader.line_num}")
        case_id, vote_id = row[case_i], row[vote_i]
        if vote_id.strip().upper() in {"", "-99", "NA", "NULL"}:
            check(case_id not in case_only, f"duplicate case-only record {case_id}")
            case_only.add(case_id)
            record = db.execute("""
                SELECT record_json FROM scdb_case_only_raw WHERE source_id=? AND source_case_id=?
            """, (source_id, case_id)).fetchone()
            check(record and json.loads(record[0]) == dict(zip(header, row)),
                  f"case-only source row differs from the CSV at {case_id}")
        else:
            check(vote_id not in votes, f"duplicate CSV vote ID {vote_id}")
            votes.add(vote_id)
            record = db.execute(query, (source_id, vote_id)).fetchone()
            check(record == tuple(row), f"source row differs from the CSV at vote {vote_id}")
        # The importer uses the first docket/issue in vote-ID order for the case card.
        if case_id not in cases or vote_id < cases[case_id][0]:
            cases[case_id] = (vote_id, *(row[i] for i in metadata))
    return cases, len(votes), len(case_only)


def check_release(db, root, name):
    release = RELEASES[name]
    source = db.execute("""
        SELECT source_id, sha256, url, citation FROM sources WHERE release_id=? AND file_name=?
    """, (release.release_id, name)).fetchone()
    check(source, f"missing source entry for {name}")
    source_id, digest, url, citation = source
    check(url == release.url and citation == release.citation, "incorrect release URL or source citation")
    with open_archive(root, name, digest) as stream:
        cases, vote_count, case_only = compare_csv(db, source_id, stream)
    counts = (len(cases), vote_count, case_only)
    check(counts == EXPECTED[name], f"CSV totals {counts} differ from release totals {EXPECTED[name]}")

    for table, expected in (("case_sources", len(cases)), ("scdb_raw", vote_count),
                            ("votes", vote_count), ("scdb_case_only_raw", case_only)):
        actual = db.execute(f"SELECT count(*) FROM {table} WHERE source_id=?", (source_id,)).fetchone()[0]
        check(actual == expected, f"{table} has {actual:,} rows; expected {expected:,}")

    ids = set()
    unnamed = []
    records = db.execute("""
        SELECT s.source_case_id, c.id, c.case_name, c.decision_date, c.reporter_citation,
               c.docket_number, c.source_url
        FROM case_sources s JOIN cases c ON c.id=s.case_id WHERE s.source_id=?
    """, (source_id,))
    for key, local_id, title, date, cite, docket, case_url in records:
        original = cases.pop(key, None)
        check(original and local_id not in ids, f"unexpected or shared Atlas case ID for {key}")
        ids.add(local_id)
        _, csv_name, csv_date, csv_cite, csv_docket = original
        day = datetime.strptime(csv_date, "%m/%d/%Y").date().isoformat() if csv_date else None
        check((date, cite, docket) == (day, csv_cite or None, csv_docket or None),
              f"date, reporter citation or docket mismatch for {key}")
        # Some legacy cases have an empty title in the original CSV.
        if not csv_name.strip():
            unnamed.append(key)
        # Pre-existing, manually sourced case titles may use a different spelling.
        check(case_url != url or title == csv_name, f"case title mismatch for {key}")
    check(not cases, f"{len(cases)} CSV cases have no linked Atlas case")

    bad = db.execute("""
        SELECT r.voteId FROM scdb_raw r
        LEFT JOIN votes v ON (v.source_id,v.source_vote_id)=(r.source_id,r.voteId)
        LEFT JOIN case_sources c ON (c.source_id,c.case_id)=(v.source_id,v.case_id)
        LEFT JOIN justices j ON j.justice_id=v.justice_id
        WHERE r.source_id=? AND (v.source_vote_id IS NULL OR c.source_case_id IS NOT r.caseId
          OR j.scdb_justice_id IS NOT CASE WHEN cast(r.justice AS integer)>0 THEN r.justice END
          OR v.source_issue_id IS NOT r.caseIssuesId OR v.source_docket_id IS NOT r.docketId
          OR v.docket_number IS NOT nullif(r.docket,'') OR v.issue_code IS NOT nullif(r.issue,'')
          OR v.lineup_id IS NOT substr(r.voteId,1,length(r.voteId)-3)
          OR v.vote_code IS NOT nullif(r.vote,'') OR v.majority_code IS NOT nullif(r.majority,''))
        LIMIT 1
    """, (source_id,)).fetchone()
    if bad:
        raise ValueError(f"wrong vote, case, issue, lineup or justice link for {bad[0]}")
    print(f"PASS {release.release_id}: {len(ids):,} cases, {vote_count:,} vote records, "
          f"{case_only:,} case-only records; archived CSV and SHA-256 match.", flush=True)
    if unnamed:
        print(f"INFO {len(unnamed)} case names are blank in the source CSV "
              f"(example: {unnamed[0]}).", flush=True)
    return ids


def spot_check(db, release, source_case, name, day, majority, minority, member, side):
    rows = db.execute("""
        SELECT c.case_name, c.decision_date, v.lineup_id, j.scdb_name, v.majority_code
        FROM case_sources cs JOIN sources s USING(source_id) JOIN cases c ON c.id=cs.case_id
        JOIN votes v ON (v.source_id,v.case_id)=(cs.source_id,cs.case_id)
        JOIN justices j ON j.justice_id=v.justice_id
        WHERE s.release_id=? AND cs.source_case_id=?
    """, (release, source_case)).fetchall()
    check(rows and all(r[0].upper() == name.upper() and r[1] == day for r in rows),
          f"incorrect or missing case {name}")
    check(len({r[2] for r in rows}) == 1, f"{name} should have one voting lineup")
    tally = Counter(r[4] for r in rows if r[4] is not None)
    check(tally == {"2": majority, "1": minority} and any(r[3:] == (member, side) for r in rows),
          f"{name}: expected {majority}-{minority} and {member} on side {side}; got {dict(tally)}")
    print(f"PASS {name} ({day}): {majority}-{minority}, {member} in the "
          f"{'majority' if side == '2' else 'minority'}.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DATA / "atlas.sqlite3")
    parser.add_argument("--raw-dir", type=Path, help="CSV archive (default: raw/scdb alongside the database)")
    args = parser.parse_args()
    root = args.raw_dir or args.db.parent / "raw" / "scdb"
    print(f"Checking {args.db.resolve()} (read-only)", flush=True)
    with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        integrity = db.execute("PRAGMA integrity_check").fetchall()
        check(integrity == [("ok",)], f"SQLite integrity_check: {integrity[:3]}")
        broken = db.execute("PRAGMA foreign_key_check").fetchone()
        check(broken is None, f"broken foreign key: {broken}")
        print("PASS SQLite integrity and foreign keys.", flush=True)
        modern = check_release(db, root, MODERN_FILE)
        legacy = check_release(db, root, LEGACY_FILE)
        check(modern.isdisjoint(legacy), "the disjoint releases share an Atlas case ID")
        spot_check(db, RELEASES[MODERN_FILE].release_id, "2017-021", "Carpenter v. United States",
                   "2018-06-22", 5, 4, "JGRoberts", "2")
        spot_check(db, RELEASES[LEGACY_FILE].release_id, "1895-271", "Plessy v. Ferguson",
                   "1896-05-18", 7, 1, "JHarlan1", "1")
    print(f"HEALTH CHECK PASSED — {len(modern) + len(legacy):,} distinct SCDB cases.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, sqlite3.Error, csv.Error) as exc:
        sys.exit(f"HEALTH CHECK FAILED — {exc}")
