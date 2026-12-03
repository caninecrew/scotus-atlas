"""Locate the Reporter's syllabus in official case PDFs already extracted by Atlas.

The PDF worker and its manifest are read-only inputs. JSONL output contains only
case/document matches with a verified PDF page. We do not infer a syllabus
from the existence of a PDF or from a later reference to the word "syllabus".
"""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
from difflib import SequenceMatcher
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
import unicodedata

import build_history_assets as assets


CASE_ID = re.compile(r"[0-9]{4}-[0-9]+")
SHA = re.compile(r"[a-f0-9]{64}")
SYLLABUS = re.compile(r"(?im)^[ \t]*syllabus\.?[ \t]*$")
DOCKET = re.compile(r"(?im)^[ \t]*nos?\.?[ \t]*(\d+(?:-\d+|[a-z]\d+)?"
                    r"(?:,?[ \t]+orig(?:inal)?\.?)?)(?![\w-])")
DECIDED = re.compile(
    r"\b(?:decided|opinion\s+and\s+judgments?\s+announced)\s+"
    r"([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})\b", re.I
)
MONTHS = "January February March April May June July August September October November December".split()
DASHES = str.maketrans({c: "-" for c in "‐‑‒–—−"})
DEFAULT_STAGE = Path.home() / "atlas-pdf-stage"


class LinkConflict(ValueError):
    """Directly contradicts a link, including a conflict with a previously verified link."""


def catalog(data):
    """Map primary citations and official URLs to every Atlas owner, including aliases."""
    cases = {}
    citations = defaultdict(set)
    urls = defaultdict(set)
    index = assets.read(data / "index.json")
    for key, _, _, _, aliases in index:
        for cite in aliases:
            m = assets.CITE.fullmatch(cite)
            if m:
                citations[" U.S. ".join(m.groups())].add(key)
    for term in sorted({row[0][:4] for row in index}):
        for key, case in assets.read(data / f"{term}.json")["cases"].items():
            refs = case.get("official", [])
            for ref in refs:
                if ref.get("pdf"):
                    urls[ref["pdf"]].add(key)
                if ref.get("cite"):
                    citations[ref["cite"]].add(key)
            cite = case.get("citation") or (refs[0].get("cite") if len(refs) == 1 else "")
            if cite:
                citations[cite].add(key)
            cases[key] = (case["name"], case["date"], case["docket"], cite, refs)
    return cases, citations, urls


def words(text):
    # Keep word order checks independent of typography and soft hyphens.
    text = unicodedata.normalize("NFKD", text.casefold()).replace("\u00ad", "")
    return re.findall(r"[a-z0-9]+", text)


def caption_agrees(name, text):
    # Use the leading name of each party; official office titles and et al.
    # frequently change, e.g. BOWERS, ATTORNEY GENERAL ... v. HARDWICK.
    parts = re.split(r"\s+v\.?(?:s\.)?\s+", name, maxsplit=1, flags=re.I)
    if len(parts) != 2:
        return False

    def normalize(part):
        part = re.sub(r"\bass['’]n\b", "association", part, flags=re.I)
        part = re.sub(r"\bthe\b", "", part, flags=re.I)
        part = re.sub(r"^\s*state of\s+", "", part, flags=re.I)
        standard = {"co": "company", "corp": "corporation", "inc": "incorporated",
                    "dept": "department", "assn": "association", "bd": "board"}
        return " ".join(standard.get(w, w) for w in words(part))

    def party(part):
        first_name = re.split(r"[,;]|\bet\s+(?:al|ux)\b", part, maxsplit=1, flags=re.I)[0]
        return normalize(first_name)

    def agrees(expected, printed):
        if f" {expected} " in f" {normalize(printed)} ":
            return True
        # Reports routinely abbreviate individuals to their surname. Accept
        # this only when the printed party is exactly that one name, with the
        # decision independently verified by citation, primary docket and date.
        short_name = party(printed)
        generic = {"company", "corporation", "board", "commission", "states",
                   "state", "county", "city", "department", "authority"}
        return (len(short_name) >= 3 and " " not in short_name and short_name not in generic
                and expected.endswith(" " + short_name))

    first, second = map(party, parts)
    if not first or not second:
        return False
    # Confirm each name on its own side of a caption's "v.", before boilerplate
    # identifying the lower court. This also works with wrapped printed captions.
    conflict = False
    for separator in re.finditer(r"\bv\.?(?=\s)", text, re.I):
        left = text[:separator.start()]
        right = re.split(r"(?im)^\s*(?:(?:certiorari|appeal|error)\s+to|on (?:petition for|exceptions to|application for))\b",
                         text[separator.end():], maxsplit=1)[0]
        if agrees(first, left) and agrees(second, right):
            return True
        # Only call a caption contradictory when the PDF gives a distinct,
        # short printed party with an unmistakably different name. Longer
        # captions, OCR near-matches, abbreviations and aliases remain open.
        for expected, printed in ((first, left), (second, right)):
            actual = party(printed)
            if (re.fullmatch(r"[a-z]{4,}", expected) and re.fullmatch(r"[a-z]{4,}", actual)
                    and SequenceMatcher(None, expected, actual).ratio() < 0.5):
                conflict = True
    if conflict:
        raise LinkConflict("Syllabus caption identifies a different named party")
    return False


