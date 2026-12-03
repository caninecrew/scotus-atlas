"""Build a GitHub Pages overlay from the completed PDF and citation reviews."""
import argparse
from collections import defaultdict
from contextlib import closing
import csv
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import tempfile
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import build_history_assets as src

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs/catalog/data"
PAGES_LIMIT = 1_000_000_000
ID = re.compile(r"\d{4}-\d+")
CAP_DOWNLOAD = "cap-pairs-without-confirmed-page.csv"
CAP_RECORD = re.compile(r"https://static\.case\.law/us/[0-9]+/cases/[0-9a-zA-Z_-]+\.json")
MANAGED = re.compile(r"docs/catalog/data/(?:(?:(?:opinions|reviewed-opinions)/\d{4}-\d+|reviewed-references/\d{4}|references)\.json|cap-pairs-without-confirmed-page\.csv)")


def fail(message):
    raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def byte_size(path):
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def catalog():
    docs, _ = src.documents()
    cases = {r[0]: r for r in src.read(DATA / "index.json")}
    return docs, cases


def reader_derivative(key, doc, file_hash, override):
    if (override["pdf_sha256"] != doc["sha256"] or override["json_sha256"] != file_hash
            or not (override["edits"] or override.get("page_notes"))):
        fail("Reader correction does not match the reviewed source: " + key)
    pages = list(doc["pages"])
    grouped = defaultdict(list)
    for edit in override["edits"]:
        page = edit["pdf_page"]
        if type(page) is not int or not 1 <= page <= len(pages):
            fail("Invalid reviewed page: " + key)
        grouped[page].append(edit)
    for page, edits in grouped.items():
        text = pages[page - 1]
        boundary = len(text)
        for edit in sorted(edits, key=lambda e: e["start"], reverse=True):
            start, end = edit["start"], edit["end"]
            if (type(start) is not int or type(end) is not int or not 0 <= start <= end <= boundary
                    or text[start:end] != edit["original"] or not isinstance(edit["replacement"], str)
                    or edit["original"] == edit["replacement"]):
                fail(f"Overlapping, stale or invalid correction in {key}, PDF page {page}")
            text = text[:start] + edit["replacement"] + text[end:]
            boundary = start
        pages[page - 1] = text
    if not any(p.strip() for p in pages):
        fail("Reviewed source contains no readable text: " + key)
    notes = override.get("page_notes", {})
    if (not isinstance(notes, dict) or any(not re.fullmatch("[1-9][0-9]*", page)
            or int(page) > len(pages) or not isinstance(note, str) or not note.strip()
            for page, note in notes.items())):
        fail("Invalid reviewed page note: " + key)
    return dict(doc, pages=pages, source_text_sha256=file_hash, reviewed_pages=sorted(grouped), page_notes=notes)


