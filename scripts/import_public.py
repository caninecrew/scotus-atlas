"""Import AIDb nominations, Berkeley WebCites, and GovInfo FLITE into SCOTUS Atlas."""
import argparse
import base64
import csv
import hashlib
import re
import sqlite3
import sys
import tempfile
import zipfile
from contextlib import closing, contextmanager
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
SOURCES = {
    "nominations": ("senate_nominations", "AIDb. U.S. Supreme Court nominations since 1789. "
                    "Compiled from the U.S. Senate Historical Office, Supreme Court Nominations (1789-Present).",
                    "https://aidb.si/d/us-supreme-court-nominations"),
    "webcites": ("berkeley_web_citations", "Berkeley Law Library. United States Supreme Court Web Citations.",
                 "https://scotus.law.berkeley.edu/data/"),
    "flite": ("govinfo_flite_decisions", "Government Publishing Office. Supreme Court Decisions, 1937 to 1975. "
              "U.S. Air Force FLITE text collection.", "https://www.govinfo.gov/help/scd"),
}
HEADINGS = {
    "nominations": ("id", "nominee", "nominee_sort", "president", "to_replace", "nominated", "year", "result",
                    "result_date", "yeas", "nays", "voice_vote", "roll_call", "days_to_result", "chief_justice", "note"),
    "webcites": ("Scraped Citation", "Validated Citation", "Citation Validation Date", "Scrape Evaluation",
                 "Citation Status", "Memento", "WebCite", "Perma.cc", "Opinion", "Justice", "Category",
                 "Published", "Discovered", "Opinion PDF Url", "Reporter", "Docket", "Part"),
}
# These Senate variants refer to the spellings in the FJC-based Atlas presidents table.
FJC_NAMES = {
    "Chester Arthur": "Chester A. Arthur",
    "Bill Clinton": "William J. Clinton", "Dwight Eisenhower": "Dwight D. Eisenhower",
    "James Garfield": "James A. Garfield", "Warren Harding": "Warren G. Harding",
    "Rutherford Hayes": "Rutherford B. Hayes", "Lyndon Johnson": "Lyndon B. Johnson",
    "John Kennedy": "John F. Kennedy", "Richard Nixon": "Richard M. Nixon",
    "James Polk": "James K. Polk", "Franklin Roosevelt": "Franklin D. Roosevelt",
    "William Taft": "William H. Taft", "Harry Truman": "Harry S Truman", "Donald Trump": "Donald J. Trump",
}
# Both headings occur immediately after the previous decision's closing text in the published archive.
MISSING_SEPARATORS = {b"MANNING V. SEELEY TUBE & BOX CO., 338 U.S. 561",
                      b"REO MOTORS V. COMMISSIONER, 338 U.S. 442"}
CITE = re.compile(r"\b(\d{3})\s*,?\s+U\.?\s*S\.?\s*,?\s*(\d{1,4})\b(?:\s+(A)\b)?", re.I)
YEAR = re.compile(r"\bDECIDED\s+[A-Z]+\.?\s+\d{1,2},?\s+(\d{4})\b", re.I)


def file_hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


@contextmanager
def flite_stream(path):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            matches = [m for m in archive.infolist() if Path(m.filename).name.lower() == "scd-1937.txt"
                       and "__MACOSX" not in Path(m.filename).parts]
            if len(matches) != 1:
                raise ValueError("Expected one SCD-1937.txt inside the GovInfo ZIP")
            with archive.open(matches[0]) as stream:
                yield stream
    else:
        with path.open("rb") as stream:
            yield stream


def flite_record(lines):
    body = b"".join(lines).strip(b"\r\n").decode("ascii").replace("\r\n", "\n")
    header = " ".join(body.split("\n\n", 1)[0].split())
    match = CITE.search(header)
    citation = None
    if match:
        volume, page, suffix = match.groups()
        citation = f"{volume} U.S. {page}" + (f" {suffix.upper()}" if suffix else "")
    year = YEAR.search(body[:2500])
    return header, citation, year[1] if year else None, body


def flite_records(path):
    lines = []
    with flite_stream(path) as stream:
        for line in stream:
            tag = line.strip()
            if not tag and not lines:
                continue
            if tag == b"..END :":
                if not lines:
                    raise ValueError("Empty FLITE record")
                yield flite_record(lines)
                lines.clear()
                continue
            if tag in MISSING_SEPARATORS and lines:
                yield flite_record(lines)
                lines.clear()
            lines.append(line)
    if lines:
        raise ValueError("FLITE file ends before its closing record marker")


def csv_records(kind, path):
    expected = HEADINGS[kind]
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        headers = next(reader, [])
        if sorted(headers) != sorted(expected):
            raise ValueError(f"{path.name}: unexpected {kind} headings: {headers}")
        order = [headers.index(name) for name in expected]
        for row in reader:
            if not row:
                continue
            if len(row) != len(headers):
                raise ValueError(f"{path.name}: wrong number of fields on line {reader.line_num}")
            yield tuple(row[index] for index in order)


def president_id(db, name):
    parts = [s.strip() for s in name.split(",")]
    if len(parts) < 2:
        return None
    label = f"{parts[1]} {parts[0]}"
    label = FJC_NAMES.get(label, label)
    # Johnson nominated justices but has no successful appointment in the original FJC roster.
    if label == "Andrew Johnson":
        db.execute("INSERT INTO presidents(name) VALUES (?) ON CONFLICT(name) DO NOTHING", (label,))
    row = db.execute("SELECT president_id FROM presidents WHERE name=?", (label,)).fetchone()
    return row[0] if row else None


