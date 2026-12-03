"""Verify the Brown and Carpenter staging links on a fresh SQLite backup of Atlas."""
import argparse
import json
import os
import re
import sqlite3
import sys
import tempfile
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Anchor:
    name: str
    scdb: str
    docket: str
    date: str
    cite: str
    url: str

    @property
    def granule(self):
        volume, _, page = self.cite.split()
        return f"USREPORTS-{volume}-{page}"


TARGETS = (
    Anchor("Brown v. Board of Education", "1953-069", "1", "1954-05-17", "347 U.S. 483",
           "https://www.govinfo.gov/app/details/USREPORTS-347/USREPORTS-347-483"),
    Anchor("Carpenter v. United States", "2017-021", "16-402", "2018-06-22", "585 U.S. 296",
           "https://www.supremecourt.gov/opinions/17pdf/585us1r62_mlho.pdf"),
)
TABLES = {
    "govinfo_usreports": ("official_opinions", "granule_id", "granule_id"),
    "convokit_supreme": ("arguments", "session_id", "session_id"),
    "uc_merced_amici_space": ("briefs", "brief_key", "brief_key"),
    "courtlistener_opinions_20260630": ("opinions", "courtlistener_cluster_id", "opinion_id"),
}
REVIEWED_MATCH_TYPES = {"exact_scdb_docket_id", "official_docket_and_decision_date", "unique_citation_corroborated"}
SCHEMA = """
CREATE TABLE research_pilot_sources (
    source_key TEXT PRIMARY KEY, publisher TEXT, dataset_title TEXT, source_url TEXT,
    release TEXT, retrieval_date TEXT, coverage TEXT, suggested_citation TEXT, notes TEXT
);
CREATE TABLE research_pilot_cases (
    case_id INTEGER PRIMARY KEY REFERENCES cases, scdb_case_id TEXT NOT NULL UNIQUE,
    case_name TEXT, docket TEXT, decision_date TEXT, reporter_citation TEXT, verification_url TEXT
);
CREATE TABLE research_pilot_case_links (
    source_key TEXT REFERENCES research_pilot_sources, record_table TEXT, record_id TEXT,
    case_id INTEGER NOT NULL REFERENCES research_pilot_cases, staging_match_key TEXT NOT NULL,
    source_fields_json TEXT NOT NULL, evidence TEXT NOT NULL,
    PRIMARY KEY(source_key,record_table,record_id)
) WITHOUT ROWID;
CREATE TABLE research_pilot_nomination_links (
    staging_nomination_id TEXT PRIMARY KEY, source_key TEXT NOT NULL REFERENCES research_pilot_sources,
    source_locator TEXT, atlas_source_id INTEGER, atlas_source_row INTEGER,
    FOREIGN KEY(atlas_source_id,atlas_source_row) REFERENCES senate_nominations(source_id,source_row),
    UNIQUE(atlas_source_id,atlas_source_row)
);
CREATE TABLE research_pilot_review (
    source_key TEXT, record_id TEXT, proposed_scdb_id TEXT, reason TEXT
);
"""


def uri(path):
    return path.resolve().as_uri() + "?mode=ro"


def title(text):
    text = re.sub(r"\bet al\b\.?|\bof topeka\b", " ", text.casefold())
    return " ".join(re.findall(r"[a-z0-9]+", text))


def identify(db, target):
    candidates = db.execute("""
        SELECT DISTINCT c.* FROM cases c JOIN case_sources cs ON cs.case_id=c.id
        JOIN sources s USING(source_id) WHERE cs.source_case_id=? AND s.release_id='SCDB_2026_01'
    """, (target.scdb,)).fetchall()
    if len(candidates) != 1:
        raise ValueError(f"{target.name}: ambiguous or missing SCDB ID in Atlas")
    case = candidates[0]
    if (title(case["case_name"]) != title(target.name) or case["docket_number"] != target.docket
            or case["decision_date"] != target.date or case["reporter_citation"] not in (None, "", target.cite)):
        raise ValueError(f"{target.name}: Atlas identifiers conflict with the published case")
    independent = db.execute("SELECT id FROM cases WHERE docket_number=? AND decision_date=?",
                             (target.docket, target.date)).fetchall()
    if len(independent) != 1 or independent[0][0] != case["id"]:
        raise ValueError(f"{target.name}: docket and date do not uniquely identify this Atlas case")
    db.execute("INSERT INTO research_pilot_cases VALUES (?,?,?,?,?,?,?)",
               (case["id"], target.scdb, target.name, target.docket, target.date, target.cite, target.url))
    return case["id"]


