"""Import the FJC demographics and federal judicial service CSVs into SCOTUS Atlas."""

import argparse
import csv
import hashlib
import io
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parent
DATA = SCRIPTS.parent / "data"
COURT = "Supreme Court of the United States"
FILES = {"demographics.csv": "fjc_demographics", "federal-judicial-service.csv": "fjc_judicial_service"}
FJC = "https://www.fjc.gov"
CREDIT = "History of the Federal Judiciary. Website of the Federal Judicial Center, Washington, DC."
REQUIRED = {
    "fjc_demographics": {"nid", "first_name", "middle_name", "last_name", "suffix", "birth_year"},
    "fjc_judicial_service": {
        "nid", "sequence", "court_name", "appointment_title", "judge_name", "appointing_president",
        "party_of_appointing_president", "reappointing_president", "party_of_reappointing_president",
        "seat_id", "nomination_date", "confirmation_date", "commission_date", "termination_date",
    },
}


def read_file(path, table):
    data = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            content = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    reader = csv.reader(io.StringIO(content, newline=""), strict=True)
    fields = [re.sub(r"[^a-z0-9]+", "_", col.lower()).strip("_") for col in next(reader, [])]
    if (not REQUIRED[table].issubset(fields) or len(set(fields)) != len(fields)
            or "" in fields or "import_id" in fields):
        raise ValueError(f"{path.name}: unrecognized or duplicate CSV columns")
    rows = []
    for row in reader:
        if not row:
            continue
        if len(row) != len(fields):
            raise ValueError(f"{path.name}: wrong column count at line {reader.line_num}")
        rows.append(tuple(value.strip() or None for value in row))
    if not rows:
        raise ValueError(f"{path.name} has no records")
    return fields, rows, hashlib.sha256(data).hexdigest()


def store_table(db, table, fields, rows, import_id, *, new):
    # Retain every exported column. Dates and partial birth/death dates stay as supplied.
    keys = ["nid"] if table == "fjc_demographics" else ["nid", "sequence"]
    definitions = [f'"{col}" ' + ("INTEGER NOT NULL" if col in keys else "TEXT") for col in fields]
    constraints = ["PRIMARY KEY (import_id, " + ", ".join(keys) + ")"]
    if table == "fjc_judicial_service":
        constraints.append("FOREIGN KEY (import_id,nid) REFERENCES fjc_demographics(import_id,nid)")
    db.execute(f"CREATE TABLE IF NOT EXISTS {table} (import_id INTEGER NOT NULL REFERENCES fjc_imports, "
               + ", ".join(definitions + constraints) + ") WITHOUT ROWID")
    stored = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
    for col in fields:
        if col not in stored:
            db.execute(f'ALTER TABLE {table} ADD COLUMN "{col}" TEXT')
    if new:
        cols = ", ".join(f'"{col}"' for col in fields)
        marks = ", ".join("?" for col in fields)
        db.executemany(f"INSERT INTO {table}(import_id, {cols}) VALUES (?, {marks})",
                       ((import_id, *row) for row in rows))
    count = db.execute(f"SELECT count(*) FROM {table} WHERE import_id=?", (import_id,)).fetchone()[0]
    if count != len(rows):
        raise ValueError(f"{table}: file has {len(rows)} records, database has {count}")
    return count


def source_id(db, name, digest):
    url = f"{FJC}/sites/default/files/history/{name}"
    version = "FJC-sha256-" + digest
    db.execute("""
        INSERT INTO sources(citation,url,release_id,file_name,sha256) VALUES (?,?,?,?,?)
        ON CONFLICT(release_id,file_name) DO NOTHING
    """, (CREDIT, url, version, name, digest))
    return db.execute("SELECT source_id FROM sources WHERE release_id=? AND file_name=?",
                      (version, name)).fetchone()[0]


