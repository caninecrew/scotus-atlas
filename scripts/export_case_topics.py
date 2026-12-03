"""Export specific issue topics attached to SCDB issue/vote groups in Atlas.

The numeric codes refer to https://scdb.la.psu.edu/online-codebook/issue/.
Labels describe the classified subject without asserting a holding.
"""
import argparse
from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory


TOPICS = {
    10010: "coerced confessions",
    10020: "habeas corpus challenges to detention",
    10030: "plea bargaining",
    10040: "whether a new legal protection applies to earlier events",
    10050: "searches and seizures",
    10060: "searches and seizures involving vehicles",
    10070: "searches and seizures under federal crime-control legislation",
    10080: "contempt of court or Congress",
    10090: "the privilege against self-incrimination",
    10100: "Miranda warnings before custodial questioning",
    10110: "self-incrimination and immunity from prosecution",
    10120: "the right to a lawyer",
    10130: "constitutional limits on the death penalty",
    10140: "constitutional limits on punishments other than the death penalty",
    10150: "identification of suspects in a lineup",
    10160: "access to evidence before a criminal trial",
    10170: "the constitutional protection against double jeopardy",
    10180: "state laws imposing criminal punishment retroactively",
    10200: "potential jury prejudice from statements or evidence",
    10210: "outside contact with jurors",
    10220: "the instructions given to a jury",
    10230: "questioning prospective jurors",
    10240: "the effect of a defendant’s clothing or appearance on a jury",
    10250: "the jury’s role in a death penalty case",
    10260: "the effect of pretrial publicity on a jury",
    10270: "the right to confront or question witnesses",
    10300: "the defense of entrapment",
    10310: "whether available remedies must be tried first",
    10330: "the presentation, admissibility or sufficiency of evidence",
    10340: "a request to postpone an execution",
    10370: "federal rules for criminal proceedings",
    10380: "the meaning of a criminal assault statute",
    10390: "the meaning of a bank robbery statute",
    10400: "the meaning of a criminal conspiracy statute",
    10410: "criminal laws on escape from custody",
    10420: "criminal laws on false statements",
    10440: "criminal laws governing firearms",
    10450: "the interpretation of criminal fraud laws",
    10460: "criminal laws governing gambling",
    10470: "the federal Hobbs Act",
    10480: "immigration-related criminal offenses",
    10490: "criminal offenses under federal tax law",
    10500: "the Mann Act and related criminal statutes",
    10510: "criminal laws governing drugs or alcohol",
    10520: "criminal laws on obstruction of justice",
    10530: "criminal laws on perjury",
    10540: "the federal Travel Act",
    10550: "criminal laws on war crimes",
    10560: "criminal sentencing guidelines",
    10580: "the right to trial by jury",
    10590: "the right to a speedy trial",
    20010: "voting rights",
    20020: "rights under the Voting Rights Act",
    20030: "access to the ballot for candidates or parties",
    20040: "racial desegregation",
    20050: "racial segregation in schools",
    20060: "workplace discrimination",
    20070: "affirmative action",
    20075: "slavery or indentured service",
    20080: "sit-in protests against racial discrimination",
    20090: "the drawing of electoral districts",
    20100: "the rights of debtors",
    20110: "deportation",
    20120: "employment rights of noncitizens",
    20130: "sex discrimination outside the workplace",
    20140: "workplace discrimination based on sex",
    20150: "the rights of Native peoples",
    20160: "state jurisdiction over Native peoples",
    20170: "the legal rights of minors",
    20180: "constitutional protections for people living in poverty",
    20190: "public benefits provided by statute",
    20200: "the rights of children born to unmarried parents",
    20210: "the rights of people with disabilities",
    20220: "residency requirements or distinctions based on residence",
    20230: "the rights of people subject to the military draft",
    20240: "active-duty military service",
    20250: "the rights of military veterans",
    20260: "permanent residency under immigration law",
    20270: "citizenship under immigration and naturalization law",
    20280: "loss of citizenship",
    20290: "immigration status and access to public education",
    20300: "immigration status and eligibility for public benefits",
    20320: "appointing counsel for people unable to afford a lawyer",
    20330: "the adequacy of legal representation for people unable to afford counsel",
    20340: "payment of fines by people unable to afford them",
    20350: "court costs or filing fees for people unable to afford them",
    20360: "the Supreme Court docketing fee for people unable to afford it",
    20370: "access to transcripts for people unable to afford them",
    20380: "access to psychiatric assistance for people unable to afford it",
    20400: "liability under civil rights legislation",
    30020: "First Amendment protections for commercial speech",
    30030: "defamation and freedom of speech",
    30040: "publication of information and the right to privacy",
    30050: "legislative investigations concerning national security",
    30060: "federal or state internal-security laws",
    30080: "loyalty requirements for admission to the bar",
    30090: "loyalty requirements for government employees",
    30100: "political-party loyalty requirements",
    30110: "loyalty requirements for teachers",
    30130: "conscientious objection to military service",
    30140: "campaign spending",
    30150: "First Amendment protections for demonstrations and protests",
    30160: "the constitutional protection for religious exercise",
    30170: "the constitutional limits on government establishment of religion",
    30180: "government aid to religious schools or religion in public schools",
    30190: "state regulation of material classified as obscene",
    30200: "federal regulation of material classified as obscene",
    40020: "the right to notice or a hearing",
    40030: "hearing rights of government employees",
    40040: "procedural protections for prisoners or criminal defendants",
    40050: "the right to an impartial decision maker",
    40060: "a court’s jurisdiction over a nonresident party",
    40070: "government takings of property",
    50010: "privacy rights",
    50020: "privacy rights involving abortion or contraception",
    50030: "the right to die",
    50040: "access to government records",
    60020: "lawyers’ commercial speech",
    60030: "bar admission or professional discipline for lawyers",
    60040: "membership in the U.S. Supreme Court bar",
    70010: "arbitration of workplace disputes",
    70020: "unions and antitrust law",
    70030: "union membership or fees as conditions of employment",
    70040: "the Fair Labor Standards Act",
    70050: "occupational health and safety legislation",
    70060: "disputes between unions and their members",
    70070: "collective bargaining",
    70080: "employee dismissal in a labor dispute",
    70090: "the distribution of union literature",
    70100: "elections for union representation",
    70110: "court orders restricting strikes",
    70120: "jurisdictional disputes in labor relations",
    70130: "workers’ right to organize",
    70140: "labor picketing",
    70160: "agreements restricting strikes",
    70170: "union representatives",
    70180: "union trust funds",
    70190: "working conditions in labor disputes",
    80010: "antitrust restrictions on competition",
    80020: "business mergers",
    80030: "bankruptcy proceedings",
    80040: "the sufficiency of evidence in a civil case",
    80050: "choosing among legal remedies",
    80060: "civil liability involving government officials or entities",
    80070: "civil liability for injury or loss",
    80080: "punitive damages",
    80090: "employee benefit plans under ERISA",
    80100: "state or local taxation",
    80105: "claims to state or territorial lands",
    80110: "state or local regulation, including regulation of business",
    80120: "securities regulation",
    80130: "natural resources and environmental protection",
    80140: "government corruption",
    80150: "zoning and restrictions on land use",
    80160: "arbitration outside labor relations",
    80170: "consumer protection laws",
    80180: "patent law",
    80190: "copyright law",
    80200: "trademark law",
    80210: "patent protection for computer processes",
    80220: "railroad regulation",
    80230: "regulation of water transportation",
    80240: "regulation of truck or motor carriers",
    80250: "regulation of transportation by pipeline",
    80260: "airline regulation",
    80270: "regulation of electric power",
    80280: "regulation of nuclear power",
    80290: "regulation of oil producers",
    80300: "regulation of gas producers",
    80310: "regulation of gas pipelines as utilities",
    80320: "regulation of radio or television broadcasting",
    80330: "regulation of cable television",
    80340: "regulation of telephone or telegraph companies",
    90010: "deference between courts concerning civil rights",
    90020: "deference between courts concerning criminal procedure",
    90030: "deference between courts concerning the First Amendment",
    90040: "deference between courts concerning habeas corpus",
    90050: "deference between courts concerning military matters",
    90060: "deference between courts concerning obscenity law",
    90070: "deference between courts concerning privacy",
    90100: "court-ordered costs or damages",
    90110: "rules governing civil litigation",
    90120: "court review of administrative action",
    90130: "whether a dispute remains live",
    90140: "the proper location for court proceedings",
    90150: "whether the Court should have agreed to hear the case",
    90160: "limits on deciding the merits of a case",
    90170: "jurisdictional limits on deciding the merits",
    90180: "independent nonfederal grounds for a decision",
    90190: "clarifying the basis for a lower court’s decision",
    90210: "whether the parties are legally adverse",
    90220: "the direct injury needed to bring suit",
    90230: "the legally recognized injury needed to bring suit",
    90240: "personal injury as the basis for standing",
    90250: "whether the issue can be decided by a court",
    90260: "whether the parties have a live dispute",
    90270: "a government suing to protect its residents",
    90280: "who may sue under a statute",
    90290: "whether a private party has a right to sue",
    90300: "taxpayers’ standing to sue",
    90320: "the authority of federal district or territorial courts",
    90330: "the authority of federal courts of appeals",
    90340: "the Supreme Court’s authority to review decisions from lower federal courts",
    90350: "the Supreme Court’s authority to review state court decisions",
    90360: "the authority of the Court of Claims",
    90370: "cases that can be filed directly in the Supreme Court",
    90380: "appealing a court order before a final decision",
    90390: "changes in state law affecting judicial review",
    90400: "whether a dispute raises a question of federal law",
    90410: "federal jurisdiction over related claims",
    90420: "extraordinary judicial remedies such as mandamus or injunctions",
    90430: "certifying a legal question for another court to answer",
    90440: "resolving conflicting decisions among courts",
    90450: "the reason for denying Supreme Court review",
    90460: "the effect of a prior judgment on later litigation",
    90470: "interpleader proceedings involving competing claims",
    90480: "court filing deadlines",
    90490: "the act of state doctrine",
    90510: "the Supreme Court’s authority to review cases on appeal or by writ",
    100010: "federal and state claims to ownership",
    100020: "federal law displacing state court jurisdiction",
    100030: "federal law displacing state legislation or regulation",
    100040: "ownership of submerged lands",
    100050: "federal and state authority over commodities",
    100060: "tax immunity between governments",
    100070: "federal and state authority over family or marital relations and property",
    100080: "federal and state authority over natural resources",
    100090: "federal and state authority over pollution",
    100100: "federal and state authority over public utilities",
    100110: "limits imposed by federal law on state taxation",
    110010: "boundaries between states",
    110020: "interstate disputes outside the ownership of land",
    110033: "the incorporation of territories",
    120010: "federal taxation",
    120020: "federal tax treatment of gifts or expenses",
    120030: "the priority of federal claims over other creditors",
    130010: "legislative vetoes",
    130015: "executive authority in relation to Congress or the states",
    140010: "ownership or use of land",
    140020: "rights in personal property",
    140030: "contract law",
    140040: "rules of evidence in private litigation",
    140050: "procedure in private litigation",
    140060: "civil wrongs and responsibility for harm",
    140070: "wills and trusts",
    140080: "commercial transactions",
}