def evidence(db, target, case_id, table, row):
    if table != "briefs" and title(row["case_name"]) != title(target.name):
        return None
    if table == "official_opinions":
        if row["granule_id"] != target.granule or row["reporter_citation"] != target.cite:
            return None
        if row["decision_date_source"] == target.date:
            return "Published U.S. Reports citation, caption and exact decision date."
        if target.scdb == "2017-021" and row["decision_date_source"] == "2017-01-01":
            return "GovInfo term placeholder retained. Printed opinion verifies caption, citation, docket 16-402 and 2018-06-22."
    if table == "opinions" and row["reporter_citation"] == target.cite and row["decision_date"] == target.date:
        return "CourtListener cluster, opinion caption, exact citation and decision date."
    if table == "arguments" and row["docket_number"] == target.docket:
        try:
            raw_date = datetime.strptime(row["argument_date"], "%Y-%m-%d").date()
        except ValueError:
            return None
        if row["term"] == target.scdb[:4]:
            date = f"{raw_date.month}/{raw_date.day}/{raw_date.year}"
            hits = db.execute("""SELECT DISTINCT cs.case_id FROM scdb_raw r
                JOIN case_sources cs ON cs.source_id=r.source_id AND cs.source_case_id=r.caseId
                WHERE r.docketId=? AND r.docket=? AND r.term=? AND (r.dateArgument=? OR r.dateRearg=?)""",
                (row["scdb_docket_id"], target.docket, row["term"], date, date)).fetchall()
            if [hit[0] for hit in hits] == [case_id]:
                return "Unique SCDB docket ID, Court docket number, term, caption and argument date."
    if table == "briefs" and row["lexis_cite"] and row["court_term"]:
        hits = db.execute("""SELECT DISTINCT cs.case_id FROM scdb_raw r
            JOIN case_sources cs ON r.source_id=cs.source_id AND r.caseId=cs.source_case_id
            WHERE r.lexisCite=? AND r.term=?""", (row["lexis_cite"], row["court_term"])).fetchall()
        if [hit[0] for hit in hits] == [case_id]:
            return "Exact Lexis citation and Court term resolve uniquely to this SCDB case."
    return None


def verify_proposals(db, target, case_id):
    docket_ids = {r[0] for r in db.execute("""SELECT DISTINCT r.docketId FROM scdb_raw r
        JOIN case_sources cs ON cs.source_id=r.source_id AND cs.source_case_id=r.caseId WHERE cs.case_id=?""",
                                              (case_id,))}
    proposals = db.execute("SELECT * FROM stage.case_matches WHERE scdb_case_id=?", (target.scdb,))
    for proposal in proposals:
        source, key = proposal["source_key"], proposal["source_record_id"]
        def review(record_id, reason):
            db.execute("INSERT INTO research_pilot_review VALUES (?,?,?,?)", (source, record_id, target.scdb, reason))
        if (source not in TABLES or proposal["atlas_case_id"] or proposal["match_status"] not in REVIEWED_MATCH_TYPES
                or (proposal["scdb_docket_id"] and proposal["scdb_docket_id"] not in docket_ids)):
            review(key, "Unrecognized, conflicting or uncertain staging proposal")
            continue
        table, lookup, pk = TABLES[source]
        rows = db.execute(f"SELECT * FROM stage.{table} WHERE source_key=? AND {lookup}=?", (source, key)).fetchall()
        if not rows:
            review(key, "No source record for staging proposal")
        for row in rows:
            reason = evidence(db, target, case_id, table, row)
            if reason:
                db.execute("INSERT INTO research_pilot_case_links VALUES (?,?,?,?,?,?,?)", (
                    source, table, row[pk], case_id, key, json.dumps(dict(row), ensure_ascii=False), reason))
            else:
                review(row[pk], "Source fields did not independently corroborate the proposed ID")


