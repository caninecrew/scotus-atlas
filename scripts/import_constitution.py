"""Import CSV exports from Congress's Constitution Annotated into an existing Atlas database."""

import argparse
import csv
import hashlib
import io
import re
import sqlite3
import sys
import tempfile
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parents[1] / "data" / "atlas.sqlite3"
BASE_URL = "https://constitution.congress.gov/resources/"


@dataclass(frozen=True)
class Export:
    table: str
    slug: str
    title: str
    # SQL column names mapped to the headings in the publisher's CSV order.
    columns: dict


EXPORTS = (
    Export("congress_overruled_decisions", "decisions-overruled",
           "Table of Supreme Court Decisions Overruled by Subsequent Decisions", {
               "display_order": "Order", "overruling_decision": "Overruling Decision",
               "overruling_year": "Year of Overruling Decision",
               "overruled_decisions": "Overruled Decision(s)",
               "overruled_years": "Year(s) of Overruled Decision(s)",
           }),
    Export("congress_justices", "supreme-court-justices", "Table of Supreme Court Justices", {
        "display_index": "Index", "justice_name": "Justice Name",
        "term_start": "Supreme Court Term Start", "term_end": "Supreme Court Term End",
        "appointing_president": "Appointing President", "notable_opinions": "Notable Opinion(s)",
    }),
    Export("congress_unconstitutional_laws", "unconstitutional-laws",
           "Table of Laws Held Unconstitutional in Whole or in Part by the Supreme Court", {
               "display_order": "", "october_term": "Supreme Court October Term", "case_text": "Case",
               "main_opinion_authors": "Author(s) of Main Opinion", "subjects": "Subject Matter(s)",
               "jurisdiction": "Federal or State Provision(s)?",
               "provision_description": "Description of Unconstitutional Provision(s)",
               "constitutional_provisions": "Constitutional Provision(s) Invoked",
               "constitutional_clauses": "Constitutional Clause(s) Invoked",
           }),
    Export("congress_cases_cited", "cases-cited", "Table of Cases", {
        "case_text": "Case", "constitution_annotated": "Constitution Annotated",
    }),
    Export("congress_additional_resources", "additional-resources",
           "Beyond the Constitution Annotated: Table of Additional Resources", {
               "display_order": "", "title": "Title", "topics": "Topic(s)",
               "constitutional_provisions": "Constitutional Provision(s)", "date_published": "Date Published",
           }),
)


def parse(path, raw):
    encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    reader = csv.reader(io.StringIO(raw.decode(encoding), newline=""), strict=True)
    headers = [" ".join(cell.split()) for cell in next(reader, [])]
    for export in EXPORTS:
        if headers == list(export.columns.values()):
            break
    else:
        raise ValueError(f"{path.name}: unrecognized Congress CSV headings {headers!r}. "
                         "Select the file produced by the table's CSV button.")
    rows = []
    for row in reader:
        if not row:
            continue
        if len(row) != len(headers):
            raise ValueError(f"{path.name}: expected {len(headers)} fields at CSV line {reader.line_num}, "
                             f"found {len(row)}")
        rows.append(tuple(row))
    if not rows:
        raise ValueError(f"{path.name}: the CSV has no data rows")
    return export, hashlib.sha256(raw).hexdigest(), rows


