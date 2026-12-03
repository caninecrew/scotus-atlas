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

## Learn with the collection

Start at [Learn](https://scotus.samuelrumbley.com/learn.html) for daily selections and two “You be the justice” exercises using the published Riley and Carpenter guides. A personal choice in these exercises is ungraded. The decision and a link to the full record appear after choosing.

- [Practice](https://scotus.samuelrumbley.com/learn.html?view=practice) offers quizzes and flashcards. Filter by term or issue, select **Study results** in Cases, or study saved case collections from My research. A session may be shorter than requested when the selection has few unambiguous answers. Changes to practice settings start a fresh session.
- [My progress](https://scotus.samuelrumbley.com/learn.html?view=progress) keeps up to 2,000 answers and card reviews in this browser. Choices in the case guides are stored separately. Quiz accuracy excludes self-rated flashcards. The latest study results set is replaced each time you select **Study results**.
- [Court in motion](https://scotus.samuelrumbley.com/learn.html?view=bench) uses year-end snapshots and recorded service dates. [Justice careers](https://scotus.samuelrumbley.com/learn.html?view=career) breaks down votes by term and subject. [Voting connections](https://scotus.samuelrumbley.com/learn.html?view=votes) links pair statistics to the underlying votes. A coalition requires a divided case, complete majority and dissent codes matching each tally and a consistent majority across records.
- [Case trends](https://scotus.samuelrumbley.com/learn.html?view=trends) and [Records](https://scotus.samuelrumbley.com/learn.html?view=records) use represented terms and published voting records. [Geography](https://scotus.samuelrumbley.com/learn.html?view=places) uses a schematic tile map. It assigns cases only when the recorded court explicitly identifies the jurisdiction. Appointed-from locations do not identify birthplaces.
- [Opinions and citations](https://scotus.samuelrumbley.com/learn.html?view=opinions) searches the published documents identified as sources in the references index. A search checks the case ID and official PDF URL before using a document. Select a match to open the page in the reader. Check the original PDF for OCR and layout errors. Reviewed descriptions and automatically detected references are listed separately.

The learning pages use the existing version 2 catalog and published opinion files. No migration, new dataset or PDF processing is needed. Search fetches published texts on demand. Revisit indexing and pagination before expanding to a large opinion corpus.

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

## Oyez case summaries and official syllabuses

Case pages can display a decision summary from Oyez, credit the original case page and link to the CC BY-NC 4.0 license. An independent link opens the Reporter’s syllabus at its verified page in the GovInfo PDF. A page can have either source or both. Use Oyez text only for noncommercial purposes under [the Oyez license](https://www.oyez.org/license).

On the VM, run these commands from the repository root to refresh the source inputs and rebuild the reader pages. Keep the inputs and review reports outside the checkout.

```sh
stage="$HOME/atlas-reader-sources"
mkdir -p "$stage"
python3 -B scripts/stage_oyez_summaries.py --cache "$stage/oyez-cache" --out "$stage/oyez.jsonl" --review "$stage/oyez-review.jsonl"
python3 -B scripts/verify_official_syllabuses.py --output "$stage/official.jsonl" --review "$stage/official-review.csv"
python3 -B scripts/import_reader_sources.py --oyez "$stage/oyez.jsonl" --official "$stage/official.jsonl" --official-review "$stage/official-review.csv" --check --review "$stage/import-review.csv"
python3 -B scripts/import_reader_sources.py --oyez "$stage/oyez.jsonl" --official "$stage/official.jsonl" --official-review "$stage/official-review.csv" --review "$stage/import-review.csv"
```

The Oyez staging command resumes with previously downloaded records. Use `--refresh` to check for editorial revisions. The official-link scanner checks published and privately staged extracts against case identity, page headings and available PDF-worker evidence. Review reports identify omitted records. The importer rechecks the evidence against the authoritative SQLite database, stores matched source records in `case_reader_sources`, and exports only display text and links into `docs/catalog/data/case-summaries/`. Rebuild these files from SQLite at any time with `python3 -B scripts/import_reader_sources.py`. Publishing still requires a separate deployment from the VM.