def build(stage_dir, review_dir, destination):
    target = destination.resolve()
    if target == ROOT or target.is_relative_to(ROOT) or target.exists():
        fail("Choose a new output directory outside the repository.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        bundle = Path(tmp) / "candidate"
        bundle.mkdir()
        db_uri = (stage_dir / "progress.sqlite3").resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(db_uri, uri=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                fail("Staging database failed its integrity check.")
            plan = export(bundle, stage_dir, db, review_dir)
        src.write(bundle / "publication.json", plan)
        bundle.rename(target)
    return plan


def export(bundle, stage_dir, db, review_dir):
    docs, cases = catalog()
    rows = {r["id"]: r for r in db.execute("SELECT * FROM documents")}
    if set(rows) != set(docs) or not rows:
        fail("The publication catalog and completed staging queue disagree.")
    flagged = {key for key, row in rows.items() if row["flags"]}
    decisions = {}
    required_derivatives = set()
    for r in csv_rows(review_dir / "document-review.csv"):
        key = r["id"]
        if (key in decisions or key not in rows or r["disposition"] not in {"release_text", "hold"}
                or key not in flagged and r["disposition"] != "hold"):
            fail(f"Unexpected document review row: {key}")
        dbrow = rows[key]
        if (r["json_sha256"], r["pdf_sha256"], r["stored_flags"]) != (dbrow["file_hash"], dbrow["pdf_hash"], dbrow["flags"]):
            fail("Stale flag review for " + key)
        if r["disposition"] == "release_text" and (not r["reason"].strip() or not r["evidence"].strip()):
            fail("Flag release lacks evidence: " + key)
        if r["reason"].startswith("Reviewed derivative required."):
            required_derivatives.add(key)
        decisions[key] = r["disposition"]
    if not flagged <= decisions.keys():
        fail("The document review must account for every flagged ID.")
    held = {k for k, v in decisions.items() if v == "hold"}
    override_file = review_dir / "document-reader-overrides.json"
    overrides = src.read(override_file) if override_file.exists() else {}
    if not isinstance(overrides, dict) or set(overrides) != required_derivatives:
        fail("Reader correction file and required document-review decisions disagree.")
    if any(decisions.get(k) != "release_text" for k in overrides):
        fail("Reader corrections require affirmative document-review decisions.")
    derived_pages = {}
    files = {}
    dependencies = {}
    for path in [DATA / "index.json", *(DATA / (term + ".json") for term in sorted({k[:4] for k in cases}))]:
        dependencies[path.relative_to(ROOT).as_posix()] = digest(path)
    def include(rel, old, new):
        if old != new:
            files[rel] = [old, new]
        elif old:
            dependencies[rel] = old
    def emit(rel, item):
        output = bundle / rel
        src.write(output, item)
        new = digest(output)
        old = digest(ROOT / rel)
        include(rel, old, new)
        if old == new:
            output.unlink()

    for key, r in rows.items():
        if not ID.fullmatch(key) or (r["citation"], r["decided"], r["url"]) != docs[key]:
            fail("Catalog identity mismatch: " + key)
        if r["status"] not in {"extracted", "published"}:
            fail("Incomplete staging record: " + key)
        rel = f"docs/catalog/data/opinions/{key}.json"
        public = ROOT / rel
        local = stage_dir / "opinions" / public.name
        payload = public if r["status"] == "published" else local
        data = payload.read_bytes()
        file_hash = sha256(data).hexdigest()
        if file_hash != r["file_hash"]:
            fail("Staged document hash mismatch: " + key)
        doc = json.loads(data)
        if ((doc["case"], doc["citation"], doc["date"], doc["source"], doc["sha256"])
                != (key, *docs[key], r["pdf_hash"]) or not re.fullmatch("[0-9a-f]{64}", doc["sha256"])
                or not isinstance(doc["pages"], list) or not doc["pages"]
                or len(doc["pages"]) != r["pages"] or not all(isinstance(p, str) for p in doc["pages"])):
            fail("Invalid staged document: " + key)
        old = digest(public) if payload != public else file_hash
        if old and old != file_hash:
            fail("Existing public content disagrees with staging: " + key)
        if key in held:
            include(rel, old, None)
        elif old == file_hash:
            dependencies[rel] = old
        else:
            out = bundle / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
            include(rel, old, file_hash)
        if key in overrides:
            reviewed = reader_derivative(key, doc, file_hash, overrides[key])
            derived_pages[key] = reviewed["pages"]
            emit(f"docs/catalog/data/reviewed-opinions/{key}.json", reviewed)
    for path in (DATA / "reviewed-opinions").glob("*.json"):
        if path.stem not in overrides:
            include(path.relative_to(ROOT).as_posix(), digest(path), None)
    approved = rows.keys() - held
    neighbors = defaultdict(lambda: defaultdict(list))
    all_pairs = {(r[0], r[1]): (r[2], r[3]) for r in db.execute("SELECT citing,target,locator,citation FROM candidates")}
    total = len(all_pairs)
    @lru_cache(maxsize=2)
    def source_pages(key):
        folder = DATA if rows[key]["status"] == "published" else stage_dir
        return src.read(folder / "opinions" / (key + ".json"))["pages"]

    verified = 0
    corroborated = 0
    supported_pairs = set()
    omitted_held_source = 0
    omitted_edit = 0
    for edge in csv_rows(review_dir / "citations.csv"):
        a, b = edge["citing"], edge["target"]
        expected = all_pairs.pop((a,b), None)
        if expected is None or expected != (int(edge.get("candidate_pdf_page") or edge["pdf_page"]), edge["citation"]):
            fail("Unknown, duplicated or altered candidate: " + a + " / " + b)
        state = edge["status"]
        if state in {"occurrence_only", "unresolved", "rejected"}:
            continue
        if state not in {"verified_named_reference", "verified_corroborated_reference"} or edge["relationship"] != "reported_document_mentions_case":
            fail("Unknown citation review decision: " + state)
        r = rows[a]
        source_page = int(edge["pdf_page"])
        if (a == b or b not in cases or not 1 <= source_page <= r["pages"]
                or edge["file_sha256"] != r["file_hash"] or edge["pdf_sha256"] != r["pdf_hash"]
                or edge["source_url"] != r["url"] or not edge["matched_text"] or not edge["excerpt"]):
            fail("Invalid evidence for verified citation: " + a + " / " + b)
        if a in held:
            omitted_held_source += 1
            continue
        text = source_pages(a)[source_page - 1]
        start, end, context = (int(edge[k]) for k in ("match_start", "match_end", "excerpt_start"))
        matched = src.CITE.fullmatch(edge["matched_text"])
        if (not matched or " U.S. ".join(matched.groups()) != edge["citation"]
                or not 0 <= context <= start < end <= len(text)
                or text[start:end] != edge["matched_text"]
                or not text.startswith(edge["excerpt"], context) or context + len(edge["excerpt"]) < end):
            fail("Published page does not support the review excerpt: " + a + " / " + b)
        if a in derived_pages and edge["excerpt"] not in derived_pages[a][source_page - 1]:
            omitted_edit += 1
            continue
        supported_pairs.add((a,b))
        item = [a, b, source_page, edge["citation"]]
        if state == "verified_corroborated_reference":
            cap_from, cap_to, cap_url = (edge[k] for k in ("cap_citing_id", "cap_target_id", "cap_url"))
            if (not all(re.fullmatch("[1-9][0-9]*", key) for key in (cap_from, cap_to)) or cap_from == cap_to
                    or not CAP_RECORD.fullmatch(cap_url)):
                fail("Missing Harvard Caselaw Access Project evidence: " + a + " / " + b)
            item.extend(["cap", cap_url, cap_from, cap_to])
            corroborated += 1
        for case in (a, b):
            neighbors[case[:4]][case].append(item)
        verified += 1
    if all_pairs:
        fail(f"The citation report omits {len(all_pairs)} staging candidates.")
    for term, mapping in neighbors.items():
        emit(f"docs/catalog/data/reviewed-references/{term}.json",
             {key: sorted(val) for key, val in sorted(mapping.items())})
    for path in (DATA / "reviewed-references").glob("*.json"):
        if path.stem not in neighbors:
            include(path.relative_to(ROOT).as_posix(), digest(path), None)
    for path in (DATA / "opinions").glob("*.json"):
        if path.stem not in rows:
            fail(f"Public opinion outside the reviewed catalog: {path.name}")
    supplement = review_dir / CAP_DOWNLOAD
    cap_data = None
    if supplement.exists():
        cap_pairs = set()
        for row in csv_rows(supplement):
            pair = (row["citing_scdb_id"], row["target_scdb_id"])
            keys = (row["cap_citing_case_id"], row["cap_cited_case_id"])
            urls = (row["cap_citing_case_url"], row["cap_cited_case_url"])
            if (pair in cap_pairs or pair in supported_pairs or pair[0] == pair[1]
                    or not all(k in cases for k in pair) or row["relationship"] != "CAP_record_cites_CAP_record"
                    or keys[0] == keys[1] or not all(re.fullmatch("[1-9][0-9]*", k) for k in keys)
                    or not all(CAP_RECORD.fullmatch(u) for u in urls) or not row["evidence"].strip()):
                fail("Invalid or overlapping independent case pair: " + str(pair))
            cap_pairs.add(pair)
        blob = supplement.read_bytes()
        cap_data = {"pairs": len(cap_pairs), "file": "catalog/data/" + CAP_DOWNLOAD, "bytes": len(blob),
                    "sha256": sha256(blob).hexdigest()}
        emit("docs/catalog/data/" + CAP_DOWNLOAD, blob)
    elif (DATA / CAP_DOWNLOAD).exists():
        fail("Existing CAP download requires the current reviewed supplement.")
    emit("docs/catalog/data/references.json",
         {"version": 2, "documents": len(approved), "ids": sorted(approved), "held": sorted(held), "reviewed_text_ids": sorted(overrides),
          "terms": sorted(neighbors), "independent_cap": cap_data,
          "verified": verified})
    size = byte_size(ROOT / "docs")
    for rel, (old, new) in files.items():
        if old:
            size -= (ROOT / rel).stat().st_size
        if new:
            size += (bundle / rel).stat().st_size
    return {"documents": len(approved), "held": sorted(held), "all_candidates": total,
            "verified_references": verified, "verified_named": verified - corroborated,
            "verified_corroborated": corroborated, "verified_with_held_source": omitted_held_source,
            "cap_pairs_without_confirmed_page": cap_data, "reviewed_texts": len(overrides), "verified_with_removed_excerpt": omitted_edit,
            "projected_site_bytes": size, "pages_limit_bytes": PAGES_LIMIT, "files": files, "dependencies": dependencies}


def install(bundle, stage_dir):
    plan = src.read(bundle / "publication.json")
    files = plan["files"]
    for rel, expected in plan["dependencies"].items():
        if not (MANAGED.fullmatch(rel) or re.fullmatch(r"docs/catalog/data/(?:index|\d{4})\.json", rel)):
            fail("Unexpected dependency: " + rel)
        if digest(ROOT / rel) != expected:
            fail("Publication catalog changed after review: " + rel)
    size = byte_size(ROOT / "docs")
    for rel, (old, new) in files.items():
        if not MANAGED.fullmatch(rel):
            fail("Unexpected publication path: " + rel)
        dest = ROOT / rel
        current = digest(dest)
        if current not in (old, new):
            fail("Public file changed after preview: " + rel)
        if new and digest(bundle / rel) != new:
            fail("Candidate digest mismatch: " + rel)
        if current:
            size -= dest.stat().st_size
        if new:
            size += (bundle / rel).stat().st_size
        if not new and "/opinions/" in rel:
            local = stage_dir / "opinions" / dest.name
            if dest.stem not in plan["held"] or digest(local) not in (old, None) or not current and digest(local) != old:
                fail("Cannot preserve the held source in staging: " + rel)
    if size > PAGES_LIMIT:
        fail(f"Projected site is {size:,} bytes, above the 1 GB GitHub Pages limit. Candidate preserved.")
    for rel, (old, new) in sorted(files.items(), key=lambda entry: entry[0].endswith('/references.json')):
        dest = ROOT / rel
        if digest(dest) == new:
            continue
        if new:
            src.write(dest, (bundle / rel).read_bytes())
        else:
            if "/opinions/" in rel:
                local = stage_dir / "opinions" / dest.name
                if not local.exists():
                    src.write(local, dest.read_bytes())
            dest.unlink()
    return size


def verify_live(bundle, wait_seconds=300, base="https://scotus.samuelrumbley.com"):
    """Verify exact deployed bytes for the index, both frontend views and sampled evidence."""
    plan = src.read(bundle / "publication.json")
    def artifact(rel):
        candidate = bundle / "docs" / rel
        return candidate if candidate.is_file() else ROOT / "docs" / rel

    ref_path = "catalog/data/references.json"
    index = src.read(artifact(ref_path))
    ids = index["ids"]
    if len(ids) != plan["documents"] or not ids or index["verified"] != plan["verified_references"]:
        fail("Local publication manifest disagrees with the candidate.")
    samples = {ids[0], ids[-1]}
    reviewed_ids = set(index.get("reviewed_text_ids", []))
    if reviewed_ids:
        samples.add(min(reviewed_ids))
    def text_path(key):
        folder = "reviewed-opinions" if key in reviewed_ids else "opinions"
        return f"catalog/data/{folder}/{key}.json"
    expected = {}
    if index["terms"]:
        shard = "catalog/data/reviewed-references/" + index["terms"][-1] + ".json"
        expected[shard] = digest(artifact(shard))
        edges = next(iter(src.read(artifact(shard)).values()))
        citing, _, page, citation = edges[0][:4]
        samples.add(citing)
        pages = src.read(artifact(text_path(citing)))["pages"]
        if not any(" U.S. ".join(m.groups()) == citation for m in src.CITE.finditer(pages[page-1])):
            fail("Sampled citation is missing from the selected page.")
    for rel in [ref_path, "catalog/citations.js", "catalog/library.js", "catalog/reader.js", *(text_path(k) for k in sorted(samples))]:
        expected[rel] = digest(artifact(rel))
    held = next(iter(plan["held"]), None)
    if held:
        term = "catalog/data/" + held[:4] + ".json"
        record = src.read(artifact(term))["cases"][held]
        citation = record.get("citation") or (record["official"][0].get("cite") if len(record["official"]) == 1 else "")
        match = src.CITE.fullmatch(citation or "")
        if not match or not any(o.get("cite") == citation and o.get("pdf") == src.GOV.format(*match.groups()) for o in record["official"]):
            fail("Held case lacks its official PDF on the case record.")
        expected[term] = digest(artifact(term))
    cap_data = index.get("independent_cap")
    if cap_data:
        path = cap_data["file"]
        actual = digest(artifact(path))
        if actual != cap_data["sha256"]:
            fail("Independent CAP CSV does not match the public manifest.")
        expected[path] = actual
    fingerprint = expected[ref_path][:18]
    deadline = time.monotonic() + max(1, wait_seconds)
    def fetch(rel):
        timeout = min(15, deadline - time.monotonic())
        if timeout <= 0:
            raise TimeoutError("Verification window expired.")
        req = Request(base.rstrip("/") + "/" + rel + "?atlas_release=" + fingerprint,
                      headers={"User-Agent": "SCOTUS-Atlas-Publication-Verification/1.0"})
        with urlopen(req, timeout=timeout) as response:
            return response.read()
    while True:
        try:
            for rel, value in expected.items():
                if sha256(fetch(rel)).hexdigest() != value:
                    raise ValueError("Live bytes differ for " + rel)
            if held:
                try:
                    fetch(f"catalog/data/opinions/{held}.json")
                except HTTPError as exc:
                    if exc.code != 404:
                        raise
                else:
                    raise ValueError("Expected a held public text to be absent: " + held)
            print("Live verification passed at", base, "for", len(expected), "files and",
                  len(samples), "sampled texts. Searchable documents:", len(ids),
                  "verified document references:", index["verified"])
            return
        except (OSError, ValueError, URLError) as exc:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise SystemExit("Live deployment still unverified: " + str(exc))
            print("Waiting for GitHub Pages:", exc, flush=True)
            time.sleep(min(10, remaining))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path, help="New preview directory outside the repo")
    mode.add_argument("--install", type=Path, help="Apply a previously built preview to the working tree")
    mode.add_argument("--verify-live", type=Path, help="Verify the preview against scotus.samuelrumbley.com after pushing")
    parser.add_argument("--wait-seconds", type=int, default=300, help="Maximum time to wait for GitHub Pages")
    parser.add_argument("--stage-dir", type=Path, default=Path.home() / "atlas-pdf-stage")
    parser.add_argument("--review-dir", type=Path, help="Directory containing document-review.csv and citations.csv")
    args = parser.parse_args()
    if args.output and not args.review_dir:
        parser.error("--output requires --review-dir")
    if args.output:
        plan = build(args.stage_dir, args.review_dir, args.output)
        print(json.dumps({k:(len(v) if k == "held" else v) for k,v in plan.items() if k not in {"files", "dependencies"}}, indent=2))
        if plan["projected_site_bytes"] > PAGES_LIMIT:
            raise SystemExit("Preview preserved. Site exceeds the 1 GB GitHub Pages limit.")
    elif args.verify_live:
        verify_live(args.verify_live, args.wait_seconds)
    else:
        changes = subprocess.check_output(["git", "-C", str(ROOT), "status", "--short", "-z"], text=True).split("\0")
        unrelated = [s for s in changes if s and not MANAGED.fullmatch(s[3:])]
        if unrelated:
            print("Other working-tree changes outside the generated data paths:", len(unrelated))
            for change in unrelated[:25]:
                print(change)
        print(f"Publication assets installed. Projected site: {install(args.install, args.stage_dir):,} bytes.")


if __name__ == "__main__":
    main()