def import_file(db, path):
    export, digest, rows = parse(path, path.read_bytes())
    release = f"CONAN-{export.slug}-{digest}"
    source = db.execute("SELECT source_id FROM sources WHERE release_id=?", (release,)).fetchone()
    columns = ", ".join(export.columns)
    field_defs = ", ".join(f"{name} TEXT NOT NULL" for name in export.columns)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {export.table} (
            source_id INTEGER NOT NULL REFERENCES sources(source_id),
            source_row INTEGER NOT NULL, {field_defs},
            PRIMARY KEY (source_id, source_row)
        ) WITHOUT ROWID
    """)
    if source is None:
        citation = f"Library of Congress. Constitution Annotated. {export.title}."
        source_id = db.execute("""
            INSERT INTO sources(citation,url,release_id,file_name,sha256) VALUES (?,?,?,?,?)
        """, (citation, BASE_URL + export.slug + "/", release, path.name, digest)).lastrowid
        marks = ", ".join("?" for _ in range(2 + len(export.columns)))
        db.executemany(f"INSERT INTO {export.table}(source_id, source_row, {columns}) VALUES ({marks})",
                       ((source_id, i, *row) for i, row in enumerate(rows, start=1)))
    else:
        source_id = source[0]
    # Verify values and ordering against the export, including on a repeated import.
    stored = db.execute(f"SELECT source_row, {columns} FROM {export.table} "
                        "WHERE source_id=? ORDER BY source_row", (source_id,))
    for number, row in enumerate(rows, start=1):
        if stored.fetchone() != (number, *row):
            raise ValueError(f"{export.table}: stored data differs at source row {number}")
    if stored.fetchone() is not None:
        raise ValueError(f"{export.table}: excess rows in source {source_id}")
    action = "already imported" if source else "imported"
    report = f"Congress {action} and verified: {export.table}, {len(rows):,} rows (source {source_id})."
    if export.slug == "decisions-overruled":
        linked = link_precedent_cases(db, source_id, rows)
        report += f" {linked:,} reporter citations link to existing Atlas cases."
    return report


# The years and page numbers must be printed together in the source. Early U.S. Reports
# citations can include a nominative reporter between the volume and page number.
REPORTER = re.compile(r"(?<!\w)(\d{1,3})\s+U\.\s*S\.\s*(?:\([^()]+\)\s*)?(\d+)\s*\((\d{4})\)")


def link_precedent_cases(db, source_id, rows):
    db.execute("""
        CREATE TABLE IF NOT EXISTS congress_precedent_citations (
            source_id INTEGER NOT NULL, source_row INTEGER NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('overruling','overruled')), text_offset INTEGER NOT NULL,
            citation_text TEXT NOT NULL, reporter_citation TEXT NOT NULL, decision_year TEXT NOT NULL,
            PRIMARY KEY(source_id,source_row,role,text_offset),
            FOREIGN KEY(source_id,source_row) REFERENCES congress_overruled_decisions(source_id,source_row)
        ) WITHOUT ROWID
    """)
    citations = []
    for row_no, (_, overruling, _, overruled, _) in enumerate(rows, start=1):
        for role, field in (("overruling", overruling), ("overruled", overruled)):
            for match in REPORTER.finditer(field):
                volume, page, year = match.groups()
                citations.append((source_id, row_no, role, match.start(), match[0], f"{volume} U.S. {page}", year))
    db.executemany("""
        INSERT INTO congress_precedent_citations
        (source_id,source_row,role,text_offset,citation_text,reporter_citation,decision_year)
        VALUES (?,?,?,?,?,?,?) ON CONFLICT(source_id,source_row,role,text_offset) DO NOTHING
    """, citations)
    # Match only unique Atlas cases. A later SCDB import is immediately reflected in this view.
    db.execute("""
        CREATE VIEW IF NOT EXISTS congress_precedent_case_links AS
        SELECT r.*, c.case_id FROM congress_precedent_citations r
        LEFT JOIN (
            SELECT reporter_citation, substr(decision_date,1,4) AS decision_year, min(id) AS case_id
            FROM cases GROUP BY reporter_citation, substr(decision_date,1,4) HAVING count(*)=1
        ) c USING(reporter_citation,decision_year)
    """)
    return db.execute("SELECT count(case_id) FROM congress_precedent_case_links WHERE source_id=?",
                      (source_id,)).fetchone()[0]


def resume_export(db, export, archive):
    table_exists = db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?",
                              (export.table,)).fetchone()
    if table_exists:
        snapshots = db.execute(f"SELECT source_id, COUNT(*) FROM {export.table} GROUP BY source_id").fetchall()
        if snapshots:
            for source_id, count in snapshots:
                print(f"Already present: {export.table}, {count:,} rows (source {source_id}).", flush=True)
            return None

    print(f"Checking the archive and temporary uploads for {export.title}...", flush=True)
    matches = {}
    # Prefer original archived filenames. Never remove or move an active transfer's temporary file.
    for path in sorted(archive.glob("*/*"), key=lambda p: (p.suffix == ".part", p.name)):
        if (not re.fullmatch(r"[0-9a-f]{64}", path.parent.name)
                or path.suffix.lower() not in {".csv", ".part"}):
            continue
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            continue  # The original upload can be renamed while we're looking.
        digest = hashlib.sha256(raw).hexdigest()
        if digest != path.parent.name:
            if path.suffix == ".part":
                print(f"Temporary upload ({len(raw):,} bytes) has not reached its expected checksum.", flush=True)
            continue
        try:
            kind, _, _ = parse(path, raw)
        except (ValueError, csv.Error) as exc:
            print(f"Skipping {path.name}: {exc}", flush=True)
            continue
        if kind == export:
            matches.setdefault(digest, (path, raw))

    if not matches:
        raise ValueError(f"No checksum-verified upload for {export.title} found on this VM. "
                         "If the transfer is active, let it finish and rerun this command.")
    if len(matches) > 1:
        raise ValueError("Found multiple snapshots. Select the intended CSV with the Windows transfer helper.")
    path, raw = next(iter(matches.values()))
    if path.suffix == ".part":
        # Write the verified bytes under a separately staged filename for atomic publication.
        path = path.with_name(export.slug + ".csv")
        tmp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
        staged = Path(tmp.name)
        try:
            with tmp:
                tmp.write(raw)
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)
    print(f"Checksum verified. Importing {path.name} into SQLite...", flush=True)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--resume", choices=[export.slug for export in EXPORTS],
                        help="check an existing import or recover a verified upload from the VM archive")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    args = parser.parse_args()
    if bool(args.files) == bool(args.resume):
        parser.error("supply CSV files or one --resume table")
    with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=rw", uri=True, timeout=60)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        if args.resume:
            print(f"Checking {args.db.resolve()}...", flush=True)
            export = next(export for export in EXPORTS if export.slug == args.resume)
            path = resume_export(db, export, args.db.parent / "raw" / "constitution")
            if path is None:
                return
            args.files = [path]
        db.execute("BEGIN IMMEDIATE")
        reports = [import_file(db, path) for path in args.files]
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Foreign key check failed")
    print(*reports, sep="\n")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, csv.Error, sqlite3.Error) as exc:
        sys.exit(f"Congress import failed: {exc}")
