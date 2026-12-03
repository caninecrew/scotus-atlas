"""Read-only checks of Atlas source attribution, source record locators and precedent evidence."""
import argparse
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

from apply_citation_reviews import CORNELL_GUIDE, PAPERS, PAGES, PASSAGE_URL, ROLE
from pilot_case_matches import PROJECT, TARGETS, uri

# A locator can be a release-specific row key or an upstream URL plus a key.
RESEARCH = {
    "official_opinions": ("govinfo_usreports", "granule_id record_url pdf_url source_locator source_record_id"),
    "opinions": ("courtlistener_opinions_*", "opinion_id courtlistener_cluster_id source_url source_record_id"),
    "opinion_text": ("courtlistener_opinions_*", "opinion_id part_number source_record_id"),
    "case_citations": ("courtlistener_citations_*", "edge_id citing_opinion_id cited_opinion_id source_record_id"),
    "arguments": ("convokit_supreme", "session_id source_record_id source_locator"),
    "argument_turns": ("convokit_supreme", "session_id turn_id source_record_id source_locator"),
    "briefs": ("uc_merced_amici_space", "brief_key source_record_id"),
    "brief_signers": ("uc_merced_amici_space", "brief_key brief_signer_key source_record_id"),
    "nominations": ("senate_scotus_nominations", "nomination_id source_record_locator"),
    "case_matches": ("*", "source_key source_record_id"),
}
ROW_SOURCES = {
    "senate_nominations": "atlas-nominations-*", "govinfo_flite_decisions": "atlas-flite-*",
    "berkeley_web_citations": "atlas-webcites-*", "congress_justices": "CONAN-supreme-court-justices-*",
    "congress_cases_cited": "CONAN-cases-cited-*", "congress_overruled_decisions": "CONAN-decisions-overruled-*",
    "congress_unconstitutional_laws": "CONAN-unconstitutional-laws-*",
}


def starts_url(value):
    try:
        u = urlsplit(value or "")
        return u.scheme in ("https", "http") and bool(u.hostname)
    except ValueError:
        return False


def missing(field):
    return f"trim(coalesce({field},''))=''"


