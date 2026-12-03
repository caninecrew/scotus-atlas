"""Corroborate unresolved research records against individual SCDB docket rows."""
import csv
import json
import re
import unicodedata
from collections import defaultdict
from datetime import date
from functools import lru_cache
from pathlib import Path

from pilot_case_matches import REVIEWED_MATCH_TYPES, TABLES

ABBREVIATIONS = {
    "co": "company", "corp": "corporation", "inc": "incorporated", "dept": "department",
    "assn": "association", "commn": "commission", "intl": "international", "natl": "national",
    "bros": "brothers", "ltd": "limited", "mfg": "manufacturing", "ry": "railway", "rr": "railroad",
}
ROLE = re.compile(r",\s*(?:warden|executor|executrix|administrator|receiver|trustee|secretary|superintendent|"
                  r"commissioner|collector|sheriff|attorney general|director|governor|individually|doing business as)\b")
FIELDS = ("caseName", "usCite", "dateDecision", "term", "docket", "docketId", "dateArgument", "dateRearg")


@lru_cache(maxsize=65536)
def parties(name):
    name = unicodedata.normalize("NFKC", name or "").casefold().replace("’", "'")
    name = re.split(r",\s*\d+\s+u\.?\s*s\.?\s+", name, maxsplit=1)[0]
    name = re.split(r"\s+(?:certiorari to the|on appeal from the)\b", name, maxsplit=1)[0]
    sides = re.split(r"\s+(?:v\.?|vs\.?|versus)\s+", name)
    if len(sides) != 2:
        return ()
    result = []
    for side in sides:
        # Remove a capacity explicitly introduced by a comma; never use substrings of party names.
        side = ROLE.split(side, maxsplit=1)[0]
        side = re.sub(r"\bet\s+al\b[.,\s]*$", "", side)
        side = side.replace("'", "").replace(".", "").replace("&", " and ")
        tokens = [ABBREVIATIONS.get(t, t) for t in re.findall(r"[^\W_]+", side)]
        if tokens[:1] == ["the"]:
            tokens = tokens[1:]
        if not tokens:
            return ()
        result.append(" ".join(tokens))
    return tuple(result)


@lru_cache(maxsize=65536)
def reporter(value):
    match = re.fullmatch(r"(\d+)\s*U\.?\s*S\.?\s+(\d+)", (value or "").strip(), re.I)
    return (match[1], match[2]) if match else None


@lru_cache(maxsize=65536)
def scdb_date(value):
    if not value or not re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", value):
        return None
    month, day, year = map(int, value.split("/"))
    return date(year, month, day)


