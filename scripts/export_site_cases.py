"""Build the public case catalog from a read-only Atlas database."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]


def publisher_url(value, domain):
    if value:
        url = urlsplit(value)
        if url.scheme == "https" and url.hostname in {domain, "www." + domain}:
            return value
    return None


# SCDB codebook: https://scdb.la.psu.edu/online-codebook/source-of-case/
COURTS = {
    "3": "U.S. Court of Claims / Federal Claims", "8": "Federal Circuit",
    "9": "U.S. Tax Court", "15": "Territorial supreme court",
    "16": "Territorial appellate court", "17": "Territorial trial court",
    "300": "State supreme court", "301": "State appellate court", "302": "State trial court",
    "400": "Eastern Circuit", "401": "Middle Circuit", "402": "Southern Circuit",
    "41": "U.S. District Court · Middle District of Alabama",
    "42": "U.S. District Court · Northern District of Alabama",
    "43": "U.S. District Court · Southern District of Alabama",
    "44": "U.S. District Court · Alaska",
    "45": "U.S. District Court · Arizona",
    "46": "U.S. District Court · Eastern District of Arkansas",
    "47": "U.S. District Court · Western District of Arkansas",
    "48": "U.S. District Court · Central District of California",
    "49": "U.S. District Court · Eastern District of California",
    "50": "U.S. District Court · Northern District of California",
    "51": "U.S. District Court · Southern District of California",
    "52": "U.S. District Court · Colorado",
    "53": "U.S. District Court · Connecticut",
    "54": "U.S. District Court · Delaware",
    "55": "U.S. District Court · District of Columbia",
    "56": "U.S. District Court · Middle District of Florida",
    "57": "U.S. District Court · Northern District of Florida",
    "58": "U.S. District Court · Southern District of Florida",
    "59": "U.S. District Court · Middle District of Georgia",
    "60": "U.S. District Court · Northern District of Georgia",
    "61": "U.S. District Court · Southern District of Georgia",
    "62": "U.S. District Court · Guam",
    "63": "U.S. District Court · Hawaii",
    "64": "U.S. District Court · Idaho",
    "65": "U.S. District Court · Central District of Illinois",
    "66": "U.S. District Court · Northern District of Illinois",
    "67": "U.S. District Court · Southern District of Illinois",
    "68": "U.S. District Court · Northern District of Indiana",
    "69": "U.S. District Court · Southern District of Indiana",
    "70": "U.S. District Court · Northern District of Iowa",
    "71": "U.S. District Court · Southern District of Iowa",
    "72": "U.S. District Court · Kansas",
    "73": "U.S. District Court · Eastern District of Kentucky",
    "74": "U.S. District Court · Western District of Kentucky",
    "75": "U.S. District Court · Eastern District of Louisiana",
    "76": "U.S. District Court · Middle District of Louisiana",
    "77": "U.S. District Court · Western District of Louisiana",
    "78": "U.S. District Court · Maine",
    "79": "U.S. District Court · Maryland",
    "80": "U.S. District Court · Massachusetts",
    "81": "U.S. District Court · Eastern District of Michigan",
    "82": "U.S. District Court · Western District of Michigan",
    "83": "U.S. District Court · Minnesota",
    "84": "U.S. District Court · Northern District of Mississippi",
    "85": "U.S. District Court · Southern District of Mississippi",
    "86": "U.S. District Court · Eastern District of Missouri",
    "87": "U.S. District Court · Western District of Missouri",
    "88": "U.S. District Court · Montana",
    "89": "U.S. District Court · Nebraska",
    "90": "U.S. District Court · Nevada",
    "91": "U.S. District Court · New Hampshire",
    "92": "U.S. District Court · New Jersey",
    "93": "U.S. District Court · New Mexico",
    "94": "U.S. District Court · Eastern District of New York",
    "95": "U.S. District Court · Northern District of New York",
    "96": "U.S. District Court · Southern District of New York",
    "97": "U.S. District Court · Western District of New York",
    "98": "U.S. District Court · Eastern District of North Carolina",
    "99": "U.S. District Court · Middle District of North Carolina",
    "100": "U.S. District Court · Western District of North Carolina",
    "101": "U.S. District Court · North Dakota",
    "102": "U.S. District Court · Northern Mariana Islands",
    "103": "U.S. District Court · Northern District of Ohio",
    "104": "U.S. District Court · Southern District of Ohio",
    "105": "U.S. District Court · Eastern District of Oklahoma",
    "106": "U.S. District Court · Northern District of Oklahoma",
    "107": "U.S. District Court · Western District of Oklahoma",
    "108": "U.S. District Court · Oregon",
    "109": "U.S. District Court · Eastern District of Pennsylvania",
    "110": "U.S. District Court · Middle District of Pennsylvania",
    "111": "U.S. District Court · Western District of Pennsylvania",
    "112": "U.S. District Court · Puerto Rico",
    "113": "U.S. District Court · Rhode Island",
    "114": "U.S. District Court · South Carolina",
    "115": "U.S. District Court · South Dakota",
    "116": "U.S. District Court · Eastern District of Tennessee",
    "117": "U.S. District Court · Middle District of Tennessee",
    "118": "U.S. District Court · Western District of Tennessee",
    "119": "U.S. District Court · Eastern District of Texas",
    "120": "U.S. District Court · Northern District of Texas",
    "121": "U.S. District Court · Southern District of Texas",
    "122": "U.S. District Court · Western District of Texas",
    "123": "U.S. District Court · Utah",
    "124": "U.S. District Court · Vermont",
    "125": "U.S. District Court · Virgin Islands",
    "126": "U.S. District Court · Eastern District of Virginia",
    "127": "U.S. District Court · Western District of Virginia",
    "128": "U.S. District Court · Eastern District of Washington",
    "129": "U.S. District Court · Western District of Washington",
    "130": "U.S. District Court · Northern District of West Virginia",
    "131": "U.S. District Court · Southern District of West Virginia",
    "132": "U.S. District Court · Eastern District of Wisconsin",
    "133": "U.S. District Court · Western District of Wisconsin",
    "134": "U.S. District Court · Wyoming",
    "150": "U.S. District Court · Louisiana",
    "151": "U.S. District Court · Washington",
    "152": "U.S. District Court · West Virginia",
    "153": "U.S. District Court · Eastern District of Illinois",
    "155": "U.S. District Court · Eastern District of South Carolina",
    "160": "U.S. District Court · Western District of South Carolina",
    "162": "U.S. District Court · Alabama",
    "163": "U.S. District Court for the Canal Zone",
    "164": "U.S. District Court · Georgia",
    "165": "U.S. District Court · Illinois",
    "166": "U.S. District Court · Indiana",
    "167": "U.S. District Court · Iowa",
    "168": "U.S. District Court · Michigan",
    "169": "U.S. District Court · Mississippi",
    "170": "U.S. District Court · Missouri",
    "171": "U.S. District Court · Eastern District of New Jersey",
    "172": "U.S. District Court · Western District of New Jersey",
    "173": "U.S. District Court · New York",
    "174": "U.S. District Court · North Carolina",
    "175": "U.S. District Court · Ohio",
    "176": "U.S. District Court · Pennsylvania",
    "177": "U.S. District Court · Tennessee",
    "178": "U.S. District Court · Texas",
    "179": "U.S. District Court · Virginia",
    "180": "U.S. District Court · Norfolk",
    "181": "U.S. District Court · Wisconsin",
    "182": "U.S. District Court · Kentucky",
    "183": "U.S. District Court · New Jersey",
    "184": "U.S. District Court · California",
    "185": "U.S. District Court · Florida",
    "186": "U.S. District Court · Arkansas",
    "187": "U.S. District Court · District of Orleans",
    "403": "U.S. Circuit Court · Alabama",
    "404": "U.S. Circuit Court · Arkansas",
    "405": "U.S. Circuit Court · California",
    "406": "U.S. Circuit Court · Connecticut",
    "407": "U.S. Circuit Court · Delaware",
    "408": "U.S. Circuit Court · Florida",
    "409": "U.S. Circuit Court · Georgia",
    "410": "U.S. Circuit Court · Illinois",
    "411": "U.S. Circuit Court · Indiana",
    "412": "U.S. Circuit Court · Iowa",
    "413": "U.S. Circuit Court · Kansas",
    "414": "U.S. Circuit Court · Kentucky",
    "415": "U.S. Circuit Court · Louisiana",
    "416": "U.S. Circuit Court · Maine",
    "417": "U.S. Circuit Court · Maryland",
    "418": "U.S. Circuit Court · Massachusetts",
    "419": "U.S. Circuit Court · Michigan",
    "420": "U.S. Circuit Court · Minnesota",
    "421": "U.S. Circuit Court · Mississippi",
    "422": "U.S. Circuit Court · Missouri",
    "423": "U.S. Circuit Court · Nevada",
    "424": "U.S. Circuit Court · New Hampshire",
    "425": "U.S. Circuit Court · New Jersey",
    "426": "U.S. Circuit Court · New York",
    "427": "U.S. Circuit Court · North Carolina",
    "428": "U.S. Circuit Court · Ohio",
    "429": "U.S. Circuit Court · Oregon",
    "430": "U.S. Circuit Court · Pennsylvania",
    "431": "U.S. Circuit Court · Rhode Island",
    "432": "U.S. Circuit Court · South Carolina",
    "433": "U.S. Circuit Court · Tennessee",
    "434": "U.S. Circuit Court · Texas",
    "435": "U.S. Circuit Court · Vermont",
    "436": "U.S. Circuit Court · Virginia",
    "437": "U.S. Circuit Court · West Virginia",
    "438": "U.S. Circuit Court · Wisconsin",
    "439": "U.S. Circuit Court · Wyoming",
    "440": "Circuit Court of the District of Columbia",
    "441": "U.S. Circuit Court · Nebraska",
    "442": "U.S. Circuit Court · Colorado",
    "443": "U.S. Circuit Court · Washington",
    "444": "U.S. Circuit Court · Idaho",
    "445": "U.S. Circuit Court · Montana",
    "446": "U.S. Circuit Court · Utah",
    "447": "U.S. Circuit Court · South Dakota",
    "448": "U.S. Circuit Court · North Dakota",
    "449": "U.S. Circuit Court · Oklahoma",
}
for code, circuit in enumerate(("First", "Second", "Third", "Fourth", "Fifth", "Sixth",
                                "Seventh", "Eighth", "Ninth", "Tenth", "Eleventh", "D.C."), 21):
    COURTS[str(code)] = f"U.S. Court of Appeals · {circuit} Circuit"


def add_detail(db, terms, atlas_ids):
    names = {}
    for code, short, first, middle, last, suffix in db.execute("""
        SELECT j.scdb_justice_id, j.scdb_name, f.first_name, f.middle_name, f.last_name, f.suffix
        FROM justices j LEFT JOIN justice_fjc_links l ON j.justice_id=l.justice_id
        LEFT JOIN fjc_demographics f ON f.import_id=l.import_id AND f.nid=l.nid
        ORDER BY l.import_id
    """):
        names[str(code)] = " ".join(filter(None, (first, middle, last, suffix))) or short

    def record(scdb):
        return terms[scdb[:4]][scdb]

    def add_row(row):
        scdb = row["caseId"]
        entry = record(scdb)
        vote = row["voteId"]
        key = vote.rsplit("-", 1)[0] if vote and vote != "NULL" else row["caseIssuesId"]
        groups = entry.setdefault("groups", {})
        if key not in groups:
            facts = {k: row[k] for k in fields if row[k] not in (None, "", "NULL", "NA", "-99")}
            facts["origin"] = COURTS.get(row["caseOrigin"])
            facts["reviewed"] = COURTS.get(row["caseSource"])
            facts["writer"] = names.get(row["majOpinWriter"])
            groups[key] = dict(facts, ref=key, votes=[])
        if row["justice"] in names:
            groups[key]["votes"].append([row["justice"], row["vote"]])

    fields = ("chief", "docket", "dateArgument", "dateRearg", "issueArea", "decisionType",
              "caseDisposition", "lcDisposition", "majVotes", "minVotes", "sctCite", "ledCite",
              "lexisCite", "voteUnclear", "caseDispositionUnusual")
    cursor = db.cursor()
    cursor.row_factory = sqlite3.Row
    columns = ", ".join(fields)
    for row in cursor.execute(f"""
        SELECT caseId, voteId, caseIssuesId, justice, vote, caseOrigin, caseSource,
               majOpinWriter, {columns} FROM scdb_raw ORDER BY voteId
    """):
        add_row(row)
    for (raw,) in db.execute("SELECT record_json FROM scdb_case_only_raw"):
        add_row(json.loads(raw))
    for records in terms.values():
        for entry in records.values():
            entry["groups"] = list(entry.get("groups", {}).values())

    for atlas, date, label, url in db.execute("""
        SELECT atlas_case_id, argument_date, argument_label, transcript_url
        FROM research_arguments WHERE atlas_match_status='Matched' AND atlas_case_id IS NOT NULL
        ORDER BY atlas_case_id, argument_date, session_id
    """):
        record(atlas_ids[atlas]).setdefault("sessions", []).append(
            [date, label, publisher_url(url, "apps.oyez.org")])
    for atlas, kind, author, url, date, caption in db.execute("""
        SELECT atlas_case_id, opinion_type, author, source_url, decision_date, case_name
        FROM research_opinions
        WHERE atlas_match_status='Matched' AND atlas_case_id IS NOT NULL
        ORDER BY atlas_case_id, opinion_type, opinion_id
    """):
        url = publisher_url(url, "courtlistener.com")
        if url:
            record(atlas_ids[atlas]).setdefault("opinions", []).append([kind, author, url, date, caption])
    for atlas, count in db.execute("""
        SELECT atlas_case_id, count(DISTINCT brief_key) FROM research_briefs
        WHERE atlas_match_status='Matched' AND atlas_case_id IS NOT NULL GROUP BY atlas_case_id
    """):
        record(atlas_ids[atlas])["briefCount"] = count
    return names


def read_catalog(db):
    official = defaultdict(list)
    for case_id, granule, citation, record, pdf in db.execute("""
        SELECT atlas_case_id, granule_id, reporter_citation, record_url, pdf_url
        FROM research_official_opinions
        WHERE atlas_match_status = 'Matched' AND atlas_case_id IS NOT NULL
        ORDER BY atlas_case_id, granule_id
    """):
        official[case_id].append({
            "id": granule, "cite": citation,
            "record": publisher_url(record, "govinfo.gov"),
            "pdf": publisher_url(pdf, "govinfo.gov")
        })

    sources = {}
    cases = []
    terms = defaultdict(dict)
    seen = {}
    for row in db.execute("""
        SELECT c.id, cs.source_case_id, c.case_name, c.decision_date,
               c.docket_number, c.reporter_citation,
               s.release_id, s.citation, s.url
        FROM cases AS c
        JOIN case_sources AS cs ON cs.case_id = c.id
        JOIN sources AS s ON s.source_id = cs.source_id
        WHERE s.release_id LIKE 'SCDB%'
        ORDER BY c.decision_date DESC, cs.source_case_id
    """):
        case_id, scdb, name, date, docket, citation, release, credit, url = row
        if not scdb or not re.fullmatch(r"[0-9]{4}-[0-9]+", scdb):
            raise ValueError(f"Invalid SCDB identifier for Atlas case {case_id}")
        term = scdb[:4]
        if case_id in seen or scdb in terms[term]:
            raise ValueError(f"Multiple SCDB identities for case {case_id} / {scdb}")
        seen[case_id] = scdb
        if not credit:
            raise ValueError(f"Missing source citation for {release}")
        sources[release] = {"credit": credit, "url": publisher_url(url, "scdb.la.psu.edu")}
        opinions = official.get(case_id, [])
        citations = list(dict.fromkeys(x for x in [citation, *(o["cite"] for o in opinions)] if x))
        cases.append([scdb, name, date, docket, citations])
        terms[term][scdb] = {
            "name": name, "date": date, "docket": docket, "citation": citation,
            "release": release, "official": opinions
        }
    total = db.execute("SELECT count(*) FROM cases").fetchone()[0]
    if len(cases) != total or not total:
        raise ValueError(f"Catalog has {len(cases):,} identifiable cases for {total:,} Atlas rows")
    return cases, terms, sources, add_detail(db, terms, seen)


def write_json(path, value):
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, separators=(",", ":"))
        stream.write("\n")


def main():
    if __package__:
        from .build_case_filters import build
    else:
        from build_case_filters import build
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=ROOT / "data/atlas.sqlite3")
    parser.add_argument("--out", type=Path, default=ROOT / "docs/catalog/data")
    args = parser.parse_args()
    db = sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        db.execute("BEGIN")
        cases, terms, sources, names = read_catalog(db)
    finally:
        db.close()

    args.out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.out) as temporary:
        stage = Path(temporary)
        for term, records in terms.items():
            used = sorted({r["release"] for r in records.values()})
            write_json(stage / f"{term}.json", {
                "justices": names, "sources": {key: sources[key] for key in used}, "cases": records,
            })
        write_json(stage / "index.json", cases)
        build(stage)
        for term in sorted(terms):
            (stage / f"{term}.json").replace(args.out / f"{term}.json")
        (stage / "index.json").replace(args.out / "index.json")
        (stage / "filters.json").replace(args.out / "filters.json")
        for old_term in args.out.glob("[0-9][0-9][0-9][0-9].json"):
            if old_term.stem not in terms:
                old_term.unlink()
    print(f"Exported {len(cases):,} cases in {len(terms)} terms to {args.out}")


if __name__ == "__main__":
    main()
