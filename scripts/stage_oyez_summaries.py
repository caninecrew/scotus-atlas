"""Stage Oyez's case summaries against the Atlas catalog, retaining unresolved matches.

This reads the public catalog exported from SQLite and writes JSON Lines for import.
The cache and review report belong outside the published site.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from time import sleep
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.oyez.org"
SNAPSHOT_URL = ("https://raw.githubusercontent.com/gmalbert/supreme-court/"
                "cb1e3304017da551dafea6c231112a8335b18328/data/case_detail.parquet")
SNAPSHOT_SHA256 = "25d300e74724c6f0da6f9c874d78a3abacf73a05df4f87c96defeeccf444c92c"
TEXT_FIELDS = ("facts_of_the_case", "question", "conclusion", "description")
CASE_PATH = re.compile(r"https://api\.oyez\.org(/cases/[\w-]+/[\w.-]+)", re.ASCII)
CITATION = re.compile(r"([1-9]\d*)\s+U\.S\.\s+([1-9]\d*)")
DASHES = str.maketrans("‐‑‒–—−", "------")
GENERIC = set("""a an the and of for on in ex re rel v vs et al united states state commonwealth
    people america city county district town board agency commission department authority
    director secretary attorney general warden corporation company association trustee
    trustees petitioner respondent appellant appellee inc co llc corp ltd national federal
    california ohio alabama alaska arizona arkansas colorado connecticut delaware florida georgia
    hawaii idaho illinois indiana iowa kansas kentucky louisiana maine maryland massachusetts
    michigan minnesota mississippi missouri montana nebraska nevada new hampshire jersey
    mexico york north carolina dakota oklahoma oregon pennsylvania rhode island south
    tennessee texas utah vermont virginia washington west wisconsin wyoming""".split())
DECISION_DESCRIPTION = re.compile(
    r"^(?:a case in which )?the (?:supreme )?court (?:held|found|determined|ruled|decided"
    r"|upheld|struck down|affirmed|reversed|vacated|dismissed|concluded|clarified)\b", re.I
)


def norm_docket(value):
    if not isinstance(value, str):
        return ""
    value = re.sub(r"^no\.\s*", "", value.translate(DASHES).strip().lower())
    value = re.sub(r"\s+", "", value)
    return value if re.fullmatch(r"(?=.*\d)[a-z\d-]+", value) else ""


def title_words(name):
    normalized = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    return re.findall(r"[a-z]+|\d+", normalized.lower())


def titles_agree(left, right):
    a, b = title_words(left), title_words(right)
    if a and a == b:
        return True
    return bool({s for s in set(a).intersection(b) - GENERIC if len(s) > 2 and s.isalpha()})


def strict_title(name):
    words = " ".join(title_words(name))
    return re.sub(r"\s+", " ", re.sub(r"\bet al\b|\bthe\b", "", words)).strip()


class Paragraphs(HTMLParser):
    blocks = {"p", "div", "br", "li", "ul", "ol", "blockquote", "h1", "h2", "h3", "h4"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text = []
        self.paragraphs = []
        self.hidden = 0

    def flush(self):
        line = " ".join("".join(self.text).split())
        if line:
            self.paragraphs.append(line)
        self.text.clear()

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        if tag in self.blocks:
            self.flush()

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        if tag in self.blocks:
            self.flush()

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data)


def plain(value):
    parser = Paragraphs()
    parser.feed(value or "")
    parser.close()
    parser.flush()
    return "\n\n".join(parser.paragraphs)


def identity(source):
    path = CASE_PATH.fullmatch(source.get("href") or "")
    if not path or type(source.get("ID")) is not int or source["ID"] <= 0:
        raise ValueError("Invalid Oyez source ID or URL")
    dates = {datetime.fromtimestamp(ts, timezone.utc).date().isoformat()
             for item in source.get("timeline") or [] if item and item.get("event") == "Decided"
             for ts in item.get("dates") or [] if isinstance(ts, (int, float))}
    cite = source.get("citation") or {}
    citation = f"{cite.get('volume')} U.S. {cite.get('page')}"
    return dict(source_id=str(source["ID"]), source_url="https://www.oyez.org" + path[1],
                case_name=source.get("name") or "", citation=citation if CITATION.fullmatch(citation) else "",
                decision_date=next(iter(dates)) if len(dates) == 1 else "",
                oyez_volume=str(cite["volume"]) if cite.get("volume") is not None else None,
                oyez_page=str(cite["page"]) if cite.get("page") is not None else None,
                docket=str(source.get("docket_number") or ""))


def atomic_write(path, write):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as out:
        temp = Path(out.name)
        try:
            write(out)
            out.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def fetch(url):
    for attempt in range(3):
        pause = 2 ** attempt
        try:
            req = Request(url, headers={"User-Agent": "SCOTUS-Atlas/1.0 (scotus.samuelrumbley.com)"})
            with urlopen(req, timeout=30) as response:
                return json.load(response), response.headers.get("Link", "")
        except (TimeoutError, URLError) as err:
            if isinstance(err, HTTPError):
                if err.code != 429 and err.code < 500:
                    raise
                retry_after = err.headers.get("Retry-After", "")
                if retry_after.isdigit():
                    pause = max(pause, int(retry_after))
            if attempt == 2:
                raise
            sleep(pause)


def listings(cache, refresh):
    snapshot = cache / "listings.json"
    if snapshot.exists() and not refresh:
        return json.loads(snapshot.read_text(encoding="utf-8"))
    output = []
    page = 0
    while True:
        rows, links = fetch(f"{API}/cases?per_page=1000&page={page}")
        if not isinstance(rows, list):
            raise ValueError(f"Oyez returned an invalid listing on page {page}")
        output.extend(rows)
        if 'rel="next"' not in links:
            break
        if not rows:
            raise ValueError("Empty Oyez page with a next link")
        page += 1
    if not output or len(output) != len({r["ID"] for r in output}):
        raise ValueError("Incomplete or duplicate Oyez listing. Retry with --refresh.")
    atomic_write(snapshot, lambda out: json.dump(output, out, ensure_ascii=False))
    return output


def read_snapshot(path):
    """Use only the identified Oyez API mirror. The normal API path needs no packages."""
    if not path:
        return {}
    if sha256(path.read_bytes()).hexdigest() != SNAPSHOT_SHA256:
        raise ValueError(f"Snapshot checksum mismatch; expected the file at {SNAPSHOT_URL}")
    try:
        import duckdb
    except ImportError as error:
        raise SystemExit("Reading the optional .parquet snapshot requires duckdb.") from error
    fields = ("ID", "name", "href", "docket_number", "citation", "timeline", "oral_argument_audio", *TEXT_FIELDS)
    result = {}
    records = duckdb.read_parquet(str(path)).project(",".join(fields))
    for values in records.fetchall():
        record = dict(zip(fields, values))
        record["ID"] = int(record["ID"])
        for name in ("citation", "timeline", "oral_argument_audio"):
            record[name] = json.loads(record[name]) if record[name] else None
        if record["ID"] in result:
            raise ValueError(f"Duplicate Oyez ID in snapshot: {record['ID']}")
        result[record["ID"]] = record
    return result


def decision_match(atlas, counts, evidence):
    citation = evidence["citation"]
    if not citation:
        return None, "Oyez has no final U.S. Reports citation"
    candidates = atlas.get(citation, [])
    if len(candidates) != 1 or counts[citation] != 1:
        return None, "Citation missing or nonunique in Atlas or Oyez"
    case, caption, date, docket, _ = candidates[0]
    if not evidence["decision_date"] or evidence["decision_date"] != date:
        return None, "Decision date missing, ambiguous or different"
    if not norm_docket(evidence["docket"]) or norm_docket(evidence["docket"]) != norm_docket(docket):
        return None, "Primary docket missing or different"
    if not titles_agree(caption, evidence["case_name"]):
        return None, "Caption lacks a corroborating party"
    return case, None


PLAYER = re.compile(r"https://apps\.oyez\.org/player/#/[\w-]+/oral_argument_audio/([1-9]\d*)")


def local_documents(catalog_path, case_ids):
    """Collect all owners so a citation, official document or audio cannot identify two cases."""
    candidates = {}
    media_owners = defaultdict(set)
    granule_owners = defaultdict(set)
    for term in sorted({case_id[:4] for case_id in case_ids}):
        terms = json.loads((catalog_path.parent / f"{term}.json").read_text(encoding="utf-8"))
        for case_id, entry in terms["cases"].items():
            sessions = []
            for date, _, url in entry.get("sessions", []):
                media = PLAYER.fullmatch(url or "")
                if media:
                    media_owners[media[1]].add(case_id)
                    sessions.append((media[1], date))
            documents = entry.get("official", [])
            for document in documents:
                granule_owners[document["id"]].add(case_id)
            if len(documents) == 1 and sessions:
                doc = documents[0]
                cite = CITATION.fullmatch(doc.get("cite") or "")
                if not cite or (entry.get("citation") and entry["citation"] != cite[0]):
                    continue
                granule = f"USREPORTS-{cite[1]}-{cite[2]}"
                if doc.get("id") != granule:
                    continue
                if doc.get("pdf") != f"https://www.govinfo.gov/content/pkg/USREPORTS-{cite[1]}/pdf/{granule}.pdf":
                    continue
                candidates[case_id] = (cite[0], granule, sessions)
    return candidates, media_owners, granule_owners


def audio_match(info, detail, case, documents, atlas):
    candidates, media_owners, granule_owners = documents
    if case not in candidates:
        return None
    citation, granule, sessions = candidates[case]
    if len(atlas[citation]) != 1 or granule_owners[granule] != {case}:
        return None
    volume, page = CITATION.fullmatch(citation).groups()
    if info["oyez_volume"] not in ("", None, volume) or info["oyez_page"] not in ("", None, page):
        return None
    days = {datetime.fromtimestamp(ts, timezone.utc).date().isoformat()
            for event in detail.get("timeline") or [] if event and event.get("event") in ("Argued", "Reargued")
            for ts in event.get("dates") or [] if isinstance(ts, (int, float))}
    media = set()
    for row in detail.get("oral_argument_audio") or []:
        if not row or not str(row.get("id") or "").isdigit():
            continue
        if row.get("href") != f"{API}/case_media/oral_argument_audio/{row['id']}":
            continue
        match = re.search(r"\b([A-Za-z]+ \d{1,2}, \d{4})\b", row.get("title") or "")
        if match:
            try:
                when = datetime.strptime(match[1], "%B %d, %Y").date().isoformat()
            except ValueError:
                continue
            media.add((str(row["id"]), when))
    for media_id, date in sorted(sessions):
        if (media_id, date) in media and media_owners[media_id] == {case} and date in days:
            return dict(match_method="official_citation_and_audio", citation=citation,
                        official_granule_id=granule, audio_id=media_id, argument_date=date,
                        audio_url=f"{API}/case_media/oral_argument_audio/{media_id}")
    return None


def stage(args):
    if args.cached_only and not (args.cache / "listings.json").is_file():
        raise ValueError("--cached-only needs a prior listings.json snapshot")
    rows = listings(args.cache, args.refresh)
    mirror = read_snapshot(args.snapshot)
    evidence = {r["ID"]: identity(r) for r in rows}
    if len(evidence) != len(rows):
        raise ValueError("Duplicate Oyez source ID")
    counts = Counter(item["citation"] for item in evidence.values() if item["citation"])
    atlas = defaultdict(list)
    catalog = json.loads(args.catalog.read_text(encoding="utf-8"))
    by_event = defaultdict(list)
    for case in catalog:
        by_event[case[2], norm_docket(case[3])].append(case)
        for cite in set(case[4]):
            if CITATION.fullmatch(cite):
                atlas[cite].append(case)
    documents = local_documents(args.catalog, [case[0] for case in catalog])
    source_events = Counter((info["decision_date"], norm_docket(info["docket"]))
                            for info in evidence.values())
    matched = defaultdict(list)
    review = []
    for row in rows:
        info = evidence[row["ID"]]
        case, reason = decision_match(atlas, counts, info)
        possibles = [x[0] for x in atlas.get(info["citation"], [])]
        if not info["citation"]:
            event = (info["decision_date"], norm_docket(info["docket"]))
            event_candidates = by_event.get(event, [])
            possibles = [x[0] for x in event_candidates]
            if (all(event) and source_events[event] == 1 and len(event_candidates) == 1
                    and strict_title(info["case_name"])
                    and strict_title(info["case_name"]) == strict_title(event_candidates[0][1])
                    and event_candidates[0][0] in documents[0]):
                case = event_candidates[0][0]
            else:
                reason = "Incomplete Oyez citation; cannot corroborate a unique date, docket, caption and official report"
        if case:
            matched[case].append(row)
        else:
            review.append(dict(**info, reason=reason, candidates=sorted(possibles)))
    queue = []
    for case, source in sorted(matched.items()):
        if len(source) == 1:
            queue.append((case, source[0]))
        else:
            for row in source:
                review.append(dict(**evidence[row["ID"]], reason="Multiple Oyez decisions for the Atlas case",
                                   candidates=[case]))

    def read_detail(pair):
        case, listing = pair
        info = evidence[listing["ID"]]
        path = args.cache / "detail" / f"{info['source_id']}.json"
        retrieval_mode = "oyez_api"

        def unresolved(reason):
            return None, dict(**info, reason=reason, candidates=[case])

        if path.exists() and not args.refresh:
            detail = json.loads(path.read_text(encoding="utf-8"))
        elif listing["ID"] in mirror:
            detail = mirror[listing["ID"]]
            retrieval_mode = "pinned_oyez_snapshot"
            if any(plain(detail.get(k)) != plain(listing.get(k)) for k in ("question", "description")):
                return unresolved("Archived Oyez editorial fields disagree with Oyez's current listing")
        elif args.cached_only:
            return unresolved("Detail outside the current cached sample")
        else:
            try:
                detail, _ = fetch(listing["href"])
                if identity(detail) != info:
                    return unresolved("Source detail and listing disagree")
            except (TimeoutError, URLError, ValueError) as err:
                return unresolved(f"Oyez detail could not be verified ({type(err).__name__}): {err}")
            atomic_write(path, lambda out: json.dump(detail, out, ensure_ascii=False))
        if identity(detail) != info:
            return unresolved("Source detail and listing disagree")
        verify = {"match_method": "oyez_citation"}
        if not info["citation"]:
            verify = audio_match(info, detail, case, documents, atlas)
            if not verify:
                return unresolved("Incomplete Oyez citation; no unique, consistent official citation and dated audio match")
        conclusion = plain(detail.get("conclusion"))
        if len(conclusion.split()) < 10 or not re.search(r"[.!?][’”\")\]]*\s*$", conclusion):
            return unresolved("Oyez has no complete substantive conclusion")
        description = plain(detail.get("description"))
        summary = description if (DECISION_DESCRIPTION.match(description)
                                  and description.endswith(".") and "?" not in description) else ""
        raw_fields = json.dumps([detail.get(k) for k in TEXT_FIELDS], ensure_ascii=False,
                                separators=(",", ":")).encode("utf-8")
        direct = retrieval_mode == "oyez_api"
        return dict(case_id=case, **(info | verify), facts=plain(detail.get("facts_of_the_case")),
                    question=plain(detail.get("question")), conclusion=conclusion, summary=summary,
                    retrieval_mode=retrieval_mode, retrieved_from=listing["href"] if direct else SNAPSHOT_URL,
                    snapshot_sha256=None if direct else SNAPSHOT_SHA256,
                    source_text_sha256=sha256(raw_fields).hexdigest()), None

    published = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for record, unresolved in pool.map(read_detail, queue):
            if record:
                published.append(record)
            else:
                review.append(unresolved)

    def write_lines(path, records):
        def write(out):
            for row in records:
                out.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
        atomic_write(path, write)

    write_lines(args.review, sorted(review, key=lambda row: row["source_id"]))
    write_lines(args.out, published)
    print(f"{len(rows):,} Oyez source records; {len(published):,} staged summaries; {len(review):,} held out.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=ROOT / "docs/catalog/data/index.json")
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="Verified decision matches, JSON Lines")
    parser.add_argument("--review", type=Path, required=True, help="Unresolved Oyez records, JSON Lines")
    parser.add_argument("--snapshot", type=Path, help="Optional pinned Oyez detail mirror (requires duckdb)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--cached-only", action="store_true", help="Only use existing cached index and details")
    mode.add_argument("--refresh", action="store_true", help="Refresh source metadata and all matched details")
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=4, metavar="1..8")
    args = parser.parse_args()
    if args.out.resolve() == args.review.resolve():
        parser.error("--out and --review must be different files")
    if args.snapshot and not args.cached_only:
        parser.error("--snapshot requires --cached-only; omit both to query Oyez directly")
    stage(args)


if __name__ == "__main__":
    main()