def audit(db):
    failures = []
    reviews = []
    def check(label, count):
        print(f"{'FAIL' if count else 'PASS'} {label}" + (f" ({count:,} issues)" if count else ""), flush=True)
        if count:
            failures.append(label)

    def n(sql, args=()):
        return db.execute(sql, args).fetchone()[0]

    def review(message):
        print("REVIEW", message, flush=True)
        reviews.append(message)

    catalog = list(db.execute("SELECT source_id,citation,url,release_id,file_name FROM sources"))
    check(f"Bibliographic text, URL format, release and filename for {len(catalog)} catalog entries",
          sum(not (cite and cite.strip() and starts_url(url) and release and filename)
              for _, cite, url, release, filename in catalog))
    if not n("SELECT count(*) FROM sqlite_schema WHERE name='research_source_ids'"):
        raise ValueError("The research merge is absent from this database snapshot. Run after the live merge, or pass --db PATH to a completed build.")
    count = n("SELECT count(*) FROM research_sources")
    check(f"Publisher metadata and corresponding Atlas source for {count} research catalog entries", n("""
        SELECT count(*) FROM research_sources r LEFT JOIN research_source_ids i USING(source_key)
        LEFT JOIN sources s USING(source_id) WHERE trim(r.publisher)='' OR trim(r.dataset_title)=''
        OR trim(r.release)='' OR trim(r.retrieval_date)='' OR s.citation IS NOT r.suggested_citation
        OR s.url IS NOT r.source_url OR s.release_id IS NOT 'research:'||r.source_key"""))
    check("Cases have a source and SCDB identifiers resolve to original case records", n("""
        WITH original AS (SELECT source_id,caseId FROM scdb_raw GROUP BY 1,2
                          UNION SELECT source_id,source_case_id FROM scdb_case_only_raw)
        SELECT (SELECT count(*) FROM (SELECT id FROM cases EXCEPT SELECT case_id FROM case_sources))
             + (SELECT count(*) FROM case_sources s JOIN sources src USING(source_id)
                LEFT JOIN original r ON (r.source_id,r.caseId)=(s.source_id,s.source_case_id)
                WHERE src.release_id GLOB 'SCDB*' AND (r.caseId IS NULL OR trim(s.source_case_id)=''))"""))
    check("Votes resolve to the cited source vote and case", n("""
        SELECT count(*) FROM votes v LEFT JOIN scdb_raw r ON (r.source_id,r.voteId)=(v.source_id,v.source_vote_id)
        LEFT JOIN case_sources c ON (c.source_id,c.case_id)=(v.source_id,v.case_id)
        WHERE r.voteId IS NULL OR c.source_case_id IS NOT r.caseId OR trim(v.source_vote_id)=''"""))
    for table, release in ROW_SOURCES.items():
        check(f"{table}: source dataset and row number", n(f"""SELECT count(*) FROM {table} r
            LEFT JOIN sources s USING(source_id) WHERE r.source_row<1 OR s.source_id IS NULL OR s.release_id NOT GLOB ?""",
            (release,)))
    for table, column, filename in (("fjc_demographics","demographics_source_id","demographics.csv"),
                                    ("fjc_judicial_service","service_source_id","federal-judicial-service.csv")):
        check(f"{table}: FJC file and judge identifier", n(f"""SELECT count(*) FROM {table} r
            LEFT JOIN fjc_imports i USING(import_id) LEFT JOIN sources s ON s.source_id=i.{column}
            WHERE {missing('r.nid')} OR s.source_id IS NULL OR s.url NOT LIKE ?""", ("%/"+filename,)))
    check("Justice identities resolve to SCDB vote records", n("""
        SELECT count(*) FROM (SELECT justice_id FROM justices EXCEPT SELECT justice_id FROM votes)"""))
    check("President identities resolve to FJC appointment or Senate nomination records", n("""
        SELECT count(*) FROM (SELECT president_id FROM presidents EXCEPT SELECT president_id FROM justice_appointments
        EXCEPT SELECT reappointing_president_id FROM justice_appointments EXCEPT SELECT president_id FROM senate_nominations)"""))
    for table, (source_pattern, fields) in RESEARCH.items():
        conditions = [missing("r."+field) for field in fields.split()]
        conditions.extend(("i.source_id IS NULL", "r.source_key NOT GLOB ?"))
        total, gaps = db.execute(f"""SELECT count(*),coalesce(sum({' OR '.join(conditions)}),0)
            FROM research_{table} r LEFT JOIN research_source_ids i USING(source_key)""", (source_pattern,)).fetchone()
        check(f"research_{table}: source and record locators in {total:,} rows", gaps)
    if n("SELECT count(*) FROM sqlite_schema WHERE name='research_match_evidence'"):
        total = n("SELECT count(*) FROM research_match_evidence")
        check(f"Source records and original SCDB dockets for {total:,} additional case links", n("""
            WITH dockets AS (
                SELECT source_id,caseId,docketId FROM scdb_raw GROUP BY 1,2,3 UNION
                SELECT source_id,source_case_id,json_extract(record_json,'$.docketId') FROM scdb_case_only_raw)
            SELECT count(*) FROM research_match_evidence g
            LEFT JOIN case_sources cs ON (cs.source_id,cs.source_case_id)=(g.scdb_source_id,g.scdb_case_id)
            LEFT JOIN dockets d ON (d.source_id,d.caseId,d.docketId)=(g.scdb_source_id,g.scdb_case_id,g.scdb_docket_id)
            WHERE cs.case_id IS NOT g.case_id OR d.docketId IS NULL OR NOT json_valid(g.evidence) OR trim(g.method)=''
                OR NOT EXISTS (SELECT 1 FROM research_case_links l
                    WHERE l.record_table=g.kind AND l.record_id=g.record_id AND l.atlas_case_id=g.case_id
                    AND l.atlas_match_status='Matched')"""))
    check("Database foreign keys, including opinion, transcript and brief parent records",
          sum(1 for _ in db.execute("PRAGMA foreign_key_check")))
    # Locate the quoted citation in the exact direction and role column of the Congress export.
    check("Congress overruling and overruled citations point to the correct source passages", n("""
        SELECT count(*) FROM congress_precedent_citations p JOIN congress_overruled_decisions d USING(source_id,source_row)
        WHERE substr(CASE p.role WHEN 'overruling' THEN d.overruling_decision ELSE d.overruled_decisions END,
                     p.text_offset+1,length(p.citation_text))<>p.citation_text OR trim(p.citation_text)=''"""))
    pair = "citing_case_id,cited_case_id,source_id"
    derived = f"SELECT {pair} FROM research_precedents"
    stored = f"""SELECT {pair} FROM case_citations JOIN research_source_ids USING(source_id)
                 WHERE source_key GLOB 'courtlistener_citations_*' AND locator='research_precedent_evidence'
                 AND opinion_role=''"""
    diff = sum(n(f"SELECT count(*) FROM ({left} EXCEPT {right})") for left,right in ((derived,stored),(stored,derived)))
    diff += n("""SELECT count(*) FROM case_citations JOIN research_source_ids USING(source_id)
                 WHERE source_key GLOB 'courtlistener_citations_*' AND (locator<>'research_precedent_evidence'
                 OR opinion_role<>'')""")
    check("CourtListener case pairs agree in both directions with their underlying opinion-edge evidence", diff)

    print("\nPublished-source spot checks", flush=True)
    for case in TARGETS:
        hits = n("""SELECT count(*) FROM research_official_opinions r JOIN cases c ON c.id=r.atlas_case_id
            JOIN case_sources cs ON cs.case_id=c.id JOIN sources s USING(source_id)
            WHERE r.granule_id=? AND r.reporter_citation=? AND c.docket_number=? AND c.decision_date=?
            AND cs.source_case_id=? AND s.release_id='SCDB_2026_01'""",
            (case.granule, case.cite, case.docket, case.date, case.scdb))
        check(f"{case.name}, {case.cite} ({case.date[:4]}), official record and Atlas decision date", int(hits != 1))
    riley_link = False
    for target, cite, page in (("Katz","389 U.S. 347",304), ("Riley","573 U.S. 373",303)):
        present = n("""SELECT count(*) FROM case_citations p JOIN cases target ON target.id=p.cited_case_id
            JOIN case_sources cs ON cs.case_id=p.citing_case_id JOIN sources s ON s.source_id=cs.source_id
            WHERE cs.source_case_id='2017-021' AND s.release_id='SCDB_2026_01' AND target.reporter_citation=?""", (cite,))
        if target == "Riley":
            riley_link = bool(present)
        label = f"Carpenter cites {target}; 585 U.S. 296, {page} (2018)"
        if present:
            print("PASS", label)
        else:
            review(label + " appears in the published opinion but is missing from the case graph.")
    print("Official text: https://www.govinfo.gov/content/pkg/USREPORTS-585/pdf/USREPORTS-585-296.pdf")

    if n("SELECT count(*) FROM sqlite_schema WHERE name='case_citation_passages'"):
        passages = n("""SELECT count(*) FROM case_citation_passages p
            JOIN research_source_ids i USING(source_id)
            JOIN research_official_opinions a ON a.atlas_case_id=p.citing_case_id AND a.source_key=i.source_key
            JOIN research_official_opinions b ON b.atlas_case_id=p.cited_case_id AND b.source_key=i.source_key
            WHERE i.source_key='govinfo_usreports' AND a.granule_id='USREPORTS-585-296' AND b.granule_id='USREPORTS-573-373'
            AND p.locator=? AND p.opinion_role=? AND p.citing_page=? AND p.cited_page=?""", (PASSAGE_URL, ROLE, *PAGES))
        check("Official Carpenter-to-Riley citation identifies the majority passage and both printed pages", int(passages != 1))
    elif riley_link:
        review("The Riley case link exists; its official pinpoint evidence is missing.")

    has_bibliography = n("SELECT count(*) FROM sqlite_schema WHERE name='source_bibliography'")
    missing_papers = []
    for doi, reference, url in PAPERS:
        if not has_bibliography or not n("""SELECT count(*) FROM source_bibliography b JOIN research_source_ids i USING(source_id)
            WHERE i.source_key='convokit_supreme' AND b.entry_type='publication' AND b.doi=? AND b.citation=?
            AND b.url=? AND b.guidance_url=?""", (doi, reference, url, CORNELL_GUIDE)):
            missing_papers.append((reference, url))
    if missing_papers:
        review("Cornell's corpus bibliography is missing the following verified publication credits:")
        for reference, url in missing_papers:
            print(f"  {reference} {url}")
        print("  Publisher guidance:", CORNELL_GUIDE)
    else:
        print("PASS Cornell's corpus bibliography includes both publisher-requested works and their identifiers.")
    print(f"\n{len(failures)} failed checks; {len(reviews)} items for review. Checks use the local database; external verification is sampled.")
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=PROJECT/"data/atlas.sqlite3")
    opts = parser.parse_args()
    with closing(sqlite3.connect(uri(opts.db), uri=True, timeout=30)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        print(f"Read-only citation audit of {opts.db.resolve()}", flush=True)
        return audit(db)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, sqlite3.Error) as exc:
        sys.exit(f"Citation audit stopped: {exc}")
