"""Apply the two externally verified citation reviews to a merged Atlas database."""
import argparse
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from pilot_case_matches import PROJECT

OPINION_PDF = "https://www.govinfo.gov/content/pkg/USREPORTS-585/pdf/USREPORTS-585-296.pdf"
PASSAGE_URL = OPINION_PDF + "#page=8"
ROLE = "opinion of the Court"
CORNELL_GUIDE = "https://convokit.cornell.edu/documentation/supreme.html"
# The U.S. Reports page numbers differ from the PDF viewer's page numbers.
PAGES = (303, 403)
PAPERS = (
    ("10.1145/2187836.2187931",
     "Cristian Danescu-Niculescu-Mizil, Lillian Lee, Bo Pang, and Jon Kleinberg. 2012. "
     "Echoes of Power: Language Effects and Power Differences in Social Interaction. WWW 2012, pp. 699–708.",
     "https://doi.org/10.1145/2187836.2187931"),
    ("10.18653/v1/2020.sigdial-1.8",
     "Jonathan P. Chang, Caleb Chiam, Liye Fu, Andrew Wang, Justine Zhang, and Cristian Danescu-Niculescu-Mizil. "
     "2020. ConvoKit: A Toolkit for the Analysis of Conversations. SIGDIAL 2020, pp. 57–60.",
     "https://aclanthology.org/2020.sigdial-1.8/"),
)


def one(db, query, params):
    rows = db.execute(query, params).fetchall()
    if len(rows) != 1:
        raise ValueError(f"Expected one matching record for {params[0]}; found {len(rows)}")
    return tuple(rows[0])


def official_case(db, granule, case_name, cite, scdb, docket, date):
    return one(db, """SELECT c.id, m.source_id FROM research_official_opinions r
        JOIN research_source_ids m USING(source_key) JOIN cases c ON c.id=r.atlas_case_id
        JOIN case_sources cs ON cs.case_id=c.id JOIN sources s ON s.source_id=cs.source_id
        WHERE r.granule_id=? AND r.case_name=? AND r.reporter_citation=? AND cs.source_case_id=?
        AND c.docket_number=? AND c.decision_date=? AND r.source_key='govinfo_usreports'
        AND r.atlas_match_status='Matched' AND s.release_id='SCDB_2026_01'
        AND (c.reporter_citation IS NULL OR c.reporter_citation='' OR c.reporter_citation=r.reporter_citation)""",
        (granule, case_name, cite, scdb, docket, date))


def apply_reviews(db):
    """Participate in the caller's transaction, including during a fresh seven-ZIP build."""
    if not db.in_transaction:
        raise ValueError("An active write transaction is required")
    citing, govinfo = official_case(db, "USREPORTS-585-296", "Carpenter v. United States", "585 U.S. 296",
                                   "2017-021", "16-402", "2018-06-22")
    cited, _ = official_case(db, "USREPORTS-573-373", "Riley v. California", "573 U.S. 373",
                             "2013-065", "13-132", "2014-06-25")
    cornell, = one(db, """SELECT source_id FROM research_source_ids JOIN research_sources USING(source_key)
                       WHERE source_key=? AND source_url=?""", ("convokit_supreme", CORNELL_GUIDE))
    db.execute("""CREATE TABLE IF NOT EXISTS case_citation_passages (
        citing_case_id INTEGER NOT NULL, cited_case_id INTEGER NOT NULL, source_id INTEGER NOT NULL,
        locator TEXT NOT NULL, opinion_role TEXT NOT NULL,
        citing_page INTEGER NOT NULL CHECK(citing_page>0), cited_page INTEGER NOT NULL CHECK(cited_page>0),
        PRIMARY KEY(citing_case_id,cited_case_id,source_id,locator,opinion_role,citing_page,cited_page),
        FOREIGN KEY(citing_case_id,cited_case_id,source_id,locator,opinion_role)
            REFERENCES case_citations(citing_case_id,cited_case_id,source_id,locator,opinion_role)
    ) WITHOUT ROWID""")
    edge = (citing, cited, govinfo, PASSAGE_URL, ROLE)
    db.execute("""INSERT INTO case_citations (citing_case_id,cited_case_id,source_id,locator,opinion_role)
                  VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING""", edge)
    db.execute("""INSERT INTO case_citation_passages
        (citing_case_id,cited_case_id,source_id,locator,opinion_role,citing_page,cited_page)
        VALUES (?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""", (*edge, *PAGES))
    db.execute("""CREATE TABLE IF NOT EXISTS source_publication_credits (
        source_id INTEGER NOT NULL REFERENCES sources(source_id), doi TEXT NOT NULL,
        citation TEXT NOT NULL, url TEXT NOT NULL, guidance_url TEXT NOT NULL,
        PRIMARY KEY(source_id,doi)) WITHOUT ROWID""")
    db.execute("""CREATE VIEW IF NOT EXISTS source_bibliography AS
        SELECT source_id,'dataset' AS entry_type,citation,url,NULL AS doi,NULL AS guidance_url FROM sources
        UNION ALL SELECT source_id,'publication',citation,url,doi,guidance_url FROM source_publication_credits""")
    for doi, citation, url in PAPERS:
        db.execute("""INSERT INTO source_publication_credits(source_id,doi,citation,url,guidance_url)
                      VALUES (?,?,?,?,?) ON CONFLICT(source_id,doi) DO NOTHING""",
                   (cornell, doi, citation, url, CORNELL_GUIDE))
        stored = one(db, """SELECT citation,url,guidance_url FROM source_bibliography
                            WHERE doi=? AND source_id=? AND entry_type='publication'""", (doi, cornell))
        if stored != (citation, url, CORNELL_GUIDE):
            raise ValueError(f"Existing bibliography entry differs for {doi}; review before changing it.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=PROJECT / "data/atlas.sqlite3")
    path = parser.parse_args().db.resolve()
    with closing(sqlite3.connect(path.as_uri()+"?mode=rw", uri=True, timeout=60)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            db.execute("BEGIN IMMEDIATE")
            apply_reviews(db)
        print(f"Citation reviews applied to {path}" if db.total_changes else f"Citation reviews already present in {path}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, sqlite3.Error) as exc:
        sys.exit(f"Citation update stopped: {exc}")
