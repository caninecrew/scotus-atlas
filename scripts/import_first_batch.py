"""Validate the pinned SCOTUS Atlas batch. Use --apply for a backed-up VM import."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
import csv

import export_site_cases as site

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data/atlas.sqlite3"
DATA = ROOT / "docs/catalog/data"
DIGEST = "63571ccda4331d6cc950ae65f4ed2f488783c97bf51efc35b9ccbf8808f3601f"
CL, GOV = "research_opinions", "research_official_opinions"
TABLES = {CL: ("opinion_id", "courtlistener_opinions_20260630", 1912),
          GOV: ("granule_id", "govinfo_usreports", 1294)}
BASE = {CL: 24428, GOV: 13744, "research_arguments": 7460, "research_briefs": 20515}
AFTER = {t: n + (TABLES[t][2] if t in TABLES else 0) for t, n in BASE.items()}


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def key(r):
    return r["source_table"], r["source_key"], r["record_id"]


def canonical(r):
    return json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def norm(s):
    return re.sub("[^a-z0-9]", "", (s or "").lower())


def load(path):
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == DIGEST, "Expected the original SCOTUS-Atlas-First-Batch.zip")
    links, evidence, targets = {}, defaultdict(list), defaultdict(set)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        def rows(name):
            return csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig", newline=""))
        for r in rows("paired-candidates.csv"):
            t, src, rid = k = key(r)
            require(k not in links and t in TABLES and src == TABLES[t][1] and rid, k)
            require(r["relationship"] == "same_decision" and r["edge_kind"] == "primary"
                    and r["batch_screen"] == "paired_candidate" and r["original_status"] == "Review"
                    and r["screen"] == "UNIQUE_DATE_AND_CITATION" and not r["action_or_conflict"]
                    and r["left_overlap"] and r["right_overlap"] and r["method"], k)
            targets[r["scdb_case_id"]].add(t)
            links[k] = r
        for e in rows("paired-evidence.csv"):
            k = key(e)
            require(k in links and all(v.strip() for v in e.values()) and e["source_url"].startswith("https://"), k)
            evidence[k].append(canonical(e))
    require(len(targets) == 1294 and all(v == set(TABLES) for v in targets.values()), "Unpaired cases")
    require(Counter(k[0] for k in links) == {t: info[2] for t, info in TABLES.items()}, "Batch size")
    require(sum(map(len, evidence.values())) == 9923, "Evidence total")
    for k, r in links.items():
        require(len(evidence[k]) == int(r["evidence_rows"]) >= 2, k)
    return links, evidence


def integrity(db):
    require(db.execute("PRAGMA integrity_check").fetchone() == ("ok",), "SQLite integrity check failed")
    issue = db.execute("PRAGMA foreign_key_check").fetchone()
    require(issue is None, "Foreign key violation: " + str(issue))


def counts(db):
    return {t: db.execute(f"SELECT count(*) FROM {t} WHERE atlas_match_status='Matched' "
                          "AND atlas_case_id IS NOT NULL").fetchone()[0] for t in BASE}


def verify(db, links, evidence, done):
    current = counts(db)
    require(current == (AFTER if done else BASE), "Unexpected matched counts: " + str(current))
    cases, ids, cites = {}, set(), defaultdict(set)
    for aid, scdb, title, date, cite in db.execute("""
        SELECT c.id,cs.source_case_id,c.case_name,c.decision_date,c.reporter_citation
        FROM cases c JOIN case_sources cs ON c.id=cs.case_id
        JOIN sources s ON s.source_id=cs.source_id WHERE s.release_id LIKE 'SCDB%'"""):
        require(scdb not in cases and aid not in ids, "Duplicate Atlas mapping")
        cases[scdb] = (str(aid), title, date)
        ids.add(aid)
        if cite:
            cites[norm(cite)].add(str(aid))
    require(len(cases) == db.execute("SELECT count(*) FROM cases").fetchone()[0] == 29295, "Case drift")
    for aid, cite in db.execute("SELECT atlas_case_id,reporter_citation FROM research_official_opinions "
                                "WHERE atlas_match_status='Matched' AND atlas_case_id IS NOT NULL"):
        if cite:
            cites[norm(cite)].add(str(aid))
    found = {}
    for t, (col, _, _) in TABLES.items():
        fields = ("decision_date,opinion_type,source_url,author" if t == CL else
                  "decision_date_source,scdb_docket_id,pdf_url,record_url")
        sql = f"""SELECT source_key,{col},atlas_match_status,atlas_case_id,case_name,reporter_citation,
                  {fields} FROM {t}"""
        for src, rid, status, old, name, citation, date, code, url, extra in db.execute(sql):
            k = (t, src, str(rid))
            if k not in links:
                continue
            r = links[k]
            a, c = r["proposed_atlas_case_id"], r["scdb_case_id"]
            require(k not in found and cases.get(c) == (a, r["atlas_caption"], r["atlas_date"]),
                    f"Missing, duplicate or changed case mapping: {k}")
            require((name or "").replace("\r\n", "\n") == r["source_caption_or_key"].replace("\r\n", "\n")
                    and date == r["source_date_or_term"] == r["atlas_date"]
                    and citation == r["source_citation"] and cites[norm(citation)] == {a},
                    f"Date, citation or caption drift: {k}")
            if done:
                require(status == "Matched" and str(old) == a, f"Imported link changed: {k}")
            else:
                require(status == "Review" and old in (None, ""), f"Source already linked or changed: {k}")
            if t == CL:
                require(code == r["opinion_type"] and site.publisher_url(url, "courtlistener.com"), k)
                found[k] = [code, extra, url, date, name]
            else:
                require((code or "").startswith(c + "-") and site.publisher_url(url, "govinfo.gov")
                        and site.publisher_url(extra, "govinfo.gov"), k)
                found[k] = {"id": str(rid), "cite": citation, "record": extra, "pdf": url}
    require(found.keys() == links.keys(), f"Missing records: {list(links.keys()-found.keys())[:5]}")
    if done:
        saved = {(t,s,i): (str(a),c,rel,m,raw) for t,s,i,a,c,rel,m,raw in db.execute(
            "SELECT source_table,source_key,record_id,case_id,scdb_id,relationship,method,candidate_json "
            "FROM atlas_import_links WHERE batch_sha256=?", (DIGEST,))}
        expected = {k:(r["proposed_atlas_case_id"],r["scdb_case_id"],r["relationship"],r["method"],canonical(r))
                    for k,r in links.items()}
        require(saved == expected, "Link provenance mismatch")
        actual = defaultdict(list)
        for t,s,i,raw in db.execute("SELECT source_table,source_key,record_id,evidence_json "
                                    "FROM atlas_import_evidence WHERE batch_sha256=? ORDER BY ordinal", (DIGEST,)):
            actual[t,s,i].append(raw)
        require(actual == evidence, "Evidence mismatch")
    return found


def apply_links(db, links, evidence):
    db.execute("""CREATE TABLE IF NOT EXISTS atlas_import_links(
        batch_sha256 TEXT NOT NULL, source_table TEXT NOT NULL, source_key TEXT NOT NULL, record_id TEXT NOT NULL,
        case_id INTEGER NOT NULL REFERENCES cases(id), scdb_id TEXT NOT NULL, relationship TEXT NOT NULL,
        method TEXT NOT NULL, candidate_json TEXT NOT NULL, imported_utc TEXT NOT NULL,
        PRIMARY KEY(batch_sha256,source_table,source_key,record_id),
        UNIQUE(source_table,source_key,record_id,case_id,relationship))""")
    db.execute("""CREATE TABLE IF NOT EXISTS atlas_import_evidence(
        batch_sha256 TEXT NOT NULL, source_table TEXT NOT NULL, source_key TEXT NOT NULL, record_id TEXT NOT NULL,
        ordinal INTEGER NOT NULL, evidence_json TEXT NOT NULL,
        PRIMARY KEY(batch_sha256,source_table,source_key,record_id,ordinal),
        FOREIGN KEY(batch_sha256,source_table,source_key,record_id)
        REFERENCES atlas_import_links(batch_sha256,source_table,source_key,record_id))""")
    now = datetime.now(timezone.utc).isoformat()
    db.executemany("INSERT INTO atlas_import_links VALUES(?,?,?,?,?,?,?,?,?,?)",
        ((DIGEST,*k,int(r["proposed_atlas_case_id"]),r["scdb_case_id"],r["relationship"],r["method"],canonical(r),now)
         for k,r in links.items()))
    db.executemany("INSERT INTO atlas_import_evidence VALUES(?,?,?,?,?,?)",
        ((DIGEST,*k,n,text) for k,items in evidence.items() for n,text in enumerate(items,1)))
    for t,(col,src,n) in TABLES.items():
        # Fixed table/column names. Use the primary key of the ledger, avoiding thousands of full scans.
        changed = db.execute(f"""UPDATE {t} SET atlas_match_status='Matched', atlas_case_id=(
            SELECT l.case_id FROM atlas_import_links l WHERE l.batch_sha256=? AND l.source_table=?
            AND l.source_key=? AND l.record_id=CAST({t}.{col} AS TEXT))
            WHERE source_key=? AND atlas_match_status='Review' AND (atlas_case_id IS NULL OR atlas_case_id='')
            AND CAST({col} AS TEXT) IN (SELECT record_id FROM atlas_import_links
            WHERE batch_sha256=? AND source_table=? AND source_key=?)""",
            (DIGEST,t,src,src,DIGEST,t,src)).rowcount
        require(changed == n, f"Unexpected update count: {t} {changed}")


def backup(folder):
    path = folder / "before.sqlite3"
    original = sqlite3.connect(DB.resolve().as_uri()+"?mode=ro", timeout=15, uri=True)
    dest = sqlite3.connect(path)
    try:
        original.backup(dest, pages=4096)
        integrity(dest)
        require(counts(dest) == BASE, "Backup baseline mismatch")
    finally:
        original.close()
        dest.close()
    print("Verified pre-import backup:", path, flush=True)


def preview(db, links, found, stage):
    cases, terms, sources, names = site.read_catalog(db)
    require(len(cases) == 29295 and len(terms) == 233, "Unexpected catalog coverage")
    site.write_json(stage / "index.json", cases)
    require(len(json.loads((stage / "index.json").read_text(encoding="utf-8"))) == len(cases), "Index")
    checks = defaultdict(list)
    for k,r in links.items():
        c = r["scdb_case_id"]
        checks[c[:4]].append((c, "official" if k[0] == GOV else "opinions", found[k]))
    for term, entries in terms.items():
        used = sorted({v["release"] for v in entries.values()})
        path = stage / (term + ".json")
        site.write_json(path, {"justices":names,"sources":{i:sources[i] for i in used},"cases":entries})
        result = json.loads(path.read_text(encoding="utf-8"))["cases"]
        require(result.keys() == entries.keys(), "Export mismatch " + term)
        required = Counter((c,field,canonical(item)) for c,field,item in checks[term])
        for (c,field,item),n in required.items():
            require(sum(canonical(v)==item for v in result[c].get(field,[])) >= n, "Missing exported link: "+c)
    print("Checked 29,295 cases, 233 terms and 3,206 exported records.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--apply", action="store_true", help="Back up, import and refresh local preview")
    args = parser.parse_args()
    links, evidence = load(args.archive)
    os.umask(0o077)
    mode = "rw" if args.apply else "ro"
    db = sqlite3.connect(DB.resolve(strict=True).as_uri()+"?mode="+mode, uri=True, isolation_level=None, timeout=15)
    folder = None
    committed = False
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE" if args.apply else "BEGIN")
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='atlas_import_links'").fetchone()
        done = bool(exists and db.execute("SELECT 1 FROM atlas_import_links WHERE batch_sha256=? LIMIT 1",
                                          (DIGEST,)).fetchone())
        found = verify(db, links, evidence, done)
        print("Verified 3,206 source rows, 1,294 target cases and 9,923 evidence rows.", flush=True)
        if not args.apply:
            print("Already imported." if done else "Read-only preflight passed. No changes.")
            return
        require(DATA.is_dir(), "Preview data directory missing")
        dirty = subprocess.check_output(["git","status","--porcelain","--","docs/catalog/data"], cwd=ROOT, text=True)
        if not done:
            require(not dirty, "Local preview data has changes. Preserve and review them before import.")
            require(db.execute("PRAGMA journal_mode").fetchone()[0].lower() not in ("off","memory"), "Unsafe journal mode")
            parent = Path.home() / "atlas-backups"
            parent.mkdir(exist_ok=True)
            folder = Path(tempfile.mkdtemp(prefix="first-batch-", dir=parent))
            print("Backup directory:", folder, flush=True)
            backup(folder)
            apply_links(db, links, evidence)
            found = verify(db, links, evidence, True)
        integrity(db)
        with tempfile.TemporaryDirectory(prefix=".atlas-preview-",dir=ROOT) as tmp:
            stage = Path(tmp)
            preview(db, links, found, stage)
            changed = [p for p in stage.iterdir() if not (DATA/p.name).exists()
                       or (DATA/p.name).read_bytes() != p.read_bytes()]
            if done and dirty and changed:
                raise ValueError("Database already imported. Preview has local edits. Review them before regenerating.")
            if not done:
                (folder/"summary.json").write_text(json.dumps({"batch_sha256":DIGEST,"before":BASE,
                    "expected_after":AFTER,"preview_files":[p.name for p in changed]},indent=2),encoding="utf-8")
            if not done:
                require(not subprocess.check_output(["git","status","--porcelain","--","docs/catalog/data"],
                                                    cwd=ROOT, text=True), "Preview changed during import")
            db.commit()
            committed = True
            print("Database already imported." if done else "Database committed. 3,206 new links.", flush=True)
            require(counts(db) == AFTER, "Post-commit totals changed")
            for p in changed:
                p.chmod(0o644)
                p.replace(DATA/p.name)
            print("Matched source rows: 69,353. Evidence rows: 9,923. Preview files refreshed:", len(changed))
            print("No Git commit or push. Preview /?case=1795-004 and /?case=2012-029")
    except Exception:
        if committed:
            print("Database committed. Check preview files before publishing. Do not repeat the import blindly.", file=sys.stderr)
        else:
            db.rollback()
            print("Stopped before commit. No new database changes retained.", file=sys.stderr)
        raise
    finally:
        db.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(str(exc))