def verify_nominations(db):
    outcomes = {"C": "Confirmed", "W": "Withdrawn", "R": "Rejected", "D": "Declined",
                "P": "Postponed", "N": "No action"}
    for row in db.execute("""SELECT n.*, count(*) OVER (
            PARTITION BY nominee,president,nomination_date
        ) AS staging_candidates FROM stage.nominations n"""):
        hits = db.execute("""SELECT source_id,source_row FROM senate_nominations
            WHERE nominee_sort=? AND president=? AND nominated=? AND result_date=? AND result=? AND yeas=? AND nays=?""",
            (row["nominee"], row["president"], row["nomination_date"], row["action_date"],
             outcomes.get(row["outcome_code"]), row["yeas"], row["nays"])).fetchall()
        if len(hits) == 1 and row["staging_candidates"] == 1 and row["source_key"] == "senate_scotus_nominations":
            db.execute("INSERT INTO research_pilot_nomination_links VALUES (?,?,?,?,?)",
                       (row["nomination_id"], row["source_key"], row["source_record_locator"], *hits[0]))
        else:
            db.execute("INSERT INTO research_pilot_review VALUES (?,?,NULL,?)",
                       (row["source_key"], row["nomination_id"], "No unique matching Atlas nomination and outcome"))


def create_pilot(atlas, stage, output):
    if output.exists() or output.resolve() in (atlas.resolve(), stage.resolve()):
        raise ValueError(f"Choose a new output file: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp) / "pilot.sqlite3"
        with closing(sqlite3.connect(uri(atlas), uri=True)) as live, closing(sqlite3.connect(work, uri=True)) as db:
            print(f"Inspecting Atlas read-only: {atlas.resolve()}", flush=True)
            if live.execute("PRAGMA quick_check").fetchall() != [("ok",)] or live.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("Atlas integrity check failed")
            for table in ("cases", "votes", "senate_nominations", "sources"):
                print(f"  {table}: {live.execute(f'SELECT count(*) FROM {table}').fetchone()[0]:,}")
            live.backup(db)
            db.execute("PRAGMA journal_mode=DELETE")
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("ATTACH DATABASE ? AS stage", (uri(stage),))
            if db.execute("SELECT schema_version FROM stage._atlas_research_stage").fetchall() != [(1,)]:
                raise ValueError("Unrecognized research staging database")
            db.row_factory = sqlite3.Row
            db.executescript(SCHEMA)
            with db:
                db.execute("""INSERT INTO research_pilot_sources SELECT source_key,publisher,dataset_title,
                    source_url,release,retrieval_date,coverage,suggested_citation,notes FROM stage.sources""")
                for target in TARGETS:
                    case_id = identify(db, target)
                    verify_proposals(db, target, case_id)
                    summary = db.execute("""SELECT record_table,count(*) FROM research_pilot_case_links
                        WHERE case_id=? GROUP BY record_table ORDER BY record_table""", (case_id,)).fetchall()
                    print(f"{target.name}, Atlas {case_id} / SCDB {target.scdb}: " +
                          (", ".join(f"{n} {t}" for t, n in summary) or "no verified source links"))
                verify_nominations(db)
                if db.execute("PRAGMA main.foreign_key_check").fetchone():
                    raise ValueError("Pilot foreign key check failed")
            db.execute("DETACH DATABASE stage")
            print("Existing nominations linked:", db.execute("SELECT count(*) FROM research_pilot_nomination_links").fetchone()[0])
            print("Pilot candidates left unlinked:", db.execute("SELECT count(*) FROM research_pilot_review").fetchone()[0])
        # Atomic publication also refuses to overwrite another run's output.
        os.link(work, output)
    print(f"Pilot copy: {output.resolve()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", type=Path, default=PROJECT / "data/atlas.sqlite3")
    parser.add_argument("--staging", type=Path, default=Path.home() / "scotus-research/scotus-research.staging.sqlite3")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    create_pilot(args.atlas, args.staging,
                 args.output or args.atlas.parent / "pilots" / f"brown-carpenter-{stamp}.sqlite3")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, sqlite3.Error) as exc:
        sys.exit(f"Pilot stopped: {exc}")
