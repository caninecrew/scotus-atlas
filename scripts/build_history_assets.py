"""Prepare the optional local portraits and searchable U.S. Reports documents.

Reads the existing public export. No database writes. Run again to resume.
Requires Python 3 and Poppler's pdftotext for searchable documents.
"""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CAT = ROOT / "docs/catalog"
DATA = CAT / "data"
START = """1953-069 1954-085 1895-271 1949-084 2013-065 2017-021
1967-043 1978-134 1975-081 2014-070 1985-144 1965-122""".split()
CITE = re.compile(r"(?<![\w.])(\d{1,3})\s+U\.?\s*S\.?\s+(\d{1,4})(?!\w)")
GOV = "https://www.govinfo.gov/content/pkg/USREPORTS-{0}/pdf/USREPORTS-{0}-{1}.pdf"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        temp = Path(folder) / path.name
        temp.write_bytes(data if isinstance(data, bytes) else
                         (json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n").encode())
        if not isinstance(data, bytes) and read(temp) != data:
            raise ValueError("Failed read-back")
        temp.replace(path)


def download(url, limit):
    time.sleep(.4)
    req = Request(url, headers={"User-Agent": "SCOTUS-Atlas/1.0 (+https://scotus.samuelrumbley.com/)"})
    with urlopen(req, timeout=35) as response:
        blob = response.read(limit + 1)
        if len(blob) > limit:
            raise ValueError("File exceeds preview size limit")
        return blob


def image_urls(resource):
    # LOC Prints and Photographs derivative directories.
    group, number = resource.split(".")
    if group == "cph":
        folder = "/".join(number[:n] + "0" * (len(number) - n) for n in (3, 4, 5))
    else:
        folder = number[:-2] + "00"
    for host in ["https://tile.loc.gov/storage-services", "https://cdn.loc.gov"]:
        for size in ("r", "v"):
            yield f"{host}/service/pnp/{group}/{folder}/{number}{size}.jpg"


def valid_image(data):
    return len(data) > 1500 and data.startswith(b"\xff\xd8\xff") and b"\xff\xd9" in data[-256:]


def portraits():
    refs = read(CAT / "presidential-portraits.json")
    if set(map(int, refs)) != set(range(1, 47)) - {24} or len(set(refs.values())) != 45:
        raise ValueError("President portrait identifier mismatch")
    seen = set()
    for number, ref in refs.items():
        path = CAT / "presidents" / (number + ".jpg")
        data = path.read_bytes() if path.exists() else b""
        if not valid_image(data):
            for url in image_urls(ref):
                try:
                    data = download(url, 6_000_000)
                    if valid_image(data):
                        break
                except OSError as exc:
                    print(number, url, exc, flush=True)
            if not valid_image(data):
                print("Portrait unavailable:", number, ref, flush=True)
                continue
        digest = sha256(data).hexdigest()
        if digest in seen:
            raise ValueError("Duplicate portrait for " + number)
        seen.add(digest)
        if not path.exists() or path.read_bytes() != data:
            write(path, data)
        print(f"{len(seen)}/45  {ref}", flush=True)
    return len(seen) == 45


def documents():
    """Limit the reader to one exact main citation and canonical GovInfo URL."""
    docs = {}
    by_cite = defaultdict(list)
    index = read(DATA / "index.json")
    for term in sorted({row[0][:4] for row in index}, reverse=True):
        for case_id, case in read(DATA / (term + ".json"))["cases"].items():
            official = case["official"]
            cite = case.get("citation") or (official[0].get("cite") if len(official) == 1 else "") or ""
            match = CITE.fullmatch(cite)
            if not match:
                continue
            key = " U.S. ".join(match.groups())
            by_cite[key].append((case_id, case["date"]))
            url = GOV.format(*match.groups())
            if any(o.get("cite") == cite and o.get("pdf") == url for o in case["official"]):
                docs[case_id] = (key, case["date"], url)
    return docs, by_cite


def extract(case_id, meta):
    cite, date, url = meta
    pdf = download(url, 45_000_000)
    if not pdf.startswith(b"%PDF-"):
        raise ValueError("Expected a GovInfo PDF")
    process = subprocess.run(["pdftotext", "-enc", "UTF-8", "-", "-"], input=pdf,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=100)
    pages = [re.sub(r"[\x00-\x08\x0b\x0e-\x1f]", "", p).strip() for p in process.stdout.decode().split("\f")]
    if pages and not pages[-1]:
        pages.pop()
    if not pages or sum(len(p) for p in pages) < 200:
        raise ValueError("No usable text layer")
    return {"case": case_id, "citation": cite, "date": date, "source": url,
            "sha256": sha256(pdf).hexdigest(), "pages": pages}


def index_documents(docs, by_cite):
    neighbors = defaultdict(list)
    total = 0
    for path in sorted((DATA / "opinions").glob("*.json")):
        item = read(path)
        a = path.stem
        if (item["case"] != a or docs.get(a) != (item["citation"], item["date"], item["source"])
                or not item["pages"]):
            raise ValueError(f"Review stale or invalid document {a}")
        total += 1
        seen = set()
        for page, text in enumerate(item["pages"], 1):
            for match in CITE.finditer(text):
                cite = " U.S. ".join(match.groups())
                targets = by_cite.get(cite, [])
                if len(targets) != 1:
                    continue
                b, date = targets[0]
                if not date or not item["date"] or date >= item["date"] or b in seen or a == b:
                    continue
                seen.add(b)
                edge = [a, b, page, cite]
                neighbors[a].append(edge)
                neighbors[b].append(edge)
    write(DATA / "references.json", {"documents": total, "neighbors": dict(neighbors)})
    print(f"Indexed {total} documents and {sum(map(len, neighbors.values()))//2} possible citations.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="Process all eligible PDFs, newest terms first")
    parser.add_argument("--limit", type=int, help="Maximum new PDF attempts this run")
    parser.add_argument("--case", action="append", dest="ids", help="Process a specific SCDB ID (repeatable)")
    parser.add_argument("--skip-portraits", action="store_true")
    parser.add_argument("--index-only", action="store_true")
    args = parser.parse_args()
    published = DATA / "references.json"
    if published.exists() and read(published).get("version") == 2:
        if not args.index_only and not args.skip_portraits:
            portraits()
        raise SystemExit("Reviewed PDF catalog active. Use stage_opinions.py and publish_pdf_review.py for opinion updates.")
    ok = args.index_only or args.skip_portraits or portraits()
    docs, by_cite = documents()
    print(f"{len(docs):,} canonical PDF links eligible for extraction.", flush=True)
    if not args.index_only:
        if not shutil.which("pdftotext"):
            raise SystemExit("Install poppler-utils on the VM and repeat this command.")
        ids = args.ids or (docs if args.all else START)
        attempts = 0
        for case_id in ids:
            if case_id not in docs:
                print("No exact PDF match:", case_id)
                ok = False
                continue
            path = DATA / "opinions" / (case_id + ".json")
            if path.exists():
                continue
            if args.limit is not None and attempts >= args.limit:
                break
            attempts += 1
            try:
                write(path, extract(case_id, docs[case_id]))
                print("Extracted", case_id, flush=True)
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                print("Review", case_id, exc, flush=True)
                ok = False
    index_documents(docs, by_cite)
    if not ok:
        raise SystemExit("Some assets need review. Successful downloads are retained. Rerun to retry.")


if __name__ == "__main__":
    main()