def raw_rows(db):
    # Match the release as well as the case ID, as in the source import.
    columns = {row[1] for row in db.execute("PRAGMA table_info(scdb_raw)")}
    if {"source_id", "caseId", "caseIssuesId", "voteId", "issue"} <= columns:
        yield from db.execute("""
            SELECT DISTINCT r.caseId,r.voteId,r.caseIssuesId,r.issue
            FROM scdb_raw r JOIN case_sources cs
              ON r.source_id=cs.source_id AND r.caseId=cs.source_case_id
            JOIN sources s ON s.source_id=cs.source_id WHERE s.release_id LIKE 'SCDB%'
        """)
    columns = {row[1] for row in db.execute("PRAGMA table_info(scdb_case_only_raw)")}
    if {"source_id", "source_case_id", "record_json"} <= columns:
        for key, text in db.execute("""
                SELECT r.source_case_id,r.record_json FROM scdb_case_only_raw r
                JOIN case_sources cs ON r.source_id=cs.source_id AND r.source_case_id=cs.source_case_id
                JOIN sources s ON s.source_id=cs.source_id WHERE s.release_id LIKE 'SCDB%'"""):
            row = json.loads(text)
            if row.get("caseId") == key:
                yield key, row.get("voteId"), row.get("caseIssuesId"), row.get("issue")


