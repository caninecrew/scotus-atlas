"""Export reproducible, page-level evidence for documents flagged by the Atlas PDF worker."""
import argparse
import csv
from collections import Counter, defaultdict
from contextlib import ExitStack, closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

KNOWN = ('shared citation', 'sparse page', 'check encoding', 'identical PDF')
CITE = re.compile(r'(\d{1,3})\s+U\.?\s*S\.?\s+(\d{1,4})')
REVIEW_FIELDS = ('id','citation','decided','source_url','staged_status','stored_flags','pages',
                 'pdf_sha256','json_sha256','disposition','reason','source_pages','evidence')
PAGE_FIELDS = ('id','kind','pdf_page','source_url','details','source_excerpt')


def catalog_targets(public_data):
    def read(path):
        return json.loads(path.read_bytes())
    index = read(public_data/'index.json')
    owners = defaultdict(set)
    def add(case_id, citation):
        match = CITE.fullmatch(citation or '')
        if match:
            owners[' U.S. '.join(match.groups())].add(case_id)
    for case_id, _, _, _, citations in index:
        for citation in citations:
            add(case_id, citation)
    for term in sorted({r[0][:4] for r in index}):
        for case_id, case in read(public_data/(term+'.json'))['cases'].items():
            official = case.get('official', [])
            cite = case.get('citation') or (official[0].get('cite') if len(official)==1 else '')
            add(case_id, cite)
    return owners


def verify_derivative(override, row, pages):
    if not isinstance(override,dict):
        return False
    if (override.get('pdf_sha256'),override.get('json_sha256'))!=(row['pdf_hash'],row['file_hash']):
        return False
    edits, annotations = override.get('edits'), override.get('page_notes',{})
    if not isinstance(edits,list) or not isinstance(annotations,dict) or not (edits or annotations):
        return False
    if any(not re.fullmatch(r'[1-9]\d*',k) or int(k)>len(pages) or not isinstance(v,str) or not v.strip()
           for k,v in annotations.items()):
        return False
    last = {}
    try:
        for edit in sorted(edits,key=lambda x:(x['pdf_page'],x['start'])):
            n,i,j=edit['pdf_page'],edit['start'],edit['end']
            if not all(type(v) is int for v in (n,i,j)) or not 1<=n<=len(pages):
                return False
            if not last.get(n,0)<=i<j<=len(pages[n-1]) or not isinstance(edit['replacement'],str):
                return False
            if pages[n-1][i:j]!=edit['original']:
                return False
            last[n]=j
    except (KeyError,TypeError,ValueError):
        return False
    return True


