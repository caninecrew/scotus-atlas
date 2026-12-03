"""Import checked accounts of the dispute and decision, then export per-term website data."""
import argparse
from collections import defaultdict
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit


TABLE = "case_explanations"
SCHEMA = """CREATE TABLE IF NOT EXISTS case_explanations (
    case_id INTEGER PRIMARY KEY REFERENCES cases(id),
    atlas_id TEXT NOT NULL UNIQUE,
    evidence_json TEXT NOT NULL
)"""
IDENTITIES = """SELECT cs.source_case_id, c.id, c.reporter_citation, c.decision_date,
                       c.case_name, c.docket_number
                FROM cases c JOIN case_sources cs ON cs.case_id=c.id
                JOIN sources s ON s.source_id=cs.source_id WHERE s.release_id LIKE 'SCDB%'"""


def load_rows(path):
    seen = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        key = row["case_id"]
        if not re.fullmatch(r"\d{4}-\d+", key) or key in seen:
            raise ValueError(f"Duplicate or invalid case ID {key}")
        for field in ("case_name", "decision_date", "background", "result"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f"Missing {field} for {key}")
        if not row.get("sources"):
            raise ValueError(f"Missing source for {key}")
        for source in row["sources"]:
            address = urlsplit(source["url"])
            if address.scheme != "https" or not address.hostname or not source.get("locator"):
                raise ValueError(f"Missing source URL or locator for {key}")
        seen.add(key)
        yield row


def import_rows(db, rows):
    identities = {}
    for key, *record in db.execute(IDENTITIES):
        if key in identities:
            raise ValueError(f"Ambiguous Atlas identity {key}")
        identities[key] = record
    db.execute(SCHEMA)
    for row in rows:
        key = row["case_id"]
        expected = [row.get("citation") or "", row["decision_date"], row["case_name"], row.get("docket") or ""]
        record = identities.get(key)
        if not record or [v or "" for v in record[1:]] != expected:
            raise ValueError(f"The catalog identity differs for {key}")
        body = json.dumps(row, ensure_ascii=False, sort_keys=True)
        previous = db.execute("SELECT evidence_json FROM case_explanations WHERE case_id=?", (record[0],)).fetchone()
        if previous and json.loads(previous[0]) != row:
            raise ValueError(f"{key} already has a different checked summary. Compare both sources before updating it.")
        db.execute("INSERT OR IGNORE INTO case_explanations VALUES (?,?,?)", (record[0],key,body))
    if db.execute("PRAGMA foreign_key_check(case_explanations)").fetchone():
        raise ValueError("Case summary foreign key check failed")


def public(row):
    return {"background":row["background"], "result":row["result"],
            "sources":[{"url":s["url"], "locator":s["locator"]} for s in row["sources"]]}


def export(db, directory):
    terms = defaultdict(dict)
    for key, payload in db.execute("SELECT atlas_id, evidence_json FROM case_explanations ORDER BY atlas_id"):
        row = json.loads(payload)
        if row["case_id"] != key:
            raise ValueError(f"Stored identity differs for {key}")
        terms[key[:4]][key] = public(row)
    directory.mkdir(parents=True, exist_ok=True)
    for name, values in [*terms.items(), ("terms", sorted(terms))]:
        output = directory / (name + ".json")
        scratch = output.with_suffix(".tmp")
        scratch.write_text(json.dumps(values, ensure_ascii=False, separators=(",",":"))+"\n",encoding="utf-8")
        os.replace(scratch, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    rows = list(load_rows(args.evidence))
    if not rows:
        raise ValueError("No checked briefs found")
    with closing(sqlite3.connect(args.db.resolve().as_uri()+"?mode=rw",uri=True,timeout=30)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            db.execute("BEGIN IMMEDIATE")
            import_rows(db, rows)
            export(db, args.out)
    print(f"Checked and imported {len(rows):,} case explanations.")


if __name__ == "__main__":
    main()