def confirm_gaps(db):
    by_reporter = defaultdict(list)
    by_docket_date = defaultdict(list)
    def add(case_id, source_id, scdb_id, values):
        cite = reporter(values["usCite"])
        entry = (case_id, source_id, scdb_id, values)
        if cite:
            by_reporter[cite].append(entry)
        if values["docket"] and scdb_date(values["dateDecision"]):
            by_docket_date[values["docket"], scdb_date(values["dateDecision"]).isoformat()].append(entry)

    cols = ",".join("r."+k for k in FIELDS)
    for r in db.execute(f"""SELECT DISTINCT c.case_id,r.source_id,r.caseId,{cols} FROM scdb_raw r
            JOIN case_sources c ON (c.source_id,c.source_case_id)=(r.source_id,r.caseId)"""):
        add(r[0], r[1], r[2], dict(zip(FIELDS, tuple(r)[3:])))
    for case_id, source_id, scdb_id, raw in db.execute("""SELECT c.case_id,c.source_id,c.source_case_id,r.record_json
            FROM scdb_case_only_raw r JOIN case_sources c USING(source_id,source_case_id)"""):
        add(case_id, source_id, scdb_id, json.loads(raw))

    printed = {}
    with Path(__file__).with_name("usreports_match_evidence.csv").open(encoding="utf-8", newline="") as stream:
        for fact in csv.DictReader(stream):
            granule = fact["granule_id"]
            _, volume, page = granule.split("-")
            cite = (volume, page)
            origins = by_docket_date.get((fact["docket"], fact["decision_date"]), [])
            if len({x[0] for x in origins}) != 1:
                continue
            for entry in origins:
                raw_cite = reporter(entry[3]["usCite"])
                if entry[3]["usCite"] and raw_cite != cite:
                    continue
                if entry not in by_reporter[cite]:
                    by_reporter[cite].append(entry)
                printed[(cite,entry[0])] = fact

    db.execute("""CREATE TEMP TABLE verified_gaps(kind,record_id,case_id,scdb_source_id,scdb_case_id,scdb_docket_id,
        prior_status,prior_candidates,method,evidence,PRIMARY KEY(kind,record_id)) WITHOUT ROWID""")
    for source, (table, lookup, pk) in TABLES.items():
        if table == "briefs":
            continue  # The remaining amicus rows carry contradictory Court terms.
        query = f"""SELECT r.*,e.status AS prior_status,e.candidates AS prior_candidates,m.scdb_case_id AS proposed_id,
            m.scdb_docket_id AS proposed_docket,m.match_status AS proposal_status,m.atlas_case_id AS prior_atlas
            FROM temp.expected_matches e JOIN stage.{table} r ON r.{pk}=e.record_id
            LEFT JOIN stage.case_matches m ON m.source_key=r.source_key AND m.source_record_id=r.{lookup}
            WHERE e.kind=? AND e.case_id IS NULL AND r.source_key=?"""
        pending = []
        for r in db.execute(query, (table, source)):
            citation = reporter(r["reporter_citation"])
            rows = by_reporter.get(citation)
            if not rows or r["prior_atlas"] or r["proposal_status"] not in (None,"unresolved",*REVIEWED_MATCH_TYPES):
                continue
            name = parties(r["case_name"])
            if not name:
                continue
            if table == "official_opinions" and (citation != (r["us_reports_volume"], r["first_page"])
                    or not re.fullmatch(r"USREPORTS-"+citation[0]+"-"+citation[1]+r"(?:-\d+)?", r["granule_id"])):
                continue
            options = []
            for case_id, source_id, scdb_id, raw in rows:
                if name != parties(raw["caseName"]):
                    continue
                decided = scdb_date(raw["dateDecision"])
                if not decided:
                    continue
                fact = printed.get((citation,case_id))
                if table == "arguments":
                    if (not r["scdb_docket_id"] or (r["scdb_docket_id"],r["docket_number"],r["term"])
                            != (raw["docketId"],raw["docket"],raw["term"])):
                        continue
                    try:
                        hearing = date.fromisoformat(r["argument_date"])
                    except (ValueError, TypeError):
                        continue
                    original = [scdb_date(raw[k]) for k in ("dateArgument","dateRearg")]
                    if hearing > decided or not any(d and abs((hearing-d).days) <= 3 for d in original):
                        continue
                    method = "reporter, both parties, term, docket and argument within three days"
                    source_date = r["argument_date"]
                else:
                    source_date = r["decision_date"] if table == "opinions" else r["decision_date_source"]
                    if table == "official_opinions" and fact:
                        if (r["granule_id"] != fact["granule_id"] or r["pdf_url"] != fact["official_pdf"]
                                or raw["docket"] != fact["docket"] or decided.isoformat() != fact["decision_date"]):
                            continue
                        # Only the documented year-only January 1 dates may disagree with the PDF.
                        if source_date != fact["decision_date"] and not (
                                source_date.endswith("-01-01") and source_date[:4] in (raw["term"], fact["decision_date"][:4])):
                            continue
                        method = "published PDF docket and decision date, reporter and both parties"
                    else:
                        if decided.isoformat() != source_date or (table == "official_opinions" and source_date.endswith("-01-01")):
                            continue
                        method = "reporter, exact decision date and both parties"
                options.append((case_id,source_id,scdb_id,raw,method,source_date,fact))
            # Require unique evidence before consulting the upstream proposal.
            if len({x[0] for x in options}) != 1:
                continue
            cid = options[0][0]
            if r["prior_candidates"] and str(cid) not in r["prior_candidates"].split(","):
                continue
            options = [x for x in options if (not r["proposed_id"] or x[2] == r["proposed_id"])
                       and (not r["proposed_docket"] or x[3]["docketId"] == r["proposed_docket"])
                       and (table != "official_opinions" or not r["scdb_docket_id"] or x[3]["docketId"] == r["scdb_docket_id"])]
            if not options:
                continue
            _, source_id, scdb_id, raw, method, source_date, fact = min(options, key=lambda x:(x[1],x[3]["docketId"],x[3]["caseName"]))
            doc = {"source_caption":r["case_name"],"source_citation":r["reporter_citation"],"source_date":source_date,
                   "scdb":{k:raw[k] for k in FIELDS}}
            if fact:
                doc["printed_opinion"] = fact
            if table == "arguments":
                doc["source_docket"] = r["docket_number"]
                doc["source_term"] = r["term"]
                doc["source_scdb_docket_id"] = r["scdb_docket_id"]
            pending.append((table,r[pk],cid,source_id,scdb_id,raw["docketId"],r["prior_status"],r["prior_candidates"],
                            method,json.dumps(doc,ensure_ascii=False,sort_keys=True)))
        db.executemany("INSERT INTO verified_gaps VALUES (?,?,?,?,?,?,?,?,?,?)", pending)
    db.execute("""UPDATE temp.expected_matches AS e SET status='Matched',case_id=g.case_id,candidates=cast(g.case_id AS TEXT)
        FROM temp.verified_gaps g WHERE (e.kind,e.record_id)=(g.kind,g.record_id) AND e.case_id IS NULL""")
