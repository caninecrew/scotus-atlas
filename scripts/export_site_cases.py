"""Build the public case catalog from a read-only Atlas database."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]


def publisher_url(value, domain):
    if value:
        url = urlsplit(value)
        if url.scheme == "https" and url.hostname in {domain, "www." + domain}:
            return value
    return None


def read_catalog(db):
    official = defaultdict(list)
    for case_id, granule, citation, record, pdf in db.execute("""
        SELECT atlas_case_id, granule_id, reporter_citation, record_url, pdf_url
        FROM research_official_opinions
        WHERE atlas_match_status = 'Matched' AND atlas_case_id IS NOT NULL
        ORDER BY atlas_case_id, granule_id
    """):
        official[case_id].append({
            "id": granule, "cite": citation,
            "record": publisher_url(record, "govinfo.gov"),
            "pdf": publisher_url(pdf, "govinfo.gov")
        })

    sources = {}
    cases = []
    terms = defaultdict(dict)
    seen = set()
    for row in db.execute("""
        SELECT c.id, cs.source_case_id, c.case_name, c.decision_date,
               c.docket_number, c.reporter_citation,
               s.release_id, s.citation, s.url
        FROM cases AS c
        JOIN case_sources AS cs ON cs.case_id = c.id
        JOIN sources AS s ON s.source_id = cs.source_id
        WHERE s.release_id LIKE 'SCDB%'
        ORDER BY c.decision_date DESC, cs.source_case_id
    """):
        case_id, scdb, name, date, docket, citation, release, credit, url = row
        if not scdb or not re.fullmatch(r"[0-9]{4}-[0-9]+", scdb):
            raise ValueError(f"Invalid SCDB identifier for Atlas case {case_id}")
        term = scdb[:4]
        if case_id in seen or scdb in terms[term]:
            raise ValueError(f"Multiple SCDB identities for case {case_id} / {scdb}")
        seen.add(case_id)
        if not credit:
            raise ValueError(f"Missing source citation for {release}")
        sources[release] = {"credit": credit, "url": publisher_url(url, "scdb.la.psu.edu")}
        opinions = official.get(case_id, [])
        citations = list(dict.fromkeys(x for x in [citation, *(o["cite"] for o in opinions)] if x))
        cases.append([scdb, name, date, docket, citations])
        terms[term][scdb] = {
            "name": name, "date": date, "docket": docket, "citation": citation,
            "release": release, "official": opinions
        }
    total = db.execute("SELECT count(*) FROM cases").fetchone()[0]
    if len(cases) != total or not total:
        raise ValueError(f"Catalog has {len(cases):,} identifiable cases for {total:,} Atlas rows")
    return cases, terms, sources


def write_json(path, value):
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, separators=(",", ":"))
        stream.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=ROOT / "data/atlas.sqlite3")
    parser.add_argument("--out", type=Path, default=ROOT / "docs/catalog/data")
    args = parser.parse_args()
    db = sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        db.execute("BEGIN")
        cases, terms, sources = read_catalog(db)
    finally:
        db.close()

    args.out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.out) as temporary:
        stage = Path(temporary)
        for term, records in terms.items():
            used = sorted({r["release"] for r in records.values()})
            write_json(stage / f"{term}.json", {
                "sources": {key: sources[key] for key in used}, "cases": records,
            })
        write_json(stage / "index.json", cases)
        for term in sorted(terms):
            (stage / f"{term}.json").replace(args.out / f"{term}.json")
        (stage / "index.json").replace(args.out / "index.json")
        for old_term in args.out.glob("[0-9][0-9][0-9][0-9].json"):
            if old_term.stem not in terms:
                old_term.unlink()
    print(f"Exported {len(cases):,} cases in {len(terms)} terms to {args.out}")


if __name__ == "__main__":
    main()