def rows_and_schema(db, kind, path):
    if kind == "nominations":
        columns = list(HEADINGS[kind])
        columns[0] = "nomination_id"
        return columns, "president_id INTEGER REFERENCES presidents(president_id)", (
            (*row, president_id(db, row[3])) for row in csv_records(kind, path))
    if kind == "webcites":
        columns = [re.sub(r"[^a-z0-9]+", "_", name.lower()) for name in HEADINGS[kind]]
        matches = {(docket, date): case_id for docket, date, case_id in db.execute("""
            SELECT docket_number, decision_date, min(id) FROM cases
            WHERE docket_number IS NOT NULL AND decision_date IS NOT NULL
            GROUP BY docket_number, decision_date HAVING count(*)=1
        """)}
        rows = ((*row, matches.get((row[15], row[11]))) for row in csv_records(kind, path))
    else:
        columns = ["source_heading", "reporter_citation", "decision_year", "decision_text"]
        matches = {(cite, year): case_id for cite, year, case_id in db.execute("""
            SELECT reporter_citation, substr(decision_date,1,4), min(id) FROM cases
            WHERE reporter_citation IS NOT NULL AND decision_date IS NOT NULL
            GROUP BY reporter_citation, substr(decision_date,1,4) HAVING count(*)=1
        """)}
        rows = ((*row, matches.get((row[1], row[2]))) for row in flite_records(path))
    return columns, "case_id INTEGER REFERENCES cases(id)", rows


def import_file(db_path, kind, path, digest):
    table, citation, url = SOURCES[kind]
    content_hash = digest
    if kind == "flite":
        with flite_stream(path) as stream:
            content_hash = hashlib.file_digest(stream, "sha256").hexdigest()
    release = f"atlas-{kind}-{content_hash}"
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=rw", uri=True, timeout=60)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        source = db.execute("SELECT source_id FROM sources WHERE release_id=?", (release,)).fetchone()
        source_id = source[0] if source else db.execute("""
            INSERT INTO sources(citation,url,release_id,file_name,sha256) VALUES (?,?,?,?,?)
        """, (citation, url, release, path.name, digest)).lastrowid
        fields, link_def, rows = rows_and_schema(db, kind, path)
        definitions = ", ".join(f'"{f}" TEXT' for f in fields)
        db.execute(f"""CREATE TABLE IF NOT EXISTS {table} (
            source_id INTEGER NOT NULL REFERENCES sources(source_id), source_row INTEGER NOT NULL,
            {definitions}, {link_def}, PRIMARY KEY(source_id,source_row)
        ) WITHOUT ROWID""")
        link = link_def.split()[0]
        columns = ", ".join(f'"{name}"' for name in fields)
        if source:
            # Compare source fields independently of any subsequent changes to Atlas links.
            saved = db.execute(f"SELECT source_row, {columns} FROM {table} WHERE source_id=? ORDER BY source_row",
                               (source_id,))
        insert = f"INSERT INTO {table}(source_id,source_row,{columns},{link}) VALUES (" + ",".join(
            "?" for _ in range(len(fields) + 3)) + ")"
        count = 0
        for count, row in enumerate(rows, 1):
            if source:
                if saved.fetchone() != (count, *row[:-1]):
                    raise ValueError(f"{table}: stored data differs at source row {count}")
            else:
                db.execute(insert, (source_id, count, *row))
            if kind == "flite" and count % 1000 == 0:
                print(f"  {count:,} FLITE decisions processed...", flush=True)
        if kind == "flite" and count != 7407:
            raise ValueError(f"GovInfo lists 7,407 decisions for SCD-1937; found {count:,}. Check the ZIP or text file.")
        if not count or (source and saved.fetchone() is not None):
            raise ValueError(f"{table}: source record count mismatch or empty file")
        total, links = db.execute(f"SELECT count(*),count({link}) FROM {table} WHERE source_id=?",
                                  (source_id,)).fetchone()
        if total != count or db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError(f"{table}: import verification failed")
    relation = "president" if kind == "nominations" else "case"
    print(f"{table}: {'already imported' if source else 'imported'} and verified {count:,} rows "
          f"(source {source_id}; {links:,} with an Atlas {relation} link).", flush=True)


def receive(archive, kind, digest, encoded_name):
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Invalid SHA-256")
    name = base64.b64decode(encoded_name, validate=True).decode("utf-8")
    if name in {"", ".", ".."} or any(c in "/\\" or ord(c) < 32 for c in name):
        raise ValueError("Invalid upload filename")
    folder = archive / kind / digest
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    print(f"Connected. Receiving {name}...", flush=True)
    hasher = hashlib.sha256()
    tmp = tempfile.NamedTemporaryFile(dir=folder, delete=False)
    temp_path = Path(tmp.name)
    try:
        with tmp:
            while block := sys.stdin.buffer.read(1024 * 1024):
                tmp.write(block)
                hasher.update(block)
        if hasher.hexdigest() != digest:
            raise ValueError(f"Transfer checksum failed for {name}. Rerun the same command.")
        temp_path.replace(path)
    finally:
        temp_path.unlink(missing_ok=True)
    print("VM checksum verified. Importing into SQLite...", flush=True)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=SOURCES)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--file", type=Path, help="already archived local file")
    group.add_argument("--receive", nargs=2, metavar=("SHA256", "BASE64_FILENAME"))
    parser.add_argument("--db", type=Path, default=DATA / "atlas.sqlite3")
    args = parser.parse_args()
    if args.receive:
        digest, name = args.receive
        path = receive(args.db.parent / "raw" / "public", args.kind, digest, name)
    else:
        path = args.file
        digest = file_hash(path)
    import_file(args.db, args.kind, path, digest)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, csv.Error, sqlite3.Error, zipfile.BadZipFile) as exc:
        sys.exit(f"Import failed: {exc}")