def link_justices(db, import_id):
    # The crosswalk was reconciled from the official SCDB Justice ID codebook and
    # FJC names and service periods. Different tenure codes can identify one person.
    # https://scdb.la.psu.edu/online-codebook/justice-id/ | https://www.fjc.gov/node/7436
    with (SCRIPTS / "scdb_fjc_justices.csv").open(encoding="utf-8", newline="") as f:
        crosswalk = {row["scdb_justice_id"]: row for row in csv.DictReader(f)}
    roster = dict(db.execute("""
        SELECT nid, judge_name FROM fjc_judicial_service WHERE import_id=? AND court_name=?
    """, (import_id, COURT)))
    for local_id, scdb_id, name in db.execute("SELECT justice_id, scdb_justice_id, scdb_name FROM justices"):
        match = crosswalk.get(scdb_id)
        if match is None:
            raise ValueError(f"SCDB justice {scdb_id} ({name}) needs a reviewed FJC link")
        nid = int(match["fjc_nid"])
        if match["scdb_name"] != name or roster.get(nid) != match["fjc_name"]:
            raise ValueError(f"SCDB justice {scdb_id} ({name}): verify FJC profile {nid}")
        db.execute("""
            INSERT INTO justice_fjc_links(import_id,justice_id,nid) VALUES (?,?,?)
            ON CONFLICT(import_id,justice_id) DO UPDATE SET nid=excluded.nid
        """, (import_id, local_id, nid))
    return len(roster)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, required=True, help="directory containing both named CSVs")
    parser.add_argument("--db", type=Path, default=DATA / "atlas.sqlite3")
    args = parser.parse_args()
    files = {name: read_file(args.dir / name, table) for name, table in FILES.items()}
    # Existing Atlas DB only. Install the two snapshots and their links together.
    with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=rw", uri=True, timeout=60)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        db.execute("""
            CREATE TABLE IF NOT EXISTS fjc_imports (
                import_id INTEGER PRIMARY KEY,
                demographics_source_id INTEGER NOT NULL REFERENCES sources,
                service_source_id INTEGER NOT NULL REFERENCES sources,
                UNIQUE(demographics_source_id,service_source_id)
            )
        """)
        pair = tuple(source_id(db, name, files[name][2]) for name in FILES)
        new = db.execute("""
            INSERT INTO fjc_imports(demographics_source_id,service_source_id) VALUES (?,?)
            ON CONFLICT(demographics_source_id,service_source_id) DO NOTHING
        """, pair).rowcount == 1
        import_id = db.execute("""
            SELECT import_id FROM fjc_imports WHERE demographics_source_id=? AND service_source_id=?
        """, pair).fetchone()[0]
        counts = []
        for name, table in FILES.items():
            fields, rows, _ = files[name]
            counts.append(store_table(db, table, fields, rows, import_id, new=new))
        db.execute("""
            CREATE TABLE IF NOT EXISTS justice_fjc_links (
                import_id INTEGER NOT NULL, justice_id INTEGER NOT NULL REFERENCES justices,
                nid INTEGER NOT NULL, PRIMARY KEY (import_id,justice_id),
                FOREIGN KEY (import_id,nid) REFERENCES fjc_demographics(import_id,nid)
            )
        """)
        db.execute("CREATE TABLE IF NOT EXISTS presidents (president_id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE)")
        db.execute("""
            INSERT INTO presidents(name)
            SELECT appointing_president FROM fjc_judicial_service
            WHERE import_id=? AND court_name=? AND appointing_president IS NOT NULL
            UNION SELECT reappointing_president FROM fjc_judicial_service
            WHERE import_id=? AND court_name=? AND reappointing_president IS NOT NULL
            ON CONFLICT(name) DO NOTHING
        """, (import_id, COURT, import_id, COURT))
        people = link_justices(db, import_id)
        db.execute("""
            CREATE VIEW IF NOT EXISTS justice_appointments AS
            SELECT a.*, p.president_id, rp.president_id AS reappointing_president_id,
                   i.service_source_id AS source_id
            FROM fjc_judicial_service a JOIN fjc_imports i USING(import_id)
            LEFT JOIN presidents p ON p.name=a.appointing_president
            LEFT JOIN presidents rp ON rp.name=a.reappointing_president
            WHERE a.court_name='Supreme Court of the United States'
              AND a.import_id=(SELECT max(import_id) FROM fjc_imports)
        """)
        db.execute("""
            CREATE VIEW IF NOT EXISTS justice_profiles AS
            SELECT d.*, 'https://www.fjc.gov/node/' || d.nid AS biography_url,
                   i.demographics_source_id AS source_id
            FROM fjc_demographics d JOIN fjc_imports i USING(import_id)
            WHERE (d.import_id,d.nid) IN (SELECT import_id,nid FROM justice_appointments)
        """)
        links = db.execute("SELECT count(*) FROM justice_fjc_links WHERE import_id=?", (import_id,)).fetchone()[0]
        appointments = db.execute("""
            SELECT count(*) FROM fjc_judicial_service WHERE import_id=? AND court_name=?
        """, (import_id, COURT)).fetchone()[0]
        if not links or not people or db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Missing SCOTUS links or a broken foreign key")
        active = db.execute("SELECT max(import_id) FROM fjc_imports").fetchone()[0]
    print(f"FJC {'imported' if new else 'already imported'} and verified: "
          f"{counts[0]:,} people, {counts[1]:,} judicial service records.")
    print(f"Supreme Court: {people} people, {appointments} appointments, {links} linked Atlas justice IDs.")
    print(f"Source snapshot: {import_id}. Current snapshot: {active}. Database: {args.db.resolve()}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, csv.Error, sqlite3.Error) as exc:
        sys.exit(f"FJC import failed: {exc}")
