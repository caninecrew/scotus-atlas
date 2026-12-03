"""Verify staged U.S. Reports page references against Atlas case identities."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
from datetime import date
from functools import lru_cache
import gzip
import hashlib
from itertools import groupby
import json
from pathlib import Path
import re
import sqlite3
import tempfile
import unicodedata

# Match the stage worker's range and spelling choices. Save the raw spelling, not just the normalized value.
CITE = re.compile(r"(?<![\w.])(\d{1,3})\s+U\.?\s*S\.?\s+(\d{1,4})(?!\w)")
SCDB = re.compile(r"\d{4}-\d+")
DIGEST = re.compile(r"[0-9a-f]{64}")
GOV = "https://www.govinfo.gov/content/pkg/USREPORTS-{0}/pdf/USREPORTS-{0}-{1}.pdf"
YEAR = re.compile(r"^(?:\s*,\s*\d+(?:[-–]\d+)?){0,4}\s*\(((?:17|18|19|20)\d{2})\)")
FIELDS = ("citing target pdf_page citation status relationship reason citing_name target_name source_url "
          "page_url pdf_sha256 file_sha256 match_start match_end matched_text excerpt_start excerpt "
          "target_citation target_date citing_date citing_atlas_id target_atlas_id corroborating_edge_id "
          "corroborating_citing_opinion_id corroborating_cited_opinion_id candidate_pdf_page candidate_match_start candidate_match_end candidate_matched_text matched_caption caption_source manual_evidence candidate_review_outcome candidate_review_note cap_citing_id cap_target_id cap_url cap_target_url cap_opinion_index").split()


def read_db(path):
    con = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    con.execute("PRAGMA query_only=ON")
    con.execute("BEGIN")
    return con


def canon(text):
    m = CITE.fullmatch(text or "")
    return " U.S. ".join(m.groups()) if m else ""


def catalogs(data):
    cases = {}
    cites = defaultdict(set)
    with (data / "index.json").open(encoding="utf-8") as file:
        for key, name, decided, _, labels in json.load(file):
            if not SCDB.fullmatch(key) or key in cases:
                raise ValueError("Duplicate or malformed catalog case identifier: " + key)
            cases[key] = {"name": name or "", "date": decided, "primary": "", "url": ""}
            for label in labels:
                if c := canon(label):
                    cites[c].add(key)
    for year in sorted({key[:4] for key in cases}):
        with (data / (year + ".json")).open(encoding="utf-8") as file:
            term = json.load(file)["cases"]
        for key, item in term.items():
            if key not in cases or key[:4] != year or item["date"] != cases[key]["date"]:
                raise ValueError("Mismatch between term file and catalog index: " + key)
            docs = item.get("official") or []
            primary = canon(item.get("citation") or (docs[0].get("cite") if len(docs) == 1 else ""))
            for label in [primary, *(d.get("cite") for d in docs)]:
                if c := canon(label):
                    cites[c].add(key)
            cases[key]["primary"] = primary
            aliases = {}
            for opinion in item.get("opinions", []):
                if len(opinion) < 5:
                    continue
                _, _, link, when, title = opinion[:5]
                if (title and when == item["date"] and re.fullmatch(r"https://www\.courtlistener\.com/opinion/\d+/", link or "")
                        and title not in aliases and aligned_alias(cases[key]["name"], title)):
                    aliases[title] = link
            cases[key]["aliases"] = aliases
            if primary:
                url = GOV.format(*CITE.fullmatch(primary).groups())
                if any(d.get("pdf") == url and canon(d.get("cite")) == primary for d in docs):
                    cases[key]["url"] = url
    return cases, cites


def atlas_evidence(path, pairs, cases):
    """Crosswalk public SCDB keys and retain one independent CourtListener witness per candidate pair."""
    if path is None:
        return {}, {}
    with closing(read_db(path)) as db:
        ids = {}
        reverse = {}
        rows = db.execute("""SELECT DISTINCT cs.source_case_id,cs.case_id,c.decision_date,c.reporter_citation
                             FROM case_sources cs JOIN sources USING(source_id) JOIN cases c ON c.id=cs.case_id
                             WHERE release_id GLOB 'SCDB*'""")
        for key, internal, when, reporter in rows:
            if key in cases and (cases[key]["date"] != when or (canon(reporter) and cases[key]["primary"] != canon(reporter))):
                raise ValueError("Primary SQLite case and public catalog differ: " + key)
            if ids.setdefault(key, internal) != internal or reverse.setdefault(internal, key) != key:
                raise ValueError("Ambiguous SCDB-to-Atlas crosswalk: " + str(key))
        if not db.execute("SELECT 1 FROM sqlite_schema WHERE name='research_precedent_evidence'").fetchone():
            return ids, {}
        evidence = {}
        # The view retains source opinion IDs; a pair-level witness cannot assign an author
        # or locate the qualifying reporter citation within this particular PDF.
        rows = db.execute("""SELECT e.citing_case_id,e.cited_case_id,e.edge_id,e.citing_opinion_id,e.cited_opinion_id
                             FROM research_precedent_evidence e JOIN research_source_ids s USING(source_id)
                             WHERE s.source_key GLOB 'courtlistener_citations_*'""")
        for left, right, edge, opinion, cited_opinion in rows:
            pair = reverse.get(left), reverse.get(right)
            if pair in pairs:
                witness = (str(edge), str(opinion), str(cited_opinion))
                if pair not in evidence or witness < evidence[pair]:
                    evidence[pair] = witness
        return ids, evidence


# Conventional abbreviations in reporter captions. All substitutions remain word-boundary based.
PHRASES = {
    "new york": "ny", "n y": "ny", "new jersey": "nj", "n j": "nj",
    "new mexico": "nm", "n m": "nm", "new hampshire": "nh", "n h": "nh",
    "north carolina": "nc", "n c": "nc", "south carolina": "sc", "s c": "sc",
    "north dakota": "nd", "n d": "nd", "south dakota": "sd", "s d": "sd",
    "west virginia": "wv", "w va": "wv", "district of columbia": "dc", "d c": "dc",
    "rhode island": "ri", "r i": "ri", "united states": "us", "u s": "us",
    "r r": "rr",
}
PHRASE_PATTERN = re.compile(r"\b(?:" + "|".join(PHRASES) + r")\b")
SHORT = {
    "company":"co", "incorporated":"inc", "corporation":"corp", "association":"assn",
    "district":"dist", "department":"dept", "versus":"v", "commission":"commn",
    "committee":"comm", "board":"bd", "education":"educ", "university":"univ",
    "national":"natl", "international":"intl", "railroad":"rr", "railway":"ry",
    "manufacturing":"mfg", "transportation":"transp", "authority":"auth",
    "alabama":"ala", "arizona":"ariz", "arkansas":"ark", "california":"cal",
    "colorado":"colo", "connecticut":"conn", "delaware":"del", "florida":"fla",
    "georgia":"ga", "illinois":"ill", "indiana":"ind", "kansas":"kan", "kentucky":"ky",
    "louisiana":"la", "maine":"me", "maryland":"md", "massachusetts":"mass",
    "michigan":"mich", "minnesota":"minn", "mississippi":"miss", "missouri":"mo",
    "montana":"mont", "nebraska":"neb", "nevada":"nev", "oklahoma":"okla",
    "oregon":"ore", "pennsylvania":"pa", "tennessee":"tenn", "texas":"tex",
    "vermont":"vt", "virginia":"va", "washington":"wash", "wisconsin":"wis", "wyoming":"wyo",
}


def tokens(text):
    text = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    text = re.sub(r"(?<=\w)[-\u00ad]\s*\n\s*(?=\w)", "", text)
    text = text.replace("'", "").replace("&", " and ")
    words = re.findall(r"[^\W_]+", text)
    unified = PHRASE_PATTERN.sub(lambda m: PHRASES[m.group()], " ".join(words))
    return " ".join(SHORT.get(word, word) for word in unified.split())


def party_forms(side):
    # Preserve full parties. Permit conventional et al. omission and titles after a comma.
    side = re.sub(r"\bet\s+(?:al|ux)\b.*$", "", side, flags=re.I).strip()
    choices = [side, side.split(",", 1)[0]]
    return {tokens(re.sub(r"^the\s+", "", v.strip(), flags=re.I)) for v in choices if v.strip()}


@lru_cache(maxsize=40000)
def caption_forms(name):
    forms = set()
    # Historical captions sometimes supply a reported title and alternative party caption.
    for title in name.split(";"):
        sides = re.split(r"\b(?:v|vs)\.?\s+", title.strip(), maxsplit=1, flags=re.I)
        if len(sides) == 2:
            forms.update(a + " v " + b for a in party_forms(sides[0]) for b in party_forms(sides[1]) if a and b)
        else:
            n = tokens(title.split(",", 1)[0].strip())
            if n.startswith(("in re ", "ex parte ")) or n.endswith((" cases", " case")):
                forms.add(n)
                if n.startswith("the "):
                    forms.add(n[4:])
    return tuple(sorted(forms))


def aligned_alias(name, alias):
    # A linked, same-date case caption may omit given names, titles or standard
    # long party descriptions. Its party words must still occur in order on each side.
    other = re.split(r"\b(?:v|vs)\.?\s+", alias, maxsplit=1, flags=re.I)
    primary = re.split(r"\b(?:v|vs)\.?\s+", name, maxsplit=1, flags=re.I)
    if len(other) != 2 or len(primary) != 2:
        return False
    for long, short in zip(primary, other):
        words = tokens(short).split()
        if not words:
            return False
        source = iter(tokens(long).split())
        if not all(word in source for word in words):
            return False
    return True


def compatible_caption(first, other):
    if set(caption_forms(first)) & set(caption_forms(other)) or aligned_alias(first, other):
        return True
    split = r"\b(?:v|vs)\.?\s+"
    a, b = re.split(split, first, maxsplit=1, flags=re.I), re.split(split, other, maxsplit=1, flags=re.I)
    if len(a) != 2 or len(b) != 2:
        return False
    filler = {"the", "of", "and", "for", "district", "dist", "inc", "co", "corp", "et", "al", "state", "city", "county",
              "board", "bd", "respondent", "petitioner", "rel", "ex", "department", "dept", "secretary", "commission",
              "administrator", "director", "governor", "court", "superintendent", "attorney", "general"}
    for original, alias in zip(a, b):
        share = set(tokens(original).split()) & set(tokens(alias).split())
        if not any(len(word) > 1 and word not in filler for word in share):
            return False
    return True


def matching_caption(text, pos, name, year):
    # Require the whole two-party normalized caption at this citation, not party-name
    # tokens somewhere on the same page. Do not bridge an intervening citation or sentence.
    raw = text[max(pos - 380, 0):pos]
    # Nineteenth-century opinions also put the decision year between caption and citation.
    raw = re.sub(r"\(\s*" + re.escape(year) + r"\s*\)[,\s]*$", "", raw)
    context = re.split(r"[;!?()\[\]]", raw)[-1]
    prefix = " " + tokens(context)
    return any(prefix.endswith(" " + candidate) for candidate in caption_forms(name))


def page_evidence(text, match, row):
    before = max(0, match.start() - 175)
    row.update(match_start=match.start(), match_end=match.end(), matched_text=match.group(),
               excerpt_start=before, excerpt=text[before:min(len(text), match.end() + 100)])


def assess_page(text, found, target):
    """Return a verified caption only when immediately attached to this reporter reference."""
    if not found:
        return "unresolved", "Reporter citation absent from stored PDF page", None, "", ""
    names = [(target["name"], "Atlas case catalog"), *target.get("aliases", {}).items()]
    for m in found:
        printed_year = YEAR.match(text[m.end():m.end() + 75])
        if printed_year and printed_year.group(1) != target["date"][:4]:
            continue
        for name, origin in names:
            if matching_caption(text, m.start(), name, target["date"][:4]):
                return ("verified_named_reference", "Both-party or full procedural caption immediately precedes the citation",
                        m, name, origin)
    for m in found:
        printed_year = YEAR.match(text[m.end():m.end() + 75])
        if printed_year and printed_year.group(1) != target["date"][:4]:
            return "unresolved", "Printed citation year conflicts with Atlas decision date", m, "", ""
    return "occurrence_only", "Reporter citation present; adjacent full caption unconfirmed", found[0], "", ""


def source_pages(doc, case, stage, data):
    if not SCDB.fullmatch(doc["id"]) or not case:
        raise ValueError("Missing or invalid citing Atlas ID")
    if doc["status"] not in ("published", "extracted"):
        raise ValueError("Source is absent from completed staging")
    if doc["flags"]:
        raise ValueError("Source staging flags: " + doc["flags"])
    if (doc["citation"], doc["decided"], doc["url"]) != (case["primary"], case["date"], case["url"]) or not case["url"]:
        raise ValueError("Source citation, decision date or canonical GovInfo URL differs from catalog")
    directory = data if doc["status"] == "published" else stage
    blob = (directory / "opinions" / (doc["id"] + ".json")).read_bytes()
    if hashlib.sha256(blob).hexdigest() != doc["file_hash"]:
        raise ValueError("Source JSON hash differs from staging")
    item = json.loads(blob)
    if not isinstance(item, dict):
        raise ValueError("Invalid source JSON object")
    if ((item.get("case"), item.get("citation"), item.get("date"), item.get("source"), item.get("sha256"))
            != (doc["id"], doc["citation"], doc["decided"], doc["url"], doc["pdf_hash"])
            or not DIGEST.fullmatch(doc["pdf_hash"] or "")):
        raise ValueError("Source payload identity or recorded PDF hash differs from staging")
    pages = item.get("pages")
    if (not isinstance(pages, list) or not pages or len(pages) != doc["pages"]
            or not all(isinstance(p, str) for p in pages)):
        raise ValueError("Invalid page array or staged page count")
    return pages


def valid_date(value):
    try:
        return bool(value) and date.fromisoformat(value).isoformat() == value
    except (ValueError, TypeError):
        return False


def supplemental_cases(directory, cases, include_cap=True):
    cap = {"cases": {}, "references": {}}
    paths = [(directory / "review_pdf_cap.json.gz", "cap"), (directory / "review_pdf_govinfo_aliases.json.gz", "gov")]
    for path, kind in paths:
        if not path.exists() or (kind == "cap" and not include_cap):
            continue
        with gzip.open(path, "rt", encoding="utf-8") as file:
            source = json.load(file)
        if kind == "cap":
            cap = source
            for key, (_, cite, when, name, url) in list(cap["cases"].items()):
                record = cases.get(key)
                if not record or (cite, when) != (record["primary"], record["date"]):
                    del cap["cases"][key]
                else:
                    record["aliases"].setdefault(name, url)
        else:
            for key, alias in source.items():
                record = cases.get(key)
                if not record or (alias["citation"], alias["date"]) != (record["primary"], record["date"]):
                    continue
                if alias["date_precision"] == "exact" and alias["govinfo_date"] != record["date"]:
                    continue
                if not alias.get("name") or not record["primary"]:
                    continue
                volume, page = CITE.fullmatch(record["primary"]).groups()
                if alias["granule_id"] != f"USREPORTS-{volume}-{page}":
                    continue
                names = [record["name"], *record["aliases"]]
                if not any(compatible_caption(n, alias["name"]) for n in names):
                    continue
                record["aliases"][alias["name"]] = alias["url"]
    return cap


def context_support(text, m, source_cite, target):
    """Keep header joins, wrong neighboring parties and unexplained numeral strings out of corroborated page links."""
    start, end = m.span()
    if (source_cite.split()[0] == m.group(1) and
            (start < 200 or re.search(r"(?:OCTOBER TERM|Cite as:|Syllabus|Opinion of the Court)\b", text[max(0,start-95):start], re.I))
            and "\n" in m.group()):
        return False
    if re.search(r"\n\s*\n", m.group()) or end - start > 35:
        return False
    trailing = text[end:end + 80]
    year = YEAR.match(trailing)
    if year and year.group(1) != target["date"][:4]:
        return False
    prefix = text[max(0, start - 220):start]
    # A fully named alternative case citation may happen to precede the same digits in OCR.
    # Require lexical agreement on both sides of an apparent nearby "v." in this situation.
    adjacent = re.split(r"[;!?()\[\]]", prefix)[-1]
    party_sep = list(re.finditer(r"\b(?:v\.?|vs\.?|n\s+\.)\s+", adjacent, re.I))
    if party_sep:
        sep = party_sep[-1]
        left = tokens(adjacent[:sep.start()]).split()[-10:]
        right = tokens(adjacent[sep.end():]).split()
        if not right or len(right)>22 or re.search(r"\d+(?:\s+F\.|\s+U\.|\s+S\.)", adjacent[sep.end():]):
            return False
        stop = {"a","an","the","of","and","for","in","at","on","by","to","as","co","inc","corp","petitioner",
                "respondent","et","al","etc","ex","rel","city","state","county","department","dept",
                "board","bd","district","dist","rr","ry"}
        for name in [target["name"], *target.get("aliases", {})]:
            halves = re.split(r"\b(?:v|vs)\.?\s+", name, maxsplit=1, flags=re.I)
            if len(halves) == 2:
                a, b = (set(tokens(part).split()) - stop for part in halves)
                left_words = [w for w in left if len(w) > 1 and w not in stop]
                right_words = [w for w in right if len(w) > 1 and w not in stop]
                if left_words and right_words and left_words[-1] in a and right_words[0] in b:
                    return True
        return False
    # Bare citations need local citation syntax independent of a printed running head.
    if start < 90 and source_cite.split()[0] == m.group(1):
        return False
    signal = re.search(r"\b(?:see|cf|accord|compare|held|affirmed|reversed|reported|reprinted)\b[.,:\s]*$", prefix, re.I)
    return bool(year or signal or re.match(r"^\s*,\s*\d+(?:[–-]\d+)?(?:[ ,.;:)\n]|$)", trailing))


def inspect(row, pages, occurrences, doc_error, held, cases, cites, ids, evidence, require_atlas, decisions, cap):
    left, right, locator, citation = row["citing"], row["target"], row["pdf_page"], row["citation"]
    source, target = cases.get(left, {}), cases.get(right, {})
    witness = evidence.get((left, right), ("", "", ""))
    row.update(status="unresolved", relationship="", citing_name=source.get("name"), target_name=target.get("name"),
               target_citation=target.get("primary"), target_date=target.get("date"), citing_date=source.get("date"),
               citing_atlas_id=ids.get(left), target_atlas_id=ids.get(right),
               corroborating_edge_id=witness[0], corroborating_citing_opinion_id=witness[1], corroborating_cited_opinion_id=witness[2])
    if doc_error:
        return doc_error
    if right in held:
        return "Target held by document review"
    if not isinstance(locator, int) or not 1 <= locator <= len(pages):
        return "Invalid physical PDF page locator"
    row["page_url"] = row["source_url"] + "#page=" + str(locator)
    if canon(citation) != citation or left == right or not target:
        return "Malformed citation, self-reference or missing Atlas target"
    if cites.get(citation) != {right}:
        return "Atlas citation maps to a different target or several case records"
    if require_atlas and (left not in ids or right not in ids):
        return "Citing or target SCDB identifier missing from authoritative Atlas crosswalk"
    if not valid_date(source.get("date")) or not valid_date(target.get("date")) or target["date"] >= source["date"]:
        return "Missing, invalid or non-earlier target decision date"
    matches = occurrences.get(citation, {})
    status, why, match, name, origin = assess_page(pages[locator - 1], matches.get(locator, []), target)
    if match is None:
        return why
    row.update(candidate_match_start=match.start(), candidate_match_end=match.end(), candidate_matched_text=match.group())
    cap_left, cap_right = cap["cases"].get(left), cap["cases"].get(right)
    witness_indices = cap["references"].get(left, {}).get(right)
    paired = cap_left and cap_right and witness_indices is not None and target["primary"] == citation
    if paired:
        row.update(cap_citing_id=cap_left[0], cap_target_id=cap_right[0], cap_url=cap_left[4],
                   cap_target_url=cap_right[4], cap_opinion_index=",".join(map(str, witness_indices)))
    manual = decisions.get((left, right, citation, locator, row["pdf_sha256"], target["date"]))
    if manual and row["source_url"] == manual["source_url"] and target["primary"] == citation:
        status, why = manual["status"], manual["reason"]
        row.update(manual_evidence=manual["target_url"], candidate_review_outcome=status, candidate_review_note=why)
        if status == "verified_named_reference":
            name, origin = target["name"], "Original citing page and target GovInfo record"
    if status != "verified_named_reference" and (not manual or status == "rejected") and target.get("primary") == citation:
        for page, found in matches.items():
            if page == locator:
                continue
            alternate = assess_page(pages[page - 1], found, target)
            if alternate[0] == "verified_named_reference":
                status, why, match, name, origin = alternate
                locator = page
                why += "; confirmed on a different physical page of the same report"
                break
    if paired and not manual and status == "occurrence_only":
        for page in dict.fromkeys([locator, *matches]):
            for candidate in matches.get(page, []):
                if context_support(pages[page-1], candidate, source["primary"], target):
                    status, why = "verified_corroborated_reference", "Exact local reference in citation context; Harvard CAP identifies this source, target and reporter citation"
                    match, locator = candidate, page
                    break
            if status == "verified_corroborated_reference":
                break
    page_evidence(pages[locator - 1], match, row)
    row.update(pdf_page=locator, page_url=row["source_url"] + "#page=" + str(locator),
               matched_caption=name, caption_source=origin)
    if status == "verified_named_reference" and target["primary"] != citation:
        status, why = "occurrence_only", "Target indexed under this alternate citation; event identity requires review"
    if status == "occurrence_only":
        local = pages[locator - 1]
        prefix = local[max(0, match.start() - 105):match.start()]
        if (source["primary"].split()[0] == match.group(1) and match.start() < 200 and "\n" in match.group()):
            why += "; possible running header joined to body text"
        elif re.search(r"\bn\s+\.\s+[^;:]{1,75}$", prefix, re.I):
            why += "; apparent OCR error in the party separator"
        elif re.search(r"\bv\.?\s+[^;:]{1,75}$", prefix, re.I):
            why += "; compare the abbreviated or different adjacent parties"
        else:
            why += "; no complete named title confirmed on any page"
        if paired:
            why += "; Harvard confirms a pair but local citation context is inconclusive"
    row["status"] = status
    row["relationship"] = {"verified_named_reference": "reported_document_mentions_case",
                           "verified_corroborated_reference":"reported_document_mentions_case",
                           "occurrence_only": "reporter_citation_occurrence", "unresolved": "", "rejected": ""}[status]
    return why


def run(stage_db, data_dir, stage_dir, output_dir, atlas_db=None, held_ids=(), external_dir=None):
    """Review every stored row. Inputs are read-only; atomically replace citations.csv on successful completion."""
    data, stage, output = map(Path, (data_dir, stage_dir, output_dir))
    output.mkdir(parents=True, exist_ok=True)
    cases, cites = catalogs(data)
    cap = supplemental_cases(Path(external_dir) if external_dir else Path(__file__).resolve().parent, cases)
    with Path(__file__).with_name("review_pdf_citation_decisions.json").open(encoding="utf-8") as f:
        decisions = {}
        for m in json.load(f):
            identity = tuple(m[k] for k in ("citing", "target", "citation", "pdf_page", "pdf_sha256", "target_date"))
            if identity in decisions or m["status"] not in ("verified_named_reference", "rejected", "unresolved"):
                raise ValueError("Invalid reviewed citation decision: " + str(identity))
            decisions[identity] = m
    held = set(held_ids)
    with closing(read_db(stage_db)) as db, tempfile.TemporaryDirectory(dir=output) as tmp:
        db.row_factory = sqlite3.Row
        n = db.execute("SELECT count(*) FROM candidates").fetchone()[0]
        pairs = {tuple(r) for r in db.execute("SELECT citing,target FROM candidates")} if atlas_db else set()
        ids, independent = atlas_evidence(atlas_db, pairs, cases)
        docs = {r["id"]:r for r in db.execute("SELECT * FROM documents")}
        rows = db.execute("SELECT citing,target,locator,citation FROM candidates ORDER BY citing,target")
        counts = Counter()
        path = Path(tmp) / "citations.csv"
        with path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, FIELDS)
            writer.writeheader()
            for left, group in groupby(rows, lambda r:r["citing"]):
                doc = docs.get(left)
                issue, pages = "", ()
                if doc is None:
                    issue = "Missing source staging row"
                elif left in held:
                    issue = "Source held by document review"
                else:
                    try:
                        pages = source_pages(doc, cases.get(left), stage, data)
                    except (ValueError, OSError, UnicodeError) as exc:
                        issue = str(exc)
                occurrences = defaultdict(dict)
                for page, text in enumerate(pages, 1):
                    by_cite = defaultdict(list)
                    for m in CITE.finditer(text):
                        by_cite[" U.S. ".join(m.groups())].append(m)
                    for citation, found in by_cite.items():
                        occurrences[citation][page] = found
                for _, right, locator, cite in group:
                    row = {"citing":left, "target":right, "pdf_page":locator, "candidate_pdf_page":locator, "citation":cite,
                           "source_url":doc["url"] if doc else "", "pdf_sha256":doc["pdf_hash"] if doc else "",
                           "file_sha256":doc["file_hash"] if doc else ""}
                    row["reason"] = inspect(row, pages, occurrences, issue, held, cases, cites, ids, independent, atlas_db is not None, decisions, cap)
                    writer.writerow(row)
                    counts[row["status"]] += 1
        if sum(counts.values()) != n:
            raise RuntimeError("Audit output count differs from staging")
        path.replace(output / "citations.csv")
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, default=Path.home()/"atlas-pdf-stage")
    parser.add_argument("--data", type=Path, default=Path(__file__).resolve().parents[1]/"docs/catalog/data")
    parser.add_argument("--atlas-db", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--external-dir", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.stage/"progress.sqlite3", args.data, args.stage, args.output, args.atlas_db, external_dir=args.external_dir), indent=2))


if __name__ == "__main__":
    main()
