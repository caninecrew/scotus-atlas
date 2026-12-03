# SCOTUS Atlas

[SCOTUS Atlas](https://scotus.samuelrumbley.com/) connects U.S. Supreme Court decisions with the justices who voted on them and the presidents who appointed them. The catalog covers 29,295 cases across 233 Court terms. The directories include 116 justices, 121 appointments and 45 presidents.

## Explore the collection

- **[Home](https://scotus.samuelrumbley.com/)** - Browse recent decisions, the current Court and events on this date. Press `/` anywhere outside a form field to search for a case, justice, president, era or term.
- **[Cases](https://scotus.samuelrumbley.com/?browse=1)** - Search by case name, citation, docket or Supreme Court Database (SCDB) ID. Try [5-4 civil rights decisions under Chief Justice Warren](https://scotus.samuelrumbley.com/?court=Warren&issue=2&split=5-4). [Advanced search](https://scotus.samuelrumbley.com/?browse=1&advanced=1) adds dates, lower courts, recorded writers, vote margins, two-justice filters and CSV downloads. Case pages connect related decisions by date, issue and writer. These similarities alone do not establish precedent.
- **[Justices](https://scotus.samuelrumbley.com/justices.html)** — Find justices by role, service status, appointing president, presidential party, location or year of service. Open a profile to see each appointment and browse recorded votes by Court term. Try [justices who served during 1954](https://scotus.samuelrumbley.com/justices.html?year=1954).
- **[Presidents](https://scotus.samuelrumbley.com/presidents.html)** — Compare appointments by party, count, judicial role, oath decade and service status. Expand a president to follow an appointee to their profile. Try [appointments to the office of Chief Justice](https://scotus.samuelrumbley.com/presidents.html?role=chief).

- **[Court History](https://scotus.samuelrumbley.com/history.html)** — Check the [Court on the day of Brown](https://scotus.samuelrumbley.com/history.html?date=1954-05-17), trace a seat through successive appointments, browse terms and Chief Justice eras, or compare two justices. Open a president’s profile from an expanded appointment row.
- **[Opinion reader](https://scotus.samuelrumbley.com/reader.html?case=1953-069)** — Open the linked U.S. Reports PDF or search available page text. Case pages show incoming and outgoing references. A source link identifies the citing document.
- **[Statistics](https://scotus.samuelrumbley.com/explore.html?view=stats)** - Explore vote splits, issues, outcomes and justice rankings by term or era. Follow the [service timeline](https://scotus.samuelrumbley.com/explore.html?view=timeline) or select a cell in the [voting matrix](https://scotus.samuelrumbley.com/explore.html?view=matrix&term=2012) to inspect paired votes.
- **[Compare](https://scotus.samuelrumbley.com/explore.html?view=compare)** - Place two cases, justices, presidents or terms side by side and export the comparison.
- **[My research](https://scotus.samuelrumbley.com/explore.html?view=saved)** - Save searches, comparisons and annotated records in collections. Saved items, highlights, recent pages and display preferences stay in this browser on this site. Preview and production have separate storage. Export notes to CSV before clearing site data. The export includes saved notes, not standalone highlights or reading history.
- **[Coverage and methods](https://scotus.samuelrumbley.com/explore.html?view=sources)** - Check source availability, definitions and limitations. The Research menu also offers dark mode and text sizing.

Copy the address bar to share a filtered view. The official [U.S. Reports](https://www.supremecourt.gov/opinions/USReports.aspx) are linked in the site footer.

## Reading the data

A case can have several dockets or voting records. Issue, disposition and vote filters must match a single record. Materials are linked to the case as a whole. Coverage varies by source and term. For example, a missing oral argument link does not establish that a case was decided without argument.

An appointment counts when the justice took office. A later appointment as Chief Justice counts separately, while the justice is counted once. Nonconsecutive presidencies are grouped together. The presidential appointment count filter uses the full total. Other appointment filters narrow the records shown. Party describes the president who made the appointment. It does not describe a justice’s views.

Seat lines follow the [Federal Judicial Center succession chart](https://www.fjc.gov/history/courts/supreme-court-united-states-succession-chart). Roster snapshots include the last day of service unless a successor or a new role takes precedence that day. Term pages use the span of indexed decisions. Their service changes do not cover recesses outside that span.

Vote comparisons use only paired SCDB codes 1 and 2 in the same voting record, deduplicated by case. Cases with conflicting comparisons are set aside. A shared dissent classification need not mean the justices joined the same opinion.

## Preview locally

Run this from the repository root with Python 3 installed.

```sh
python3 -m http.server 8765 --directory docs
```

Open [localhost:8765](http://127.0.0.1:8765/). The browser loads the checked-in JSON over HTTP. Previewing the site requires no database or build step.

## Maintain the catalog

GitHub Pages serves `docs/` from `main`. Keep `docs/CNAME` and `docs/.nojekyll` in place. The HTML entry points use the JavaScript and CSS in [docs/catalog](docs/catalog/). [appointments.js](docs/catalog/appointments.js) and [parties.js](docs/catalog/parties.js) supply the two directories. Portrait credits and source links are in [portraits.json](docs/catalog/portraits.json).

Rebuild the version 2 filter index after installing this update and whenever the term exports change. This reads the existing term files, verifies case membership and replaces only `docs/catalog/data/filters.json`. Include that generated file with the website when publishing. Run

```sh
python3 -B scripts/build_case_filters.py
```

For a full refresh on the development VM, run the following from the repository root with the authoritative SQLite database available.

```sh
python3 -B scripts/export_site_cases.py --db data/atlas.sqlite3
```

The exporter opens SQLite read-only and regenerates `index.json`, the term files and `filters.json` under `docs/catalog/data/`. Review the diff and test representative historical and modern records before publishing from the VM. Keep databases, backups and raw research files out of the public site.

## Reader and portrait assets

Run `python3 -B scripts/build_history_assets.py` on the VM with Poppler’s `pdftotext` installed. The default batch downloads one [Library of Congress portrait](https://www.loc.gov/free-to-use/presidential-portraits/) per president and extracts 12 starter documents from GovInfo. The portrait manifest uses the first presidential number for each person. The script skips existing files and retains successful work on retry.

- Use `--skip-portraits --case 1953-069` for a single document or `--skip-portraits --all --limit 25` to process the next 25 eligible files. Review storage growth and extracted text before publishing larger batches.
- Use `--index-only` after changes to the case export. Check the generated `docs/catalog/data/references.json`, individual files in `docs/catalog/data/opinions/` and images in `docs/catalog/presidents/`. Source PDFs are processed in memory. Each text file records the source URL, case ID, date, citation, PDF hash and page boundaries.
- The script uses an exact official citation and GovInfo URL, permitting a sole linked official document when SCDB lacks a citation. A detected U.S. Reports citation needs a unique, earlier target. Automatic results include the PDF page and remain candidates for review. They can come from a syllabus or dissent. Curated descriptions and locators live separately in [citations.js](docs/catalog/citations.js).

## Sources and attribution

Case and vote classifications follow the [Supreme Court Database](https://scdb.la.psu.edu/). Compare service dates and appointing presidents with the [Court’s historical roster](https://www.supremecourt.gov/about/members_text.aspx). Case pages link to available documents and records from sources including GovInfo, CourtListener and Oyez. The Presidents page explains historical party labels and links to its sources.

The layout adapts Tabler’s [Search Results](https://preview.tabler.io/search-results.html) and [Prose](https://preview.tabler.io/prose.html) examples. The compiled stylesheet is from [Tabler 1.8.0](https://www.npmjs.com/package/@tabler/core/v/1.8.0) ([MIT license](docs/assets/tabler/LICENSE)). The Spectral typeface is distributed under the [SIL Open Font License](docs/assets/spectral/LICENSE).

Document previews are derived from the first pages of the official U.S. Reports editions of [Carpenter v. United States](https://www.govinfo.gov/app/details/USREPORTS-585/USREPORTS-585-296) and [Riley v. California](https://www.govinfo.gov/app/details/USREPORTS-573/USREPORTS-573-373).