def topic_labels(db):
    """Return {term: {case_id: {published_group_ref: subject}}} in the caller's DB snapshot."""
    codes = defaultdict(set)
    for key, vote, issue_id, raw in raw_rows(db):
        # Match export_site_cases.add_detail's group reference exactly.
        group = vote.rsplit("-", 1)[0] if vote and vote != "NULL" else issue_id
        if not isinstance(key, str) or not re.fullmatch(r"[0-9]{4}-[0-9]+", key):
            continue
        if not isinstance(group, str) or not group.startswith(key + "-"):
            continue
        value = str(raw).strip() if raw is not None else ""
        if value not in {"", "NULL", "NA", "-99"}:
            codes[key,group].add(value)
    terms = defaultdict(dict)
    for (case, group), values in sorted(codes.items()):
        if len(values) == 1:
            value = next(iter(values))
            label = TOPICS.get(int(value)) if value.isascii() and value.isdigit() else None
            if label:
                terms[case[:4]].setdefault(case, {})[group] = label
    return dict(terms)


def export(database, out):
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        terms = topic_labels(db)
    out.mkdir(parents=True, exist_ok=True)
    marker = out / ".scdb-topic-terms.json"
    managed = json.loads(marker.read_text()) if marker.exists() else []
    if not isinstance(managed,list) or any(not isinstance(t,str) or not re.fullmatch(r"[0-9]{4}",t) for t in managed):
        raise ValueError("Invalid topic export ownership record")
    for term in terms:
        if (out / (term+".json")).exists() and term not in managed:
            raise ValueError("The topic output path already contains unrelated data: "+str(out))
    with TemporaryDirectory(dir=out) as tmp:
        for term, records in terms.items():
            f = Path(tmp) / (term + ".json")
            f.write_text(json.dumps(records, ensure_ascii=False, sort_keys=True, separators=(",",":"))+"\n")
            f.replace(out/f.name)
        for retired in set(managed) - terms.keys():
            (out / (retired+".json")).unlink(missing_ok=True)
        staged = Path(tmp) / marker.name
        staged.write_text(json.dumps(sorted(terms))+"\n")
        staged.replace(marker)
    count = sum(len(groups) for cases in terms.values() for groups in cases.values())
    print(f"Matched {count:,} specific SCDB issue topics across {sum(map(len,terms.values())):,} cases.")
    return terms


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True, help="dedicated staging directory for topic JSON")
    args = p.parse_args()
    export(args.db, args.out)
