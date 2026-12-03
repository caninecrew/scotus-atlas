"""Import sourced reader material into Atlas SQLite and rebuild the case-page sidecars."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
import csv
import hashlib
import fcntl
from datetime import date
import json
import os
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
from typing import NamedTuple
from urllib.parse import urlsplit

from stage_oyez_summaries import DECISION_DESCRIPTION, PLAYER, SNAPSHOT_SHA256, SNAPSHOT_URL, norm_docket, strict_title, title_words, titles_agree


TABLE = "case_reader_sources"
SCHEMA = f"""CREATE TABLE IF NOT EXISTS {TABLE} (
    case_id INTEGER NOT NULL REFERENCES cases(id),
    kind TEXT NOT NULL CHECK (kind IN ('oyez','official')),
    source_id TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    PRIMARY KEY (case_id, kind),
    UNIQUE (kind, source_id)
)"""
TEXT_FIELDS = ("summary", "facts", "question", "conclusion")


HOLD_TABLE = "case_reader_source_holds"
HOLD_SCHEMA = f"""CREATE TABLE IF NOT EXISTS {HOLD_TABLE} (
    case_key TEXT NOT NULL, kind TEXT NOT NULL, reason TEXT NOT NULL, evidence_json TEXT NOT NULL,
    PRIMARY KEY (case_key,kind)
)"""


class Case(NamedTuple):
    id: int
    decided: str
    docket: str
    name: str
    citation: tuple | None


class Catalog(NamedTuple):
    cases: dict
    owners: dict
    official: dict
    decisions: dict
    audio: dict


def citation(value):
    match = re.fullmatch(r"(\d+)\s*U\.?\s*S\.?\s+(\d+)", (value or "").strip(), re.I)
    return (int(match[1]), int(match[2])) if match else None


def catalog(db):
    cases, owners, decisions = {}, defaultdict(set), defaultdict(set)
    for row in db.execute("""
            SELECT cs.source_case_id, c.id, c.decision_date, c.docket_number, c.reporter_citation, c.case_name
            FROM cases c JOIN case_sources cs ON c.id=cs.case_id
            JOIN sources s ON s.source_id=cs.source_id WHERE s.release_id LIKE 'SCDB%'"""):
        key, case_id, decided, number, cite, caption = row
        if key in cases or not re.fullmatch(r"\d{4}-\d+", key):
            raise ValueError(f"Nonunique or invalid Atlas case identifier: {key}")
        cases[key] = Case(case_id, decided, number, caption, citation(cite))
        decisions[decided,norm_docket(number)].add(case_id)
        if citation(cite):
            owners[citation(cite)].add(case_id)
    if not cases or len({row.id for row in cases.values()}) != len(cases):
        raise ValueError("The Atlas database needs a unique SCDB identity for each linked case.")
    official = defaultdict(set)
    for case_id, source_id, cite, url in db.execute("""
            SELECT atlas_case_id,granule_id,reporter_citation,pdf_url FROM research_official_opinions
            WHERE atlas_match_status='Matched' AND atlas_case_id IS NOT NULL"""):
        if citation(cite):
            owners[citation(cite)].add(case_id)
            official[case_id].add((source_id, citation(cite), url))
    audio = defaultdict(set)
    for case_id, day, url in db.execute("""
            SELECT atlas_case_id,argument_date,transcript_url FROM research_arguments
            WHERE atlas_match_status='Matched' AND atlas_case_id IS NOT NULL"""):
        match = PLAYER.fullmatch(url or "")
        if match:
            audio[match[1]].add((case_id, day))
    return Catalog(cases, owners, official, decisions, audio)


def named_sides(name):
    """Preserve caption order; normalize common legal forms and spelling variants only."""
    parts = re.split(r"\s+v(?:s)?\.?\s+", name or "", flags=re.I)
    if len(parts) != 2:
        return None
    forms = {"corp": "corporation", "inc": "incorporated", "co": "company", "assn": "association",
             "dept": "department", "bd": "board", "comm": "commission", "intl": "international"}
    result = []
    for part in parts:
        for pattern, expansion in ((r"\bF\.?C\.?C\.?\b","Federal Communications Commission"),
                                   (r"\bI\.?R\.?S\.?\b","Internal Revenue Service"),
                                   (r"\bF\.?D\.?I\.?C\.?\b", "Federal Deposit Insurance Corporation")):
            part = re.sub(pattern, expansion, part)
        part = re.sub(r"\bint['’]l\b","international",part,flags=re.I)
        part = re.sub(r"\bL\.\s*P\.","LP",part,flags=re.I)
        part = re.sub(r"\bL\.\s*L\.\s*C\.","LLC",part,flags=re.I)
        part = re.sub(r"\bU\.\s*S\.","United States",part,flags=re.I)
        part = re.sub(r"\bet\s+al\.?\b", "", part, flags=re.I).replace("&", " and ")
        part = re.sub(r"\bU\.\s*S\.(?=\s|$)", "United States", part, flags=re.I)
        part = re.sub(r"\bL\.\s*P\.(?=\s|$)", "LP", part, flags=re.I)
        part = re.sub(r"\bAss['’]n\b", "Association", part, flags=re.I)
        words = [forms.get(w,w) for w in title_words(part) if w != "the"]
        if not words:
            return None
        result.append(words)
    return result


def same_ordered_parties(atlas, source):
    left, right = named_sides(atlas), named_sides(source)
    if not left or not right:
        return False
    for a, b in zip(left, right):
        short, long = sorted((a,b), key=len)
        if short == long:
            continue
        if short in (["state"], ["states"], ["board"], ["commission"], ["company"], ["corporation"]):
            return False
        if f" {' '.join(short)} " not in f" {' '.join(long)} ":
            return False
    return True


def verify_decision_event(row, case, catalog_data):
    """A dated argument is only corroboration for a separately identified decided case."""
    key = case.decided, norm_docket(case.docket)
    if (not key[1] or catalog_data.decisions[key] != {case.id} or
            not same_ordered_parties(case.name, row["case_name"])):
        raise ValueError("missing unique decision date, docket and ordered caption")
    source_doc = row["source_id"]
    api = "https://api.oyez.org" + urlsplit(row["source_url"]).path
    if (row.get("decision_event_url") != api or row.get("decision_event") != "Decided"
            or row.get("oyez_event_owner_ids") != [source_doc]):
        raise ValueError("missing unique Oyez decision-event evidence")
    present = {c for _,c,_ in catalog_data.official.get(case.id, set())}
    if case.citation:
        present.add(case.citation)
    matched = citation(row["citation"])
    court = row["match_method"] == "court_opinions_index_decision"
    if bool(row["citation"]) != bool(matched) or (present or not court) and present != ({matched} if matched else set()):
        raise ValueError("reported citation conflicts with Atlas/official metadata")
    if matched and (catalog_data.owners.get(matched,set()) - {case.id} or (not court and not present)):
        raise ValueError("ambiguous U.S. Reports citation for decision event")
    source_cite = (str(row["oyez_volume"] or ""), str(row["oyez_page"] or ""))
    if matched and any(piece and piece != str(num) for piece,num in zip(source_cite, matched)):
        raise ValueError("partial Oyez citation conflicts with reported citation")
    method = row["match_method"]
    if court:
        html = row.get("court_index_url","")
        pdf = row.get("court_opinion_url","")
        term = row["case_id"][:4]
        if (row.get("court_decided") != case.decided or norm_docket(row.get("court_docket")) != key[1]
                or not same_ordered_parties(row["case_name"], row.get("court_caption"))
                or html != "https://www.supremecourt.gov/opinions/slipopinion/" + term[2:]
                or not re.fullmatch(r"https://www\.supremecourt\.gov/opinions/[\w./%-]+\.pdf(?:#page=[1-9]\d*)?",pdf,re.I)
                or "/../" in pdf or not re.fullmatch(r"[a-f0-9]{64}",row.get("court_index_sha256",""))
                or row["citation"] != row.get("court_citation")
                or not row.get("court_opinion_row_sha256")):
            raise ValueError("invalid official Court opinion table evidence")
        official_fields = [row[k] for k in ("court_index_url","court_decided","court_docket","court_caption",
                                             "court_citation","court_opinion_url")]
        digest = hashlib.sha256(json.dumps(official_fields,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
        if digest != row["court_opinion_row_sha256"]:
            raise ValueError("official Court opinion row fingerprint differs")
    elif method == "oyez_linked_report_decision":
        if not matched or row.get("oyez_linked_report_url") != (
                f"https://supreme.justia.com/cases/federal/us/{matched[0]}/{matched[1]}/"):
            raise ValueError("Oyez outbound reported-decision URL differs from Atlas")
    else:
        audio = str(row.get("audio_id", ""))
        day = row.get("argument_date")
        if (not audio.isdecimal() or not day or day > case.decided
                or row.get("audio_url") != "https://api.oyez.org/case_media/oral_argument_audio/" + audio
                or row.get("oyez_audio_owner_ids") != [source_doc]
                or catalog_data.audio.get(audio) != {(case.id, day)}):
            raise ValueError("Oyez argument ID or date is absent, shared or conflicts with Atlas")


def verify(kind, row, catalog_data):
    cases, owners, official = catalog_data.cases, catalog_data.owners, catalog_data.official
    key = row["case_id"]
    case = cases.get(key)
    if case is None or case.decided != row["decision_date"]:
        raise ValueError("Atlas case ID or decision date differs")
    day = date.fromisoformat(row["decision_date"])
    if day.isoformat() != row["decision_date"]:
        raise ValueError("decision date must use YYYY-MM-DD")
    cite = citation(row["citation"])
    expanded_event = kind == "oyez" and row.get("match_method") in {
        "oyez_linked_report_decision", "oyez_dated_decision_and_audio", "court_opinions_index_decision"}
    if not expanded_event and (not cite or owners.get(cite) != {case.id}):
        raise ValueError("U.S. Reports citation is missing, ambiguous or belongs to another case")
    url = row["source_url"]
    number = row["source_id"]
    if not isinstance(number, str) or not number.strip():
        raise ValueError("empty source identifier")
    if kind == "oyez":
        parts = urlsplit(url)
        if (parts.scheme != "https" or parts.netloc != "www.oyez.org"
                or parts.query or parts.fragment or not number.isdecimal()
                or not re.fullmatch(r"/cases/[\w-]+/[\w.-]+", parts.path)
                or ".." in parts.path):
            raise ValueError("invalid Oyez case URL or source ID")
        if not norm_docket(case.docket) or norm_docket(case.docket) != norm_docket(row["docket"]):
            raise ValueError("primary docket differs from Atlas")
        if not all(isinstance(row.get(k), str) for k in TEXT_FIELDS):
            raise ValueError("invalid Oyez text fields")
        overview_only = (row.get("text_basis") == "source_decision_overview" and
                         DECISION_DESCRIPTION.match(row["summary"]) and
                         row["summary"].strip().endswith(".") and "?" not in row["summary"])
        if not (row["conclusion"].strip() or overview_only) or not (titles_agree(case.name, row["case_name"])
                or expanded_event and same_ordered_parties(case.name, row["case_name"])):
            raise ValueError("missing Oyez conclusion or mismatched caption")
        if not re.fullmatch(r"[a-f0-9]{64}", row["source_text_sha256"]):
            raise ValueError("missing Oyez source text fingerprint")
        expected = {"oyez_api": ("https://api.oyez.org" + parts.path, None),
                    "pinned_oyez_snapshot": (SNAPSHOT_URL, SNAPSHOT_SHA256)}
        if (row["retrieval_mode"] not in expected or
                (row["retrieved_from"],row["snapshot_sha256"]) != expected[row["retrieval_mode"]]):
            raise ValueError("unrecognized source for Oyez text")
        method = row["match_method"]
        source_cite = (str(row["oyez_volume"] or ""), str(row["oyez_page"] or ""))
        if expanded_event:
            verify_decision_event(row, case, catalog_data)
        elif method == "oyez_citation":
            if source_cite != tuple(map(str, cite)):
                raise ValueError("Oyez reporter volume or page conflicts with the matched citation")
        elif method == "official_citation_and_audio":
            if (case.citation not in (None, cite) or any(piece and piece != str(num) for piece, num in zip(source_cite, cite))
                    or catalog_data.decisions[case.decided,norm_docket(case.docket)] != {case.id}
                    or not strict_title(case.name) or strict_title(case.name) != strict_title(row["case_name"])):
                raise ValueError("inconsistent official citation, caption or decision identity")
            granule = f"USREPORTS-{cite[0]}-{cite[1]}"
            pdf = f"https://www.govinfo.gov/content/pkg/USREPORTS-{cite[0]}/pdf/{granule}.pdf"
            if row["official_granule_id"] != granule or official.get(case.id) != {(granule, cite, pdf)}:
                raise ValueError("missing or ambiguous official report for audio-corroborated decision")
            if (row["audio_url"] != "https://api.oyez.org/case_media/oral_argument_audio/" + row["audio_id"]
                    or catalog_data.audio.get(row["audio_id"]) != {(case.id, row["argument_date"])}):
                raise ValueError("oral argument recording or argument date conflicts with Atlas")
        else:
            raise ValueError("unknown Oyez decision matching method")
        return dict(url=url, **{k: row[k] for k in TEXT_FIELDS if row[k]})
    if not case.docket or case.docket != row["docket"] or case.name != row["case_name"]:
        raise ValueError("syllabus evidence was verified against a different docket or caption")
    volume, page = cite
    if (not re.fullmatch(fr"USREPORTS-{volume}-{page}(?:-[0-9]+)?", number)
            or url != f"https://www.govinfo.gov/content/pkg/USREPORTS-{volume}/pdf/{number}.pdf"
            or (number, cite, url) not in official.get(case.id, ())):
        raise ValueError("official PDF has no matching Atlas source record")
    if (type(row["page"]) is not int or row["page"] < 1
            or not re.fullmatch(r"[0-9a-f]{64}", row["pdf_sha256"])
            or not isinstance(row["evidence"], str) or not row["evidence"].strip()):
        raise ValueError("missing or invalid page, document fingerprint or supporting evidence")
    return {"url": url, "page": row["page"]}


def inputs(paths, conflicts):
    rows = {}
    for path in paths:
        with path.open(encoding="utf-8") as stream:
            for line_no, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                row = json.loads(line)
                key = row["case_id"]
                old = rows.get(key)
                identity = ("source_id", "source_url", "decision_date", "citation", "page",
                            "pdf_sha256", "source_text_sha256")
                if old and any(old.get(k) != row.get(k) for k in identity):
                    conflicts[key] = (f"conflicting records in supplied batches ({path.name}:{line_no})",
                                      {"first": old, "second": row})
                rows[key] = row
    return rows


def official_holds(paths):
    holds = {}
    for path in paths:
        with path.open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                if row["blocks_link"].lower() in ("1", "true"):
                    holds[row["case_id"]] = (row["reason"], row)
    return holds


def json_bytes(data):
    return (json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
               + "\n").encode("utf-8")


def export_files(out, terms):
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as tmp:
        stage = Path(tmp)
        for term, rows in sorted(terms.items()):
            (stage / (term + ".json")).write_bytes(json_bytes(rows))
        (stage / "terms.json").write_bytes(json_bytes(sorted(terms)))
        # Every advertised term exists before a reader can see the new manifest.
        for name in [*(t + ".json" for t in sorted(terms)), "terms.json"]:
            target = out / name
            if not target.exists() or target.read_bytes() != (stage / name).read_bytes():
                os.replace(stage / name, target)
        for path in out.glob("[0-9][0-9][0-9][0-9].json"):
            if path.stem not in terms:
                path.unlink()


@contextmanager
def publication_lock(out, check):
    if check:
        yield
        return
    out.mkdir(parents=True, exist_ok=True)
    fd = os.open(out, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def apply_batch(db, kind, incoming, conflicts, catalog_data, installed, check, review):
    records, stored_ids, holds = {}, {}, {}
    if db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (HOLD_TABLE,)).fetchone():
        for key, reason, evidence in db.execute(f"SELECT case_key,reason,evidence_json FROM {HOLD_TABLE} WHERE kind=?", (kind,)):
            holds[key] = (reason, json.loads(evidence))
    holds.update(conflicts)
    if installed:
        for case_id, encoded in db.execute(
                f"SELECT case_id,evidence_json FROM {TABLE} WHERE kind=?", (kind,)):
            row = json.loads(encoded)
            records[row["case_id"]] = row
            stored_ids[row["case_id"]] = case_id
    owners = {row["source_id"]: key for key, row in records.items()}
    batch_counts = Counter(row["source_id"] for row in incoming.values())
    for key, row in incoming.items():
        if key in conflicts:
            continue
        try:
            verify(kind, row, catalog_data)
            case_id = catalog_data.cases[key].id
            if stored_ids.get(key, case_id) != case_id:
                raise ValueError("stored internal Atlas identity changed")
            if batch_counts[row["source_id"]] > 1 or owners.get(row["source_id"], key) != key:
                raise ValueError("source ID assigned to multiple Atlas cases")
            if key in records and records[key]["source_id"] != row["source_id"]:
                raise ValueError("another source record is already linked to this case and provider")
        except (TypeError, ValueError, KeyError) as exc:
            holds[key] = (str(exc), row)
            continue
        if key in holds:
            del holds[key]
            if not check:
                db.execute(f"DELETE FROM {HOLD_TABLE} WHERE case_key=? AND kind=?", (key,kind))
        if row != records.get(key) and not check:
            db.execute(f"""INSERT INTO {TABLE}(case_id,kind,source_id,evidence_json)
                       VALUES (?,?,?,?) ON CONFLICT(case_id,kind) DO UPDATE SET
                       evidence_json=excluded.evidence_json""",
                       (case_id, kind, row["source_id"], json.dumps(row, ensure_ascii=False, sort_keys=True)))
        records[key] = row
        stored_ids[key] = case_id

    for key, (reason, evidence) in holds.items():
        if not check:
            db.execute(f"""INSERT INTO {HOLD_TABLE} VALUES (?,?,?,?) ON CONFLICT(case_key,kind)
                       DO UPDATE SET reason=excluded.reason,evidence_json=excluded.evidence_json
                       WHERE reason!=excluded.reason OR evidence_json!=excluded.evidence_json""",
                       (key,kind,reason,json.dumps(evidence,ensure_ascii=False,sort_keys=True)))
        review.append([kind,key,evidence.get("source_id"),evidence.get("source_url"),reason])
    public = {}
    hashes = Counter(row["pdf_sha256"] for row in records.values()) if kind == "official" else {}
    for key, row in records.items():
        if key in holds:
            continue
        try:
            if key not in catalog_data.cases or stored_ids[key] != catalog_data.cases[key].id:
                raise ValueError("stored internal Atlas identity changed")
            if kind == "official" and hashes[row["pdf_sha256"]] != 1:
                raise ValueError("identical official PDF attached to multiple Atlas cases")
            public[key] = verify(kind, row, catalog_data)
        except (TypeError, ValueError, KeyError) as exc:
            review.append([kind, key, row.get("source_id"), row.get("source_url"), str(exc)])
    return public


def run(args):
    conflicts = {"oyez": {}, "official": official_holds(args.official_review)}
    staged = {kind: inputs(getattr(args, kind), conflicts[kind]) for kind in conflicts}
    uri = args.db.resolve().as_uri() + ("?mode=ro" if args.check else "?mode=rw")
    terms = defaultdict(dict)
    review = []
    counts = {}
    with publication_lock(args.out, args.check), closing(sqlite3.connect(uri, uri=True, timeout=60)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN" if args.check else "BEGIN IMMEDIATE")
        catalog_data = catalog(db)
        installed = db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (TABLE,)).fetchone()
        if not args.check:
            db.execute(SCHEMA)
            db.execute(HOLD_SCHEMA)
        for kind, incoming in staged.items():
            public = apply_batch(db, kind, incoming, conflicts[kind], catalog_data, installed, args.check, review)
            counts[kind] = len(public)
            for key, item in public.items():
                terms[key[:4]].setdefault(key, {})[kind] = item
        if not args.check:
            db.commit()
            # SQLite is authoritative. Rerunning without input recovers an interrupted export.
            export_files(args.out, terms)
        if args.review:
            args.review.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=args.review.parent) as tmp:
                report = Path(tmp) / "review.csv"
                with report.open("w", newline="", encoding="utf-8") as stream:
                    writer = csv.writer(stream)
                    writer.writerow(("kind", "case_id", "source_id", "source_url", "reason"))
                    writer.writerows(review)
                os.replace(report, args.review)
    print(f"{'Checked' if args.check else 'Exported'} {sum(map(len, terms.values())):,} distinct cases: "
          f"{counts['oyez']:,} Oyez summaries; {counts['official']:,} official links; "
          f"{len(review):,} source records withheld.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/atlas.sqlite3"))
    parser.add_argument("--oyez", type=Path, action="append", default=[], help="verified JSONL batch")
    parser.add_argument("--official", type=Path, action="append", default=[], help="verified PDF links JSONL")
    parser.add_argument("--official-review", type=Path, action="append", default=[],
                        help="retain explicit conflicts from a syllabus verification CSV")
    parser.add_argument("--out", type=Path, default=Path("docs/catalog/data/case-summaries"))
    parser.add_argument("--review", type=Path, help="write private CSV of withheld records")
    parser.add_argument("--check", action="store_true", help="validate without writing the database or website")
    run(parser.parse_args())


if __name__ == "__main__":
    main()
