"""Validate, store and export sourced passages for individual Atlas case pages."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import unicodedata
from urllib.parse import urlsplit

from export_case_topics import topic_labels
from import_reader_sources import catalog as read_identities, citation, export_files, publication_lock

TABLE = "case_page_passages"
CREATE = """CREATE TABLE IF NOT EXISTS case_page_passages (
    case_id INTEGER NOT NULL REFERENCES cases(id), kind TEXT NOT NULL
        CHECK(kind IN ('syllabus','headnote','atlas')), evidence_json TEXT NOT NULL CHECK(json_valid(evidence_json)),
    PRIMARY KEY(case_id,kind)) WITHOUT ROWID"""
SHA = re.compile(r"[0-9a-f]{64}")
CASE = re.compile(r"[0-9]{4}-[0-9]+")
LIGATURES = str.maketrans(dict(zip("ﬀﬁﬂﬃﬄﬅﬆ",("ff","fi","fl","ffi","ffl","st","st"))))


def normalized_span(text):
    text = text.translate(LIGATURES)
    text = re.sub(r"\u00ad[ \t]*\r?\n[ \t]*(?=[a-z])", "", text).replace("\u00ad", "")
    text = re.sub(r"(?<=\w)-[ \t]*\r?\n[ \t]*(?=[a-z])", "-", text)
    return " ".join(text.split())


def cap_tokens(text):
    text = unicodedata.normalize("NFKD", text.casefold())
    text = re.sub(r"(?<=[a-z])-\s*\n\s*(?=[a-z])", "", text)
    return " " + " ".join(re.findall(r"[a-z0-9]+", text)) + " "


def require(ok, why):
    if not ok:
        raise ValueError(why)


def positive_int(n):
    return type(n) is int and n>0


def validate(row, kind, case, context):
    key = row["case_id"]
    identities, released, reviewed, official, holds, data = context
    day = row["date"] if kind=="headnote" else row["decision_date"]
    require(case.decided == day, "Exact Atlas decision date differs")
    cite = citation(row["citation"])
    require(cite and case.citation in (None,cite) and identities.owners[cite] == {case.id},
            "Missing, conflicting or shared U.S. Reports citation")
    volume, first = cite
    granule = f"USREPORTS-{volume}-{first}"
    url = f"https://www.govinfo.gov/content/pkg/USREPORTS-{volume}/pdf/{granule}.pdf"
    require((granule,cite,url) in identities.official[case.id], "Official report not matched to this case in SQLite")
    require(key in released,"Official document held or absent from the published PDF release")
    require(key not in holds,"Official source is held: "+holds.get(key,""))
    folder = "reviewed-opinions" if key in reviewed else "opinions"
    path = data / folder / (key+".json")
    doc = json.loads(path.read_text())
    require((doc["case"], doc["source"], doc["date"], citation(doc["citation"])) == (key,url,day,cite),
            "PDF extraction identity differs from the matched Atlas decision")

    if kind=="atlas":
        page_match = re.fullmatch(re.escape(url)+r"#page=(\d+)", row["source_url"])
        require(page_match and 1 <= int(page_match[1]) <= len(doc["pages"]), "Atlas summary PDF locator invalid")
        require(isinstance(row["summary"],str) and len(row["summary"].split())>=12 and row["locator"].strip(),
                "Missing reviewed summary or printed page citation")
        return {"text":row["summary"],"url":row["source_url"],"locator":row["locator"]}

    require(SHA.fullmatch(row["pdf_sha256"]) and row["pdf_sha256"]==doc["sha256"], "Official PDF fingerprint differs")
    number = row["page"] if kind=="syllabus" else row["pdf_page"]
    require(positive_int(number) and number<=len(doc["pages"]), "Verified PDF page is absent")
    page = doc["pages"][number-1]
    target = url + "#page=" + str(number)
    text = row["text"]
    require(isinstance(text,str) and text.strip()==text and len(text.split())>=7, "Missing readable source passage")

    if kind=="syllabus":
        source = official.get(case.id)
        require(source and (source["case_id"],source["source_url"],source["page"],source["pdf_sha256"])
                == (key,url,number,row["pdf_sha256"]), "Opening syllabus page or source hash differs from the verified link")
        require((row["source_id"],row["source_url"],row["text_file"]) == (granule,url,f"{folder}/{key}.json"),
                "Syllabus source or extraction file differs")
        require(hashlib.sha256(page.encode()).hexdigest()==row["page_text_sha256"], "Verified PDF page text has changed")
        left,right = row["char_start"],row["char_end"]
        require(type(left) is int and type(right) is int and 0 <= left < right <= len(page),
                "Syllabus evidence offsets invalid")
        require(normalized_span(page[left:right])==text, "Quoted text does not match the exact source span")
        require(row["kind"] in ("holding","opening"), "Unknown syllabus passage label")
        return {"text":text,"url":target,"kind":row["kind"]}

    require(row["pdf_url"]==target and SHA.fullmatch(row["html_sha256"]), "CAP/GovInfo page provenance invalid")
    parts=urlsplit(row["source_url"])
    require(parts.scheme=="https" and parts.netloc=="static.case.law" and not parts.query
            and re.fullmatch(fr"/us/{volume}/html/{first:04d}-[0-9]+\.html",parts.path)
            and parts.fragment==row["paragraph_id"] and re.fullmatch(r"[A-Za-z][A-Za-z0-9_.:-]+",parts.fragment)
            and str(row["cap_id"]).isdigit() and row["element_class"] in {"headnotes","syllabus"},
            "CAP reporter paragraph locator does not match the case citation")
    phrase=cap_tokens(text)
    require(len(phrase.split())>=14, "Too little headnote text to corroborate")
    matches=[i for i,p in enumerate(doc["pages"][:8],1) if phrase in cap_tokens(p)]
    require(matches==[number], "Headnote wording is missing or nonunique on the stated opening pages")
    return {"text":text,"url":row["source_url"],"pdf":target,"kind":row["element_class"]}


def inputs(args):
    rows={}
    for kind,path in (("syllabus",args.syllabus),("headnote",args.headnotes),("atlas",args.atlas_csv)):
        if not path:
            continue
        with path.open(newline="",encoding="utf-8") as source:
            source_rows=csv.DictReader(source) if kind=="atlas" else (json.loads(line) for line in source if line.strip())
            for row in source_rows:
                key=row["case_id"]
                require(isinstance(key,str) and CASE.fullmatch(key),"Invalid external case ID")
                index=(key,kind)
                if index in rows and rows[index]!=row:
                    raise ValueError(f"Conflicting records in the input for {key} ({kind})")
                rows[index]=row
    return rows


def import_passages(args):
    loaded=inputs(args)
    manifest=json.loads((args.catalog/"references.json").read_text())
    terms=defaultdict(dict)
    rejected=[]
    counts=Counter()
    uri=args.db.resolve().as_uri()+("?mode=ro" if args.check else "?mode=rw")
    with publication_lock(args.out,args.check), closing(sqlite3.connect(uri,uri=True,timeout=90)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN" if args.check else "BEGIN IMMEDIATE")
        identities=read_identities(db)
        official={i:json.loads(s) for i,s in db.execute("SELECT case_id,evidence_json FROM case_reader_sources WHERE kind='official'")}
        holds=dict(db.execute("SELECT case_key,reason FROM case_reader_source_holds WHERE kind='official'"))
        context=(identities,set(manifest["ids"])-set(manifest["held"]),set(manifest["reviewed_text_ids"]),official,holds,args.catalog)
        rows={}
        stored={}
        if db.execute("SELECT 1 FROM sqlite_master WHERE name=?",(TABLE,)).fetchone():
            for saved,kind,s in db.execute(f"SELECT case_id,kind,evidence_json FROM {TABLE}"):
                r=json.loads(s)
                idx=r["case_id"],kind
                if idx in rows:
                    raise ValueError(f"Stored passages have duplicate external identity {idx}")
                rows[idx]=r
                stored[idx]=saved
        for idx,row in loaded.items():
            if idx in rows and row!=rows[idx]:
                raise ValueError(f"Incoming evidence differs from the stored passage for {idx}. Existing data preserved.")
            rows[idx]=row
        if not args.check:
            db.execute(CREATE)
        for (key,kind),row in sorted(rows.items()):
            try:
                case=identities.cases.get(key)
                require(case is not None and stored.get((key,kind),case.id)==case.id,"Missing or changed canonical Atlas identity")
                view=validate(row,kind,case,context)
            except (ValueError,KeyError,IndexError,TypeError,FileNotFoundError) as exc:
                rejected.append([key,kind,row.get("source_url",""),str(exc)])
                continue
            terms[key[:4]].setdefault(key,{})[kind]=view
            counts[kind]+=1
            if not args.check and (key,kind) not in stored:
                db.execute(f"INSERT INTO {TABLE}(case_id,kind,evidence_json) VALUES(?,?,?)",
                           (case.id,kind,json.dumps(row,ensure_ascii=False,sort_keys=True)))
        passage_cases=sum(map(len,terms.values()))
        topic_groups=0
        for term, cases in topic_labels(db).items():
            for key, labels in cases.items():
                terms[term].setdefault(key,{})["topics"]=labels
                topic_groups += len(labels)
        if not args.check:
            if db.execute(f"PRAGMA foreign_key_check({TABLE})").fetchone():
                raise ValueError("Foreign key check failed for case passages")
            db.commit()
            export_files(args.out,terms)
        if args.review:
            args.review.parent.mkdir(parents=True,exist_ok=True)
            with args.review.open("w",encoding="utf8",newline="") as f:
                w=csv.writer(f);w.writerow(["case_id","kind","source_url","reason"]);w.writerows(rejected)
    result={"cases_with_passages":passage_cases,"specific_issue_records":topic_groups,"syllabus":counts["syllabus"],"headnote":counts["headnote"],
            "atlas":counts["atlas"],"held":len(rejected)}
    print(json.dumps(result,sort_keys=True))
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,default=Path("data/atlas.sqlite3"))
    p.add_argument("--catalog",type=Path,default=Path("docs/catalog/data"))
    p.add_argument("--syllabus",type=Path)
    p.add_argument("--headnotes",type=Path)
    p.add_argument("--atlas-csv",type=Path)
    p.add_argument("--out",type=Path,default=Path("docs/catalog/data/case-passages"))
    p.add_argument("--check",action="store_true")
    p.add_argument("--review",type=Path)
    import_passages(p.parse_args())