def verify(key, item, index):
    cases, citations, urls = index
    if key not in cases:
        raise ValueError("Missing Atlas case")
    name, decided, docket, citation, refs = cases[key]
    match = assets.CITE.fullmatch(citation or "")
    if not match:
        raise ValueError("Missing U.S. Reports citation")
    if citations[citation] != {key}:
        raise LinkConflict("Shared U.S. Reports citation")
    volume, printed_page = match.groups()
    source = assets.GOV.format(volume, printed_page)
    source_id = f"USREPORTS-{volume}-{printed_page}"
    if len(urls[source]) > 1:
        raise LinkConflict("Shared official case PDF")
    if not any((r.get("pdf"), r.get("id"), r.get("cite")) == (source, source_id, citation) for r in refs):
        raise ValueError("Missing matching official case PDF")
    if (item.get("case"), item.get("source"), item.get("citation"), item.get("date")) != (
            key, source, citation, decided):
        raise LinkConflict("Extract identity disagrees with catalog")
    if not SHA.fullmatch(item.get("sha256") or ""):
        raise ValueError("Missing source PDF checksum")
    pages = item.get("pages")
    if not isinstance(pages, list) or not pages or not all(isinstance(p, str) for p in pages):
        raise ValueError("Missing PDF page text")
    # A cover sheet can shift the PDF page relative to the printed page.
    # A running "Syllabus" header alone also appears on continuation pages.
    printed = re.compile(r"(?m)^[ \t]*" + printed_page + r"[ \t]*$")
    openings = []
    for number, text in enumerate(pages, 1):
        heading = SYLLABUS.search(text[:350])
        if heading and printed.search(text[:350]):
            openings.append((number, text[heading.end():]))
    matches = []
    failure = "No syllabus heading with matching printed opening page"
    for number, front in openings:
        try:
            docket_text, decision_text = verify_heading(front.translate(DASHES), name, docket, decided)
        except LinkConflict:
            raise
        except ValueError as exc:
            if not matches and number == openings[0][0]:
                failure = str(exc)
            continue
        matches.append((number, docket_text, decision_text))
    if not matches:
        raise ValueError(failure)
    if len(matches) > 1:
        raise LinkConflict("Multiple verified opening pages in the same PDF")
    pdf_page, docket_text, decision_text = matches[0]
    evidence = (f"PDF p. {pdf_page}, printed p. {printed_page}, Syllabus; "
                f"case caption corroborated ({name}); {docket_text}; {decision_text}.")
    return dict(case_id=key, case_name=name, docket=docket, citation=citation, decision_date=decided,
                source_id=source_id, source_url=source, page=pdf_page, pdf_sha256=item["sha256"],
                evidence=evidence)


def verify_heading(front, name, docket, decided):
    docket_line = DOCKET.search(front)

    def docket_key(value):
        value = str(value).strip().translate(DASHES).lower()
        return re.sub(r",?\s+orig(?:inal)?\.?$", " orig", value)

    if not docket_line:
        raise ValueError("No readable docket in syllabus heading")
    short_header = front[:docket_line.start()]
    header_end = front[docket_line.end():docket_line.end() + 550]
    decision = DECIDED.search(header_end)
    if not decision:
        raise ValueError("Missing decision date in syllabus heading")
    try:
        month = MONTHS.index(decision[1].title()) + 1
        actual = date(int(decision[3]), month, int(decision[2])).isoformat()
    except ValueError:
        raise ValueError("Unrecognized decision date in syllabus heading") from None
    # A continuation page may repeat the initial printed page. A contradiction
    # must be in an identifiable dated case header before it can suppress a link.
    same_docket = docket_key(docket_line[1]) == docket_key(docket)
    try:
        same_caption = caption_agrees(name, short_header)
    except LinkConflict as exc:
        if same_docket and actual == decided:
            raise
        raise ValueError("Opening syllabus caption could not be corroborated") from exc
    if not same_caption:
        raise ValueError("Opening syllabus caption could not be corroborated")
    if not same_docket:
        raise LinkConflict(f"Opening syllabus docket differs: PDF {docket_line[1]}, Atlas {docket}")
    if actual != decided:
        raise LinkConflict(f"Syllabus decision date disagrees with catalog: PDF {actual}, Atlas {decided}")
    # Require content after the dateline so a damaged extract cannot qualify
    # from running headers and a caption alone.
    after = front[docket_line.end() + decision.end():]
    if len(words(after)) < 10:
        raise ValueError("No readable summary text after dateline")
    return docket_line[0].strip(), " ".join(decision[0].split())


