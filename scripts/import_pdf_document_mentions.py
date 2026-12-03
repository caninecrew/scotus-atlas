"""Import reviewed, document-level GovInfo references into the authoritative Atlas database."""
import argparse
import csv
from contextlib import closing
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3

from merge_research import snapshot

ROOT = Path(__file__).resolve().parents[1]
REL = "reported_document_mentions_case"
VERIFIED = {"verified_named_reference", "verified_corroborated_reference"}
STATES = VERIFIED | {"occurrence_only", "unresolved", "rejected"}
TABLES = (
    """CREATE TABLE IF NOT EXISTS pdf_mention_reviews (
        review_id TEXT PRIMARY KEY, govinfo_source_id INTEGER NOT NULL REFERENCES sources(source_id),
        reviewed_candidates INTEGER NOT NULL, verified_mentions INTEGER NOT NULL,
        pdf_ledger_sha256 TEXT NOT NULL, cap_ledger_sha256 TEXT NOT NULL, cap_pairs INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS pdf_document_mentions (
        review_id TEXT NOT NULL REFERENCES pdf_mention_reviews(review_id), granule_id TEXT NOT NULL,
        source_case_id INTEGER NOT NULL REFERENCES cases(id), mentioned_case_id INTEGER NOT NULL REFERENCES cases(id),
        pdf_page INTEGER NOT NULL CHECK(pdf_page>0), evidence TEXT NOT NULL CHECK(json_valid(evidence)),
        PRIMARY KEY(review_id,granule_id,mentioned_case_id)) WITHOUT ROWID""",
    """CREATE TABLE IF NOT EXISTS pdf_review_cap_references (
        review_id TEXT NOT NULL REFERENCES pdf_mention_reviews(review_id),
        citing_case INTEGER NOT NULL REFERENCES cases(id), cited_case INTEGER NOT NULL REFERENCES cases(id),
        cap_citing_id INTEGER NOT NULL, cap_cited_id INTEGER NOT NULL,
        evidence TEXT NOT NULL CHECK(json_valid(evidence)),
        PRIMARY KEY(review_id, citing_case, cited_case)) WITHOUT ROWID""",
    """CREATE INDEX IF NOT EXISTS pdf_document_mentions_target ON pdf_document_mentions(mentioned_case_id,review_id)""",
)


