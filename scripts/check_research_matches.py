"""Print research matching coverage without modifying either SQLite database."""
import argparse
import json
import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from additional_case_matches import confirm_gaps
from pilot_case_matches import PROJECT, REVIEWED_MATCH_TYPES, TABLES, TARGETS, identify, title, uri, verify_nominations

CATEGORIES = ("Matched", "Multiple", "Review", "No candidate")
KINDS = {
    "opinions": "CourtListener opinions",
    "official_opinions": "GovInfo U.S. Reports",
    "briefs": "UC Merced briefs",
    "arguments": "Cornell arguments",
}


def citation(value):
    match = re.fullmatch(r"(\d+)\s*U\.?\s*S\.?\s+(\d+)", (value or "").strip(), re.I)
    return (match[1], match[2]) if match else None


def caption(value):
    # GovInfo titles sometimes append the reporter, parallel citation and year.
    return title(re.split(r",\s*\d+\s+U\.?\s*S\.?", value or "", maxsplit=1, flags=re.I)[0])


def indexes(db):
    idx = {k: defaultdict(set) for k in ("scdb", "cite", "name_date", "docket_id", "term_docket", "lexis_term", "hearing")}
    for r in db.execute("SELECT id,case_name,decision_date,reporter_citation FROM cases"):
        cid, name, date, cite = r
        name = caption(name)
        if citation(cite):
            idx["cite"][citation(cite)].add(cid)
        if name and date:
            idx["name_date"][name, date].add(cid)
    for scdb, cid in db.execute("SELECT source_case_id,case_id FROM case_sources JOIN sources USING(source_id) WHERE release_id LIKE 'SCDB%'"):
        idx["scdb"][scdb].add(cid)
    fields = ("docketId", "docket", "term", "lexisCite", "dateArgument", "dateRearg")
    def add(cid, docket_id, docket, term, lexis, argued, reargued):
        if docket_id:
            idx["docket_id"][docket_id].add(cid)
        if term and docket:
            idx["term_docket"][term, docket].add(cid)
        if lexis and term:
            idx["lexis_term"][lexis, term].add(cid)
        for date in (argued, reargued):
            if date and re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", date):
                m, d, y = date.split("/")
                idx["hearing"][docket_id, docket, term, f"{y}-{m.zfill(2)}-{d.zfill(2)}"].add(cid)
    for row in db.execute("SELECT DISTINCT cs.case_id," + ",".join("r."+f for f in fields) + """
        FROM scdb_raw r JOIN case_sources cs ON cs.source_id=r.source_id AND cs.source_case_id=r.caseId"""):
        add(*row)
    for cid, raw in db.execute("""SELECT case_id,record_json FROM scdb_case_only_raw JOIN case_sources
                                  USING(source_id,source_case_id)"""):
        data = json.loads(raw)
        add(cid, *(data.get(f) for f in fields))
    return idx


def classify(table, row, idx, anchors):
    candidates = set()
    scdb, docket_id = row["proposal_id"], row["proposal_docket"]
    proposed = idx["scdb"].get(scdb, set())
    staged_dockets = idx["docket_id"].get(docket_id, set())
    candidates.update(proposed, staged_dockets)
    strong = set()
    if table == "briefs":
        strong = idx["lexis_term"].get((row["lexis_cite"], row["court_term"]), set())
        candidates.update(strong)
    elif table == "arguments":
        candidates.update(idx["docket_id"].get(row["scdb_docket_id"], ()),
                          idx["term_docket"].get((row["term"], row["docket_number"]), ()),
                          idx["cite"].get(citation(row["reporter_citation"]), ()))
        strong = idx["hearing"].get((row["scdb_docket_id"], row["docket_number"], row["term"], row["argument_date"]), set())
        candidates.update(strong)
    else:
        date = row["decision_date"] if table == "opinions" else row["decision_date_source"]
        cite = citation(row["reporter_citation"])
        name = caption(row["case_name"])
        cited = idx["cite"].get(cite, set())
        same_name_date = idx["name_date"].get((name, date), set())
        candidates.update(cited, same_name_date)
        strong = cited & same_name_date
        anchor = anchors.get(scdb)
        if anchor:
            cid, target = anchor
            if (cite == citation(target.cite) and name == caption(target.name)
                    and (date == target.date or (table == "official_opinions" and target.scdb == "2017-021"
                         and row["granule_id"] == target.granule and date == "2017-01-01"))):
                strong = strong | {cid}
        if table == "official_opinions":
            candidates.update(idx["docket_id"].get(row["scdb_docket_id"], ()))
    if len(candidates) > 1:
        return "Multiple", None, candidates
    if not candidates:
        return "No candidate", None, candidates
    cid = next(iter(candidates))
    if (cid not in strong or row["proposal_status"] not in REVIEWED_MATCH_TYPES or row["prior_atlas"]
            or proposed != {cid} or (docket_id and staged_dockets != {cid})):
        return "Review", None, candidates
    if table == "official_opinions" and row["scdb_docket_id"] and idx["docket_id"].get(row["scdb_docket_id"]) != {cid}:
        return "Review", None, candidates
    return "Matched", cid, candidates


