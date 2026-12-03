"""Import the complete research snapshot in one SQLite transaction. Default: build a separate copy."""
import argparse
import os
import re
import sqlite3
import sys
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from apply_citation_reviews import apply_reviews
from check_research_matches import prepare_matches
from pilot_case_matches import PROJECT, TABLES, uri

KEYS = {
    "sources": ("source_key",), "nominations": ("nomination_id",),
    "official_opinions": ("granule_id",), "briefs": ("brief_key",), "arguments": ("session_id",),
    "opinions": ("opinion_id",), "brief_signers": ("brief_signer_key",), "argument_turns": ("turn_id",),
    "opinion_text": ("opinion_id", "part_number"), "case_citations": ("edge_id",),
    "case_matches": ("source_key", "source_record_id"),
}
PARENTS = {
    "brief_signers": (("brief_key", "briefs"),), "argument_turns": (("session_id", "arguments"),),
    "opinion_text": (("opinion_id", "opinions"),),
    "case_citations": (("citing_opinion_id", "opinions"), ("cited_opinion_id", "opinions")),
}
CASE_TABLES = {table for table, _, _ in TABLES.values()}
PAIR_LOCATOR = "research_precedent_evidence"

# Counts verified when the seven research archives were staged in December 2026.
HANDOFF_COUNTS = {
    "sources": 8, "nominations": 165, "official_opinions": 30_851, "briefs": 20_523,
    "arguments": 7_817, "opinions": 521_825, "brief_signers": 78_501, "argument_turns": 1_700_789,
    "opinion_text": 529_873, "case_citations": 513_969, "case_matches": 558_727,
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def scalar(db, sql, args=()):
    return db.execute(sql, args).fetchone()[0]


def integrity(db):
    require(scalar(db, "PRAGMA main.integrity_check") == "ok", "SQLite integrity check failed")
    require(db.execute("PRAGMA main.foreign_key_check").fetchone() is None, "Foreign key check failed")


def snapshot(db, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        path = Path(tmp) / "atlas.sqlite3"
        with closing(sqlite3.connect(path)) as backup:
            db.backup(backup)
            require(scalar(backup, "PRAGMA quick_check") == "ok", "Atlas backup verification failed")
        os.link(path, destination)  # Never replace an existing file.
    print(f"Verified backup: {destination}", flush=True)


def stage_columns(db, table):
    info = list(db.execute(f"PRAGMA stage.table_info({table})"))
    cols = [r["name"] for r in info]
    keys = tuple(r["name"] for r in sorted((r for r in info if r["pk"]), key=lambda r: r["pk"]))
    require(keys == KEYS[table] and "source_key" in cols and
            all(re.fullmatch(r"[a-z][a-z0-9_]*", c) for c in cols), f"Unexpected staging schema for {table}")
    return cols


def copy_table(db, table, cols):
    keys = KEYS[table]
    defs = [f'"{col}" TEXT NOT NULL' for col in cols]
    extra = []
    join = ""
    if table in CASE_TABLES:
        defs.extend(("atlas_case_id INTEGER REFERENCES cases(id)", "atlas_match_status TEXT NOT NULL",
                     "candidate_case_ids TEXT NOT NULL", "CHECK ((atlas_match_status='Matched')=(atlas_case_id IS NOT NULL))"))
        extra = ["e.case_id", "e.status", "e.candidates"]
        join = f" LEFT JOIN temp.expected_matches e ON e.kind='{table}' AND e.record_id=s.{keys[0]}"
    if table == "nominations":
        defs.extend(("atlas_nom_source INTEGER", "atlas_nom_row INTEGER",
                     "UNIQUE(atlas_nom_source,atlas_nom_row)",
                     "FOREIGN KEY(atlas_nom_source,atlas_nom_row) REFERENCES senate_nominations(source_id,source_row)"))
        extra = ["n.atlas_source", "n.atlas_row"]
        join = " LEFT JOIN temp.research_pilot_nomination_links n ON n.nomination=s.nomination_id"
    defs.append("PRIMARY KEY("+",".join(keys)+")")
    if table != "sources":
        defs.append("FOREIGN KEY(source_key) REFERENCES research_sources(source_key)")
    for child, parent in PARENTS.get(table, ()):
        defs.append(f"FOREIGN KEY({child}) REFERENCES research_{parent}({KEYS[parent][0]})")
    db.execute(f"CREATE TABLE research_{table} (" + ",".join(defs) + ")")
    select = [f's."{col}"' for col in cols] + extra
    db.execute(f"INSERT INTO research_{table} SELECT " + ",".join(select) + f" FROM stage.{table} s" + join)
    if table in CASE_TABLES:
        db.execute(f"CREATE INDEX research_{table}_by_case ON research_{table}(atlas_case_id) WHERE atlas_case_id IS NOT NULL")
    for child, _ in PARENTS.get(table, ()):
        if child != keys[0]:
            db.execute(f"CREATE INDEX research_{table}_by_{child} ON research_{table}({child})")


def add_navigation(db):
    db.execute("""CREATE TABLE research_source_ids(source_key TEXT PRIMARY KEY REFERENCES research_sources,
                 source_id INTEGER NOT NULL UNIQUE REFERENCES sources)""")
    for key, cite, url in db.execute("SELECT source_key,suggested_citation,source_url FROM research_sources"):
        cur = db.execute("INSERT INTO sources(citation,url,release_id,file_name) VALUES (?,?,?,?)",
                         (cite, url, "research:"+key, "scotus-research.staging.sqlite3"))
        db.execute("INSERT INTO research_source_ids VALUES (?,?)", (key, cur.lastrowid))
    union = [f"""SELECT '{t}' AS record_table,r.{KEYS[t][0]} AS record_id,
            r.source_key,src.source_id,r.atlas_match_status,r.atlas_case_id,r.candidate_case_ids
            FROM research_{t} r JOIN research_source_ids src USING(source_key)""" for t in sorted(CASE_TABLES)]
    db.execute("CREATE VIEW research_case_links AS " + " UNION ALL ".join(union))
    db.execute("""CREATE VIEW research_precedent_evidence AS
        SELECT a.atlas_case_id AS citing_case_id,b.atlas_case_id AS cited_case_id,src.source_id,e.edge_id,
            e.citing_opinion_id,e.cited_opinion_id,e.relationship,e.depth
        FROM research_case_citations e JOIN research_opinions a ON a.opinion_id=e.citing_opinion_id
        JOIN research_opinions b ON b.opinion_id=e.cited_opinion_id JOIN research_source_ids src ON src.source_key=e.source_key
        WHERE e.relationship='cites' AND a.atlas_case_id<>b.atlas_case_id""")
    db.execute("""CREATE VIEW research_precedents AS SELECT citing_case_id,cited_case_id,source_id,
        count(*) AS opinion_edges FROM research_precedent_evidence GROUP BY citing_case_id,cited_case_id,source_id""")
    db.execute("""INSERT INTO case_citations(citing_case_id,cited_case_id,source_id,locator)
        SELECT citing_case_id,cited_case_id,source_id,? FROM research_precedents""", (PAIR_LOCATOR,))


def apply_gap_matches(db, existing):
    db.execute("""CREATE TABLE IF NOT EXISTS research_match_evidence(
        kind TEXT NOT NULL, record_id TEXT NOT NULL, case_id INTEGER NOT NULL REFERENCES cases(id),
        scdb_source_id INTEGER NOT NULL, scdb_case_id TEXT NOT NULL, scdb_docket_id TEXT NOT NULL,
        prior_status TEXT NOT NULL, prior_candidates TEXT NOT NULL, method TEXT NOT NULL, evidence TEXT NOT NULL,
        PRIMARY KEY(kind,record_id),
        FOREIGN KEY(scdb_source_id,scdb_case_id) REFERENCES case_sources(source_id,source_case_id)
    ) WITHOUT ROWID""")
    db.execute("INSERT INTO research_match_evidence SELECT * FROM temp.verified_gaps WHERE true ON CONFLICT(kind,record_id) DO NOTHING")
    for left,right in (("temp.verified_gaps","research_match_evidence"),("research_match_evidence","temp.verified_gaps")):
        require(not db.execute(f"SELECT * FROM {left} EXCEPT SELECT * FROM {right} LIMIT 1").fetchone(),
                "Persisted matching evidence differs from the source rows")
    if not existing:
        return
    changed_opinions = 0
    for table in sorted(CASE_TABLES):
        key = KEYS[table][0]
        # Only promote the exact prior state. The full validator checks every row afterwards.
        changed = db.execute(f"""UPDATE research_{table} AS r SET atlas_case_id=g.case_id,
            atlas_match_status='Matched',candidate_case_ids=cast(g.case_id AS TEXT) FROM temp.verified_gaps g
            WHERE g.kind=? AND g.record_id=r.{key} AND r.atlas_case_id IS NULL
            AND r.atlas_match_status=g.prior_status AND r.candidate_case_ids=g.prior_candidates""", (table,)).rowcount
        if table == "opinions":
            changed_opinions = changed
        if changed:
            print(f"New links in {table}: {changed:,}", flush=True)
    if changed_opinions:
        db.execute("""INSERT INTO case_citations(citing_case_id,cited_case_id,source_id,locator)
            SELECT DISTINCT e.citing_case_id,e.cited_case_id,e.source_id,? FROM research_precedent_evidence e
            WHERE EXISTS (SELECT 1 FROM temp.verified_gaps g WHERE g.kind='opinions'
                       AND g.record_id IN (e.citing_opinion_id,e.cited_opinion_id))
            ON CONFLICT(citing_case_id,cited_case_id,source_id,locator,opinion_role) DO NOTHING""", (PAIR_LOCATOR,))


def validate(db, schemas, existing):
    for table, cols in schemas.items():
        actual = scalar(db, f"SELECT count(*) FROM research_{table}")
        require(actual == scalar(db, f"SELECT count(*) FROM stage.{table}"), f"{table}: different row counts")
        if existing:
            join = " AND ".join(f's."{k}"=r."{k}"' for k in KEYS[table])
            diff = " OR ".join(f's."{c}" IS NOT r."{c}"' for c in cols)
            require(not db.execute(f"""SELECT 1 FROM stage.{table} s LEFT JOIN research_{table} r ON {join}
                    WHERE r.{KEYS[table][0]} IS NULL OR {diff} LIMIT 1""").fetchone(),
                    f"{table}: the installed and staged snapshots differ")
    for table in CASE_TABLES:
        key = KEYS[table][0]
        require(not db.execute(f"""SELECT 1 FROM research_{table} r LEFT JOIN temp.expected_matches e
            ON e.kind=? AND e.record_id=r.{key} WHERE e.record_id IS NULL OR r.atlas_case_id IS NOT e.case_id
            OR r.atlas_match_status<>e.status OR r.candidate_case_ids<>e.candidates LIMIT 1""", (table,)).fetchone(),
                f"{table}: case assignments differ")
    require(not db.execute("""SELECT 1 FROM research_nominations r LEFT JOIN temp.research_pilot_nomination_links n
        ON n.nomination=r.nomination_id WHERE r.atlas_nom_source IS NOT n.atlas_source OR r.atlas_nom_row IS NOT n.atlas_row
        LIMIT 1""").fetchone(), "Nomination links differ")
    require(not db.execute("""SELECT 1 FROM research_sources r LEFT JOIN research_source_ids b USING(source_key)
            LEFT JOIN sources s USING(source_id) WHERE s.citation IS NOT r.suggested_citation
            OR s.url IS NOT r.source_url LIMIT 1""").fetchone(), "Source provenance differs")
    pair_cols = "citing_case_id,cited_case_id,source_id"
    derived = f"SELECT {pair_cols} FROM research_precedents"
    stored = f"SELECT {pair_cols} FROM case_citations WHERE locator=? AND opinion_role=''"
    for query in (derived+" EXCEPT "+stored, stored+" EXCEPT "+derived):
        require(not db.execute(query+" LIMIT 1", (PAIR_LOCATOR,)).fetchone(), "Case citation groups differ")
    integrity(db)
    return dict(db.execute("SELECT atlas_match_status,count(*) FROM research_case_links GROUP BY atlas_match_status"))


def merge(path, stage, backup=None, check_handoff=False):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=rw", uri=True, timeout=60, isolation_level=None)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        # Lock Atlas before the backup, while a separate read-only connection can still read its committed state.
        db.execute("BEGIN IMMEDIATE")
        db.execute("ATTACH DATABASE ? AS stage", (uri(stage),))
        require(scalar(db, "SELECT schema_version FROM stage._atlas_research_stage") == 1, "Unknown staging version")
        schemas = {t: stage_columns(db, t) for t in KEYS}
        if check_handoff:
            for table, expected in HANDOFF_COUNTS.items():
                actual = scalar(db, f"SELECT count(*) FROM stage.{table}")
                require(actual == expected, f"{table}: expected {expected:,} staged rows, found {actual:,}")
            print("Verified record totals for all seven staged archives.", flush=True)
        existing = bool(scalar(db, "SELECT count(*) FROM main.sqlite_schema WHERE name='research_source_ids'"))
        before = tuple(scalar(db, f"SELECT count(*) FROM {t}") for t in ("cases","votes","senate_nominations"))
        print("Checking case and nomination matches...", flush=True)
        prepare_matches(db)
        first_gap_pass = not scalar(db, "SELECT count(*) FROM main.sqlite_schema WHERE name='research_match_evidence'")
        if backup and (not existing or first_gap_pass):
            with closing(sqlite3.connect(uri(path), uri=True)) as reader:
                snapshot(reader, backup)
        if not existing:
            for table, cols in schemas.items():
                print(f"Importing {table}...", flush=True)
                copy_table(db, table, cols)
            add_navigation(db)
        apply_gap_matches(db, existing)
        if check_handoff:
            apply_reviews(db)
        print("Verifying records, case links, citation pairs and SQLite integrity...", flush=True)
        counts = validate(db, schemas, existing)
        require(before == tuple(scalar(db, f"SELECT count(*) FROM {t}") for t in ("cases","votes","senate_nominations")),
                "Canonical case, vote or nomination totals changed")
        pairs, edges = db.execute("SELECT count(*),coalesce(sum(opinion_edges),0) FROM research_precedents").fetchone()
        noms = scalar(db, "SELECT count(*) FROM research_nominations WHERE atlas_nom_source IS NOT NULL")
        db.execute("COMMIT")
        print(f"{'Already installed and verified' if existing else 'Research merge verified'}: "
              f"{counts.get('Matched',0):,} case links; {sum(counts.values())-counts.get('Matched',0):,} unlinked records; "
              f"{noms:,} existing nominations; {edges:,} opinion edges across {pairs:,} directed case pairs.", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--atlas", type=Path, default=PROJECT/"data/atlas.sqlite3")
    ap.add_argument("--staging", type=Path, default=Path.home()/"scotus-research/scotus-research.staging.sqlite3")
    ap.add_argument("--check-handoff", action="store_true", help="Require the audited totals for the seven December 2026 ZIPs")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--apply", action="store_true", help="Back up and merge into the existing Atlas database")
    group.add_argument("--output", type=Path, help="Build a separate database at a new path")
    args = ap.parse_args()
    atlas, stage = args.atlas.resolve(), args.staging.resolve()
    require(atlas.is_file() and stage.is_file() and not atlas.samefile(stage), "Provide two distinct existing input databases")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    if args.apply:
        merge(atlas, stage, atlas.parent/"backups"/f"atlas-before-research-{stamp}.sqlite3", args.check_handoff)
        print(f"Atlas: {atlas}")
    else:
        output = (args.output or atlas.parent/"builds"/f"atlas-research-{stamp}.sqlite3").resolve()
        require(not output.exists(), f"Output already exists: {output}")
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
            candidate = Path(tmp)/"candidate.sqlite3"
            with closing(sqlite3.connect(uri(atlas), uri=True)) as source, closing(sqlite3.connect(candidate)) as dest:
                source.backup(dest)
                dest.execute("PRAGMA journal_mode=DELETE")
            merge(candidate, stage, check_handoff=args.check_handoff)
            os.link(candidate, output)
        print(f"Completed copy: {output}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, sqlite3.Error) as e:
        sys.exit(f"Research merge stopped: {e}")