def audit_flagged_documents(db, public_data, stage, out, targets=None, decisions=None):
    public_data, stage, out = map(Path,(public_data,stage,out))
    if targets is None:
        targets = catalog_targets(public_data)
    if decisions is None:
        decisions = Path(__file__).with_name('document-source-decisions.json')
    verified = json.loads(Path(decisions).read_bytes())
    override_path = Path(decisions).with_name('document-reader-overrides.json')
    overrides = json.loads(override_path.read_bytes()) if override_path.exists() else {}
    out.mkdir(parents=True, exist_ok=True)
    query = """SELECT id,citation,decided,url,status,flags,pages,pdf_hash,file_hash
               FROM documents WHERE flags != '' OR status='failed' ORDER BY id"""
    cursor = db.execute(query)
    cols = [s[0] for s in cursor.description]
    held, released, reviewed = 0, 0, 0
    marks = Counter()
    with ExitStack() as files:
        def writer(name, fields):
            f = files.enter_context((out/(name+'.csv.tmp')).open('w',encoding='utf-8',newline=''))
            w = csv.DictWriter(f,fields)
            w.writeheader()
            return w
        review = writer('document-review',REVIEW_FIELDS)
        evidence = writer('document-pages',PAGE_FIELDS)
        for raw in cursor:
            row = dict(zip(cols,raw))
            key, url, flags = row['id'], row['url'], row['flags']
            if not re.fullmatch(r'\d{4}-\d+',key):
                raise ValueError('Invalid Atlas identifier: '+key)
            remaining = flags
            present = []
            for flag in KNOWN:
                if flag in remaining:
                    present.append(flag)
                    remaining = remaining.replace(flag,'')
            issues = []
            locators = set()
            if remaining.strip(', '):
                issues.append('Unrecognized review flag: '+remaining.strip(', '))
            def add(kind, detail, page=None, excerpt=''):
                evidence.writerow(dict(id=key,kind=kind,pdf_page=page or '',source_url=url+(f'#page={page}' if page else ''),
                                       details=detail,source_excerpt=excerpt))
                if page: locators.add(page)
            meta = dict(id=key,citation=row['citation'],decided=row['decided'],source_url=url,staged_status=row['status'],
                        stored_flags=flags,pages=row['pages'],pdf_sha256=row['pdf_hash'],json_sha256=row['file_hash'])
            def hold(reason, pages='', summary=''):
                nonlocal held
                held += 1
                review.writerow(dict(meta, disposition='hold',reason=reason,source_pages=pages,evidence=summary))
            if row['status'] not in ('published','extracted'):
                hold('Unfinished staging status. Inspect the staging error and recover the document first.')
                continue
            source_dir = public_data if row['status']=='published' else stage
            path = source_dir/'opinions'/(key+'.json')
            try:
                blob = path.read_bytes()
                if sha256(blob).hexdigest()!=row['file_hash']:
                    raise ValueError('staging JSON SHA-256 mismatch')
                doc = json.loads(blob)
                if (doc['case'],doc['citation'],doc['date'],doc['source'],doc['sha256']) != (
                        key,row['citation'],row['decided'],url,row['pdf_hash']):
                    raise ValueError('source metadata mismatch')
                pages = doc['pages']
                if not isinstance(pages,list) or len(pages)!=row['pages'] or not pages or not all(isinstance(p,str) for p in pages):
                    raise ValueError('invalid or mismatched page array')
            except (OSError,ValueError,KeyError,TypeError) as exc:
                hold('Artifact verification failed: '+str(exc))
                continue
            owners = sorted(targets.get(row['citation'], ()))
            duplicates = [r[0] for r in db.execute('SELECT id FROM documents WHERE pdf_hash=? AND id!=? ORDER BY id',(row['pdf_hash'],key))]
            if len(owners)!=1 or owners!=[key]:
                add('shared citation', 'Atlas citation owners: '+', '.join(owners))
            if duplicates:
                add('identical PDF','Same staging PDF digest: '+', '.join(duplicates))
            sparse = [n for n,p in enumerate(pages,1) if len(p.strip())<30]
            for n in sparse:
                add('sparse page',f'{len(pages[n-1].strip())} stripped characters',n,pages[n-1])
            damaged = sum(t.count('\ufffd') for t in pages)
            if damaged>5:
                for n,t in enumerate(pages,1):
                    for match in re.finditer('\ufffd+',t):
                        i,j=match.span()
                        add('replacement character',f'Unicode code point offsets {i} to {j}, end exclusive',
                            n,t[max(0,i-42):j+42])
            expected = {name for name,truth in zip(KNOWN,(owners!=[key], bool(sparse), damaged>5, bool(duplicates))) if truth}
            if expected!=set(present):
                issues.append('Stored and recalculated flags differ: reevaluate against the full current catalog and staging cohort.')
            note = verified.get(key)
            if note and (note['url'],note['citation'],note['pages'],note['pdf_sha256'])==(url,row['citation'],len(pages),row['pdf_hash']):
                reviewed+=1
                add('original PDF review',note['evidence'])
                if note['sample_json_sha256']!=row['file_hash']:
                    issues.append('Review used the same source PDF but a different extracted JSON. Recheck character offsets before applying a correction.')
                if note.get('stored_flags',flags)!=flags:
                    issues.append('The staging flags changed after the source review.')
                reason=note['reason']
                if note.get('disposition')=='release_text' and not issues:
                    if not note.get('source_pages') or not note.get('evidence'):
                        raise ValueError('Incomplete source decision: '+key)
                    override = overrides.get(key)
                    if note.get('reader_override_required'):
                        if not verify_derivative(override,row,pages):
                            hold('The required, hash-bound display correction is absent or invalid.',note['source_pages'],note['evidence'])
                            continue
                    elif expected!={'sparse page'} or override:
                        hold('An annotated or case-only derivative is required for this source.',note['source_pages'],note['evidence'])
                        continue
                    released+=1
                    review.writerow(dict(meta,disposition='release_text',reason=reason,source_pages=note['source_pages'],evidence=note['evidence']))
                else:
                    hold(' '.join([reason,*issues]),note['source_pages'],note['evidence'])
            else:
                if note:
                    issues.append('The supplied source review describes a different document version.')
                work=[]
                if 'shared citation' in expected: work.append('Compare each named case and disposition on the cited reporter page.')
                if 'identical PDF' in expected: work.append('Identify reported events within the identical scans before assigning them to case IDs.')
                if sparse: work.append('Inspect the listed original pages for graphics, substantive text or blank leaves.')
                if damaged>5: work.append('Compare each listed replacement character with the page image.')
                if not work and not issues: work.append('Inspect the stored flag and original scan.')
                hold(' '.join([*issues,*work]), ', '.join(map(str,sorted(locators))),
                     'See document-pages.csv for page evidence, competing Atlas IDs and scan links.')
            marks.update(present)
    for name in ('document-review','document-pages'):
        (out/(name+'.csv.tmp')).replace(out/(name+'.csv'))
    return dict(rows=held+released, original_documents_checked=reviewed, hold=held, release_text=released, stored_flags=dict(marks))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',required=True,type=Path)
    p.add_argument('--data',required=True,type=Path,help='Public docs/catalog/data')
    p.add_argument('--stage',required=True,type=Path,help='Directory holding extracted opinions/')
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--decisions',type=Path,help='Source review JSON (default adjacent to this script)')
    a=p.parse_args()
    with closing(sqlite3.connect(a.db.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('BEGIN')
        result=audit_flagged_documents(db,a.data,a.stage,a.out,decisions=a.decisions)
        print(json.dumps(result,indent=2))
if __name__=='__main__':
    main()