def match_records(db, source, table, lookup, pk, idx, anchors):
    sql = f"""SELECT r.*,m.scdb_case_id AS proposal_id,m.scdb_docket_id AS proposal_docket,
        m.match_status AS proposal_status,m.atlas_case_id AS prior_atlas
        FROM stage.{table} r LEFT JOIN stage.case_matches m
        ON m.source_key=r.source_key AND m.source_record_id=r.{lookup}"""
    for row in db.execute(sql):
        result = classify(table, row, idx, anchors) if row["source_key"] == source else ("Review", None, set())
        yield row[pk], *result


def prepare_matches(db):
    db.execute("CREATE TEMP TABLE research_pilot_cases(id,scdb,name,docket,date,cite,url)")
    db.execute("""CREATE TEMP TABLE research_pilot_nomination_links(
        nomination PRIMARY KEY,source,locator,atlas_source,atlas_row,UNIQUE(atlas_source,atlas_row))""")
    db.execute("CREATE TEMP TABLE research_pilot_review(source,record_id,scdb,reason)")
    anchors = {t.scdb: (identify(db, t), t) for t in TARGETS}
    idx = indexes(db)
    db.execute("""CREATE TEMP TABLE expected_matches(
        kind TEXT,record_id TEXT,status TEXT,case_id INTEGER,candidates TEXT,
        PRIMARY KEY(kind,record_id)) WITHOUT ROWID""")
    for source, (table, lookup, key) in TABLES.items():
        rows = match_records(db, source, table, lookup, key, idx, anchors)
        db.executemany("INSERT INTO expected_matches VALUES (?,?,?,?,?)",
                       ((table, record, status, case_id, ",".join(map(str, sorted(candidates))))
                        for record, status, case_id, candidates in rows))
    confirm_gaps(db)
    verify_nominations(db)


def report(atlas, stage):
    with closing(sqlite3.connect(uri(atlas), uri=True)) as db:
        db.execute("ATTACH DATABASE ? AS stage", (uri(stage),))
        if db.execute("SELECT schema_version FROM stage._atlas_research_stage").fetchall() != [(1,)]:
            raise ValueError("Unknown research staging version")
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        print("Reading Atlas and staging in read-only mode. Building case indexes...", flush=True)
        prepare_matches(db)
        print(f"{'Source':<25} {'Total':>10}" + "".join(f"{c:>15}" for c in CATEGORIES), flush=True)
        for table,label in KINDS.items():
            counts = dict(db.execute("SELECT status,count(*) FROM expected_matches WHERE kind=? GROUP BY status", (table,)))
            print(f"{label:<25} {sum(counts.values()):>10,}" +
                  "".join(f"{counts.get(c,0):>15,}" for c in CATEGORIES), flush=True)
        matched = db.execute("SELECT count(*) FROM temp.research_pilot_nomination_links").fetchone()[0]
        review = db.execute("SELECT count(*) FROM temp.research_pilot_review").fetchone()[0]
        print(f"Senate nominations: {matched:,} link to existing nominations; {review:,} require review.")
        both,same,unresolved = db.execute("""SELECT
            count(CASE WHEN a.case_id<>b.case_id THEN 1 END),
            count(CASE WHEN a.case_id=b.case_id THEN 1 END),
            count(CASE WHEN a.case_id IS NULL OR b.case_id IS NULL THEN 1 END)
            FROM stage.case_citations e LEFT JOIN expected_matches a ON a.kind='opinions' AND a.record_id=e.citing_opinion_id
            LEFT JOIN expected_matches b ON b.kind='opinions' AND b.record_id=e.cited_opinion_id""").fetchone()
        print(f"Citation edges: {both:,} link two distinct matched cases; {same:,} within one case; "
              f"{unresolved:,} with one or both ends unresolved.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", type=Path, default=PROJECT / "data/atlas.sqlite3")
    parser.add_argument("--staging", type=Path, default=Path.home() / "scotus-research/scotus-research.staging.sqlite3")
    args = parser.parse_args()
    report(args.atlas, args.staging)