def load_manifest(stage):
    manifest = stage / "progress.sqlite3"
    if not manifest.exists():
        if (stage / "opinions").is_dir():
            raise ValueError("Staged extracts exist without the PDF worker's progress.sqlite3")
        return {}
    uri = manifest.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=20)) as db:
        db.row_factory = sqlite3.Row
        return {r["id"]: r for r in db.execute(
            "SELECT id,citation,decided,url,status,flags,file_hash,pdf_hash FROM documents"
        )}


def conflicting_flags(row):
    return any(term in (row["flags"] or "") for term in ("shared citation", "identical PDF"))


def read_extract(key, data, stage, manifest):
    path = data / "opinions" / f"{key}.json"
    row = manifest.get(key)
    if row is None and not path.is_file():
        raise ValueError("Staged extract has no completed PDF worker manifest entry")
    if row is not None:
        if conflicting_flags(row):
            raise LinkConflict(row["flags"])
        if row["flags"] or row["status"] not in {"published", "extracted"}:
            raise ValueError(row["flags"] or "PDF worker state: " + row["status"])
        if row["status"] == "extracted":
            path = stage / "opinions" / f"{key}.json"
    raw = path.read_bytes()
    if row is not None and hashlib.sha256(raw).hexdigest() != row["file_hash"]:
        raise LinkConflict("Extract file disagrees with PDF worker checksum")
    item = json.loads(raw)
    if row is not None and (
            item.get("sha256"), item.get("citation"), item.get("date"), item.get("source")) != (
            row["pdf_hash"], row["citation"], row["decided"], row["url"]):
        raise LinkConflict("Extract identity disagrees with PDF worker manifest")
    return item


def collect(data, stage):
    index = catalog(data)
    manifest = load_manifest(stage)
    ids = {p.stem for folder in (stage / "opinions", data / "opinions")
           for p in folder.glob("*.json") if CASE_ID.fullmatch(p.stem)}
    ids.update(k for k, row in manifest.items()
               if row["status"] in {"published", "extracted"} or conflicting_flags(row))
    rows, review, hashes = {}, {}, defaultdict(set)
    for key in sorted(ids):
        try:
            if not CASE_ID.fullmatch(key) or key not in index[0]:
                raise ValueError("Unknown Atlas case ID in PDF extracts")
            item = read_extract(key, data, stage, manifest)
            if isinstance(item, dict) and SHA.fullmatch(item.get("sha256") or ""):
                hashes[item["sha256"]].add(key)
            rows[key] = verify(key, item, index)
        except (ValueError, KeyError, IndexError, TypeError, AttributeError, OSError) as exc:
            review[key] = (str(exc), int(isinstance(exc, LinkConflict)))
    for owners in hashes.values():
        if len(owners) > 1:
            for key in owners:
                rows.pop(key, None)
                review[key] = ("Identical PDF across case IDs", 1)
    return rows, review


def write_report(path, write):
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as folder:
        tmp = Path(folder) / path.name
        with tmp.open("w", encoding="utf-8", newline="") as f:
            write(f)
        tmp.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=assets.DATA)
    parser.add_argument("--stage", type=Path, default=DEFAULT_STAGE)
    parser.add_argument("--output", type=Path, required=True, help="Destination JSONL for verified links")
    parser.add_argument("--review", type=Path, help="Optional CSV of skipped case IDs and reasons")
    args = parser.parse_args()
    if args.review and args.review.resolve() == args.output.resolve():
        parser.error("--output and --review must be different files")
    rows, review = collect(args.catalog, args.stage)
    write_report(args.output, lambda f: f.writelines(json.dumps(r, ensure_ascii=False) + "\n"
                                                      for r in rows.values()))
    if args.review:
        def write_review(f):
            writer = csv.writer(f)
            writer.writerow(["case_id", "reason", "blocks_link"])
            writer.writerows((key, reason, block) for key, (reason, block) in sorted(review.items()))
        write_report(args.review, write_review)
    print(f"Verified {len(rows):,} official syllabus links; {len(review):,} extracts need checking.")
    for reason, count in Counter(reason for reason, _ in review.values()).most_common(10):
        print(f"  {count:,}  {reason}")


if __name__ == "__main__":
    main()
