"""Build the static Cases filters from the existing, SQLite-derived term exports."""

from collections import defaultdict
from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory

DATA = Path(__file__).resolve().parents[1] / "docs/catalog/data"


def argument_date(value):
    if not value:
        return None
    for fmt in ("%m/%d/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def compact(entry, courts, writers):
    # Bit flags for linked official PDFs, CourtListener, Oyez and amicus records.
    materials = (int(any(x.get("pdf") for x in entry.get("official", [])))
                 + 2 * bool(entry.get("opinions"))
                 + 4 * any(s[2] for s in entry.get("sessions", []))
                 + 8 * bool(entry.get("briefCount")))
    records = []
    groups = entry.get("groups", [])
    for g in groups:
        # Keep issue, disposition and justice votes together for consolidated cases.
        # Decimal encoding packs each justice code and single-digit vote in one number.
        votes = []
        for code, vote in g.get("votes", []):
            if not vote or vote == "0":
                continue
            if not str(vote).isdigit() or int(vote) not in range(1, 10):
                raise ValueError(f"Unexpected vote {vote} for {g.get('ref')}")
            votes.append(10 * int(code) + int(vote))
        disposition = "unusual" if g.get("caseDispositionUnusual") == "1" else g.get("caseDisposition")
        tally = None
        if g.get("voteUnclear") != "1" and g.get("majVotes") and g.get("minVotes"):
            a, b = int(g["majVotes"]), int(g["minVotes"])
            if a + b > 0:
                tally = f"{a}-{b}"
        authors = writers.get(g.get("writer"), [])
        if len(authors) > 1:
            authors = [key for key in authors if any(code == key for code, _ in g.get("votes", []))]
        author = authors[0] if len(authors) == 1 else None
        origin, reviewed = [courts.setdefault(g[k], len(courts)) if g.get(k) else None
                            for k in ("origin", "reviewed")]
        records.append([g.get("chief"), g.get("issueArea"), disposition, g.get("decisionType"),
                        tally, votes, g.get("ref") if len(groups) > 1 else None,
                        g.get("docket") if g.get("docket") != entry.get("docket") else None,
                        author, origin, reviewed, argument_date(g.get("dateArgument"))])
    return [materials, records]


def build(directory):
    def read(name):
        return json.loads((directory / (name + ".json")).read_text(encoding="utf-8"))

    expected = defaultdict(set)
    for case_id, *_ in read("index"):
        term = case_id[:4]
        if not term.isdigit() or case_id in expected[term]:
            raise ValueError(f"Invalid or duplicate case {case_id}")
        expected[term].add(case_id)
    cases = {}
    names = {}
    courts = {}
    for term, ids in sorted(expected.items()):
        data = read(term)
        if ids != set(data["cases"]):
            raise ValueError(f"Case index mismatch for {term}")
        writers = defaultdict(list)
        for key, name in data["justices"].items():
            if name:
                writers[name].append(key)
            if names.setdefault(key, name) != name:
                raise ValueError(f"Conflicting name for justice {key}")
        for case_id, entry in data["cases"].items():
            cases[case_id] = compact(entry, courts, writers)
    if not cases:
        raise ValueError("Empty case index")
    payload = {"justices": names, "cases": cases, "courts": list(courts), "version": 2}
    with TemporaryDirectory(dir=directory) as work:
        path = Path(work) / "filters.json"
        path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        if json.loads(path.read_text(encoding="utf-8")) != payload:
            raise ValueError("Filter index failed read-back")
        path.replace(directory / "filters.json")
    print(f"Indexed {len(cases):,} cases across {len(expected)} terms.")


if __name__ == "__main__":
    build(DATA)