def file_hash(path):
    with path.open('rb') as file:
        h = hashlib.sha256()
        for block in iter(lambda: file.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def identities(db):
    cases = {}
    for key, case, day in db.execute("""SELECT DISTINCT cs.source_case_id,c.id,c.decision_date
            FROM case_sources cs JOIN cases c ON c.id=cs.case_id JOIN sources s USING(source_id)
            WHERE s.release_id GLOB 'SCDB*'"""):
        if cases.setdefault(key, (case,day)) != (case,day):
            raise ValueError("Ambiguous Atlas crosswalk: " + key)
    if not cases:
        raise ValueError("No Atlas case-source identifiers found")
    official = {(c, cite, url, granule) for c,cite,url,granule in db.execute(
        """SELECT atlas_case_id,reporter_citation,pdf_url,granule_id FROM research_official_opinions
        WHERE source_key='govinfo_usreports' AND atlas_match_status='Matched'""")}
    source, = db.execute("SELECT source_id FROM research_source_ids WHERE source_key='govinfo_usreports'").fetchall()
    return cases, official, source[0]


def load_rows(db, stage_dir, data, evidence, review_id):
    cases, official, source = identities(db)
    with closing(sqlite3.connect((stage_dir/'progress.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)) as stage:
        stage.row_factory = sqlite3.Row
        stage.execute('BEGIN')
        docs = {r['id']:r for r in stage.execute('SELECT * FROM documents')}
        pending = {(a,b):(n,c) for a,b,n,c in stage.execute('SELECT citing,target,locator,citation FROM candidates')}
    total = len(pending)
    current = None
    verified = 0
    with evidence.open(encoding='utf-8',newline='') as stream:
        for r in csv.DictReader(stream):
            a,b = r['citing'],r['target']
            expected = pending.pop((a,b),None)
            if expected != (int(r.get('candidate_pdf_page') or r['pdf_page']),r['citation']) or r['status'] not in STATES:
                raise ValueError(f"Candidate missing, repeated or changed: {a} / {b}")
            if r['status'] == 'occurrence_only':
                db.execute('INSERT INTO occurrences VALUES (?,?)',(a,b))
            if r['status'] not in VERIFIED:
                continue
            if r['relationship'] != REL or a == b:
                raise ValueError(f"Unexpected relationship: {a} / {b}")
            ca,da = cases[a]
            cb,db_date = cases[b]
            if (ca,cb,da,db_date) != (int(r['citing_atlas_id']),int(r['target_atlas_id']),r['citing_date'],r['target_date']):
                raise ValueError(f"Authority and review identities differ: {a} / {b}")
            doc = docs[a]
            granule = Path(doc['url']).stem
            if (ca,doc['citation'],doc['url'],granule) not in official:
                raise ValueError(f"Official granule is not matched to the citing catalog record: {a}")
            if (r['source_url'],r['pdf_sha256'],r['file_sha256']) != (doc['url'],doc['pdf_hash'],doc['file_hash']):
                raise ValueError(f"Staging provenance differs: {a}")
            if current != a:
                path = (data if doc['status']=='published' else stage_dir)/'opinions'/(a+'.json')
                blob = path.read_bytes()
                item = json.loads(blob)
                if (hashlib.sha256(blob).hexdigest(),item['case'],item['source'],item['sha256']) != (doc['file_hash'],a,doc['url'],doc['pdf_hash']):
                    raise ValueError(f"Source file differs from staging: {a}")
                pages = item['pages']
                current = a
            page = int(r['pdf_page'])
            start,end,excerpt_start = (int(r[k]) for k in ('match_start','match_end','excerpt_start'))
            excerpt = r['excerpt']
            if not 1 <= page <= len(pages):
                raise ValueError(f"Page outside source: {a}")
            text = pages[page-1]
            if (not 0 <= excerpt_start <= start < end <= excerpt_start+len(excerpt)
                    or text[start:end] != r['matched_text'] or text[excerpt_start:excerpt_start+len(excerpt)] != excerpt
                    or r['page_url'] != doc['url']+'#page='+str(page)):
                raise ValueError(f"Page evidence differs: {a} / {b}")
            db.execute('INSERT INTO incoming_mentions VALUES (?,?,?,?,?,?)',
                       (review_id,granule,ca,cb,page,json.dumps(r,ensure_ascii=False,separators=(',',':'))))
            verified += 1
    if pending or not total:
        raise ValueError(f"Incomplete review. Unaccounted candidates: {len(pending)}")
    return total,verified,source,cases


def prepare_cap(db, pair_file, metadata, review_id, cases):
    if pair_file is None:
        return 0
    with gzip.open(metadata,'rt',encoding='utf-8') as f:
        cap=json.load(f)
    with pair_file.open(encoding='utf-8',newline='') as f:
        for r in csv.DictReader(f):
            a,b=r['citing_scdb_id'],r['target_scdb_id']
            ca,da=cases[a]
            cb,dt=cases[b]
            left,right=cap['cases'][a],cap['cases'][b]
            indices=cap['references'][a][b]
            given=[int(x) for x in r['cap_opinion_indices'].split(',') if x.strip()]
            if (r['relationship']!='CAP_record_cites_CAP_record'
                    or (ca,cb,da,dt)!=(int(r['citing_atlas_id']),int(r['target_atlas_id']),r['citing_date'],r['target_date'])
                    or (left[0],left[2],left[4])!=(int(r['cap_citing_case_id']),da,r['cap_citing_case_url'])
                    or (right[0],right[1],right[2],right[4])!=(int(r['cap_cited_case_id']),r['cited_reporter_citation'],dt,r['cap_cited_case_url'])
                    or sorted(given)!=sorted(indices)
                    or not db.execute('SELECT 1 FROM occurrences WHERE a=? AND b=?',(a,b)).fetchone()):
                raise ValueError(f"Harvard CAP evidence differs: {a} / {b}")
            db.execute('INSERT INTO incoming_cap VALUES(?,?,?,?,?,?)',(review_id,ca,cb,left[0],right[0],json.dumps(r,ensure_ascii=False,separators=(',',':'))))
    return db.execute('SELECT count(*) FROM incoming_cap').fetchone()[0]


def run(path, stage, data, evidence, backup_dir, apply, pair_file=None, metadata=None):
    pdf_sha=file_hash(evidence)
    cap_sha=file_hash(pair_file) if pair_file else ''
    review_id=hashlib.sha256((pdf_sha+cap_sha).encode('ascii')).hexdigest()
    with closing(sqlite3.connect(path.resolve().as_uri()+('?mode=rw' if apply else '?mode=ro'),uri=True,timeout=90)) as db:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA temp_store=FILE')
        db.execute('CREATE TEMP TABLE incoming_mentions(run,granule,src,dst,page,evidence,PRIMARY KEY(granule,dst)) WITHOUT ROWID')
        db.execute('CREATE TEMP TABLE occurrences(a,b,PRIMARY KEY(a,b)) WITHOUT ROWID')
        db.execute('CREATE TEMP TABLE incoming_cap(run,src,dst,cap_src,cap_dst,evidence,PRIMARY KEY(src,dst)) WITHOUT ROWID')
        total,verified,source,cases = load_rows(db,stage,data,evidence,review_id)
        count_cap=prepare_cap(db,pair_file,metadata,review_id,cases)
        db.commit()
        if file_hash(evidence)!=pdf_sha or (pair_file and file_hash(pair_file)!=cap_sha):
            raise ValueError('Review file changed while being verified')
        print(f"{total:,} candidates accounted for, {verified:,} GovInfo passage references and {count_cap:,} separate Harvard CAP case pairs verified.",flush=True)
        if not apply:
            return
        def already_present():
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='pdf_mention_reviews'").fetchone():
                return False
            row = db.execute('SELECT govinfo_source_id,reviewed_candidates,verified_mentions,pdf_ledger_sha256,cap_ledger_sha256,cap_pairs FROM pdf_mention_reviews WHERE review_id=?',(review_id,)).fetchone()
            if not row:
                return False
            count = db.execute('SELECT count(*) FROM pdf_document_mentions WHERE review_id=?',(review_id,)).fetchone()[0]
            diff = db.execute('SELECT 1 FROM (SELECT * FROM incoming_mentions EXCEPT SELECT * FROM pdf_document_mentions WHERE review_id=?) LIMIT 1',(review_id,)).fetchone()
            cap_n=db.execute('SELECT count(*) FROM pdf_review_cap_references WHERE review_id=?',(review_id,)).fetchone()[0]
            cap_diff=db.execute('SELECT 1 FROM (SELECT * FROM incoming_cap EXCEPT SELECT * FROM pdf_review_cap_references WHERE review_id=?) LIMIT 1',(review_id,)).fetchone()
            if row != (source,total,verified,pdf_sha,cap_sha,count_cap) or count!=verified or cap_n!=count_cap or diff or cap_diff:
                raise ValueError('Stored review differs from its evidence')
            return True
        if already_present():
            print("Verified review already present.",flush=True)
            return
        from datetime import datetime, timezone
        backup = backup_dir/('atlas-before-pdf-mentions-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.sqlite3')
        snapshot(db,backup)
        with db:
            db.execute('BEGIN IMMEDIATE')
            if already_present():
                return
            for ddl in TABLES:
                db.execute(ddl)
            db.execute('INSERT INTO pdf_mention_reviews VALUES (?,?,?,?,?,?,?)',(review_id,source,total,verified,pdf_sha,cap_sha,count_cap))
            db.execute('INSERT INTO pdf_document_mentions SELECT * FROM incoming_mentions')
            db.execute('INSERT INTO pdf_review_cap_references SELECT * FROM incoming_cap')
            if not already_present() or db.execute('PRAGMA foreign_key_check(pdf_review_cap_references)').fetchone() or db.execute('PRAGMA foreign_key_check(pdf_document_mentions)').fetchone():
                raise ValueError('Imported evidence failed verification')
        print(f"Stored review {review_id} in {path}",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db',type=Path,default=ROOT/'data/atlas.sqlite3')
    parser.add_argument('--stage',type=Path,default=Path.home()/'atlas-pdf-stage')
    parser.add_argument('--data',type=Path,default=ROOT/'docs/catalog/data')
    parser.add_argument('--evidence',type=Path,required=True)
    parser.add_argument('--backup-dir',type=Path,default=ROOT/'data/backups')
    parser.add_argument('--cap-pairs',type=Path)
    parser.add_argument('--cap-index',type=Path)
    parser.add_argument('--apply',action='store_true',help='Back up Atlas, then import in one transaction')
    args=parser.parse_args()
    if bool(args.cap_pairs)!=bool(args.cap_index):
        parser.error('--cap-pairs and --cap-index must be supplied together')
    run(args.db,args.stage,args.data,args.evidence,args.backup_dir,args.apply,args.cap_pairs,args.cap_index)


if __name__=='__main__':
    main()
