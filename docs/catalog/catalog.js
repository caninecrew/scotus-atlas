"use strict";

const byId = id => document.getElementById(id);
const params = new URLSearchParams(location.search);
const pageSize = 30;

function element(tag, text) {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
}

function link(text, href) {
    const node = element("a", text);
    node.href = href;
    return node;
}

function caseTitle(name, id) {
    return name && name.trim() ? name : "Case " + id + " (name unavailable)";
}

async function loadJson(file) {
    const response = await fetch("catalog/data/" + file + ".json?v=3");
    if (!response.ok) throw new Error("HTTP " + response.status);
    return response.json();
}

function normalize(value) {
    return value.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase()
        .replace(/\./g, "").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
}

async function browse() {
    const cases = (await loadJson("index")).map(([id, name, date, docket, citations]) => ({
        id, name, date, docket, citations, term: id.slice(0, 4), year: date?.slice(0, 4),
        search: normalize([id, name, date, docket, ...citations].join(" "))
    }));
    const q = byId("q"), term = byId("term"), year = byId("year"), sort = byId("sort");
    const number = n => n.toLocaleString("en-US");
    const years = [...new Set(cases.map(c => c.year).filter(Boolean))].sort().reverse();
    const terms = [...new Set(cases.map(c => c.term))].sort().reverse();
    for (const [control, values] of [[term, terms], [year, years]]) {
        for (const value of values) control.add(new Option(value, value));
    }
    for (const control of [term, year, sort]) {
        control.value = params.get(control.id) || "";
        if (control.selectedIndex < 0) control.selectedIndex = 0;
    }
    q.value = params.get("q") || "";
    byId("scope").textContent = number(cases.length) + " Supreme Court cases · " + years.at(-1) + "–" + years[0];
    let page = Math.floor(Number(params.get("page"))) || 1;
    const collator = new Intl.Collator("en-US", {sensitivity: "base", numeric: true});
    const byName = [...cases].sort((a, b) => collator.compare(a.name || a.id, b.name || b.id));
    const oldest = [...cases].sort((a, b) => (a.date || "9999").localeCompare(b.date || "9999"));
    const shortDate = new Intl.DateTimeFormat("en-US", {month: "short", day: "numeric", year: "numeric", timeZone: "UTC"});
    function render() {
        const query = normalize(q.value).replace(/\bu s\b/g, "us");
        const words = query.split(" ").filter(Boolean);
        const caseId = /^(?:scdb\s+)?(\d{4}-\d+)$/i.exec(q.value.trim())?.[1];
        const reporter = /^\d+ us \d+$/.test(query);
        const ordered = sort.value === "name" ? byName : sort.value === "oldest" ? oldest : cases;
        const hits = ordered.filter(c => (!term.value || c.term === term.value)
            && (!year.value || c.year === year.value)
            && (caseId ? c.id === caseId : reporter ? c.citations.some(value => normalize(value) === query)
                : words.every(word => c.search.includes(word))));
        const pages = Math.ceil(hits.length / pageSize) || 1;
        page = Math.min(pages, Math.max(1, page));
        const start = (page - 1) * pageSize;
        const visible = hits.slice(start, start + pageSize);
        const state = new URLSearchParams();
        for (const field of [q, term, year, sort]) {
            if (field.value && !(field === sort && field.value === "newest")) state.set(field.id, field.value);
        }
        if (page > 1) state.set("page", page);
        const suffix = state.size ? "&" + state : "";
        const rows = document.createDocumentFragment();
        for (const c of visible) {
            const item = document.createElement("li");
            const anchor = link("", "?case=" + encodeURIComponent(c.id) + suffix);
            const main = element("span", caseTitle(c.name, c.id));
            main.className = "caption";
            const docket = c.docket && "No. " + c.docket;
            main.append(element("small", [c.citations.length ? docket : "", c.term + " term", "SCDB " + c.id].filter(Boolean).join("   ·   ")));
            const cite = element("span", c.citations.join(" · ") || docket || "—");
            cite.className = "cite";
            const date = new Date(c.date + "T00:00:00Z");
            const decided = element("span", isNaN(date) ? c.date || "—" : shortDate.format(date));
            const arrow = element("span", "→");
            arrow.setAttribute("aria-hidden", "true");
            anchor.append(main, cite, decided, arrow);
            item.append(anchor);
            rows.append(item);
        }
        byId("rows").replaceChildren(rows);
        byId("count").textContent = (hits.length ? number(start + 1) + "–" + number(start + visible.length) + " of " : "")
            + number(hits.length) + (hits.length === 1 ? " case" : " cases");
        byId("empty").hidden = !!hits.length;
        document.querySelector(".columns").hidden = !hits.length;
        byId("prev").disabled = page === 1;
        byId("next").disabled = page === pages;
        byId("page").value = page;
        byId("page").max = pages;
        byId("pages").textContent = "of " + number(pages);
        byId("pager").hidden = pages === 1;
        byId("clear").disabled = !state.size;
        history.replaceState(null, "", location.pathname + (state.size ? "?" + state : ""));
    }
    function resetPage() { page = 1; render(); }
    function changePage(target) {
        page = target;
        render();
        byId("count").focus({preventScroll: true});
        byId("count").scrollIntoView({block: "start"});
    }
    q.addEventListener("input", resetPage);
    for (const field of [term, year, sort]) field.addEventListener("change", resetPage);
    byId("filters").addEventListener("submit", event => { event.preventDefault(); changePage(1); });
    byId("filters").addEventListener("reset", event => {
        event.preventDefault();
        q.value = ""; term.value = ""; year.value = ""; sort.value = "newest";
        resetPage(); q.focus();
    });
    byId("prev").addEventListener("click", () => changePage(page - 1));
    byId("next").addEventListener("click", () => changePage(page + 1));
    byId("jump").addEventListener("submit", event => {
        event.preventDefault();
        changePage(byId("page").valueAsNumber);
    });
    render();
    for (const id of ["scope", "filters", "browse"]) byId(id).hidden = false;
    byId("status").hidden = true;
}

// SCDB categories, https://scdb.la.psu.edu/online-codebook/
const areas = [null, "Criminal procedure", "Civil rights", "First Amendment", "Due process",
    "Privacy", "Attorneys", "Unions", "Economic activity", "Judicial power", "Federalism",
    "Interstate relations", "Federal taxation", "Miscellaneous", "Private action"];
const outcomes = [null, "Stay, petition or motion granted", "Affirmed", "Reversed",
    "Reversed and remanded", "Vacated and remanded", "Affirmed in part and reversed or vacated in part",
    "Mixed result with remand", "Vacated", "Petition denied or appeal dismissed",
    "Certification", "No disposition"];
const lowerOutcomes = [...outcomes.slice(0, 10), "Modified", "Remanded", "Unusual disposition"];
const kinds = [null, "Court opinion after argument", "Per curiam without argument", null, "Decree",
    "Equally divided Court", "Per curiam after argument", "Judgment after argument", "Seriatim opinions"];
const ballots = ["Vote unavailable", "Majority or plurality", "Dissent", "Concurrence",
    "Concurrence in the judgment", "Judgment of the Court", "Dissent on review or summary action",
    "Jurisdictional dissent", "Equally divided vote"];
const opinionKinds = {
    "010combined": "Combined opinions", "020lead": "Lead opinion", "025plurality": "Plurality",
    "030concurrence": "Concurrence", "035concurrenceinpart": "Partial concurrence",
    "040dissent": "Dissent", "070rehearing": "Rehearing", "080onthemerits": "On the merits",
    "090onmotiontostrike": "Motion to strike"
};

function displayDate(raw) {
    if (!raw) return "";
    const iso = raw.replace(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/, (_, m, d, y) =>
        y + "-" + m.padStart(2, "0") + "-" + d.padStart(2, "0"));
    const date = new Date(iso + "T00:00:00Z");
    if (Number.isNaN(date.valueOf()) || date.toISOString().slice(0, 10) !== iso) return raw;
    return date.toLocaleDateString("en-US", {dateStyle: "long", timeZone: "UTC"});
}

function facts(parent, pairs, style = "") {
    const list = document.createElement("dl");
    list.className = style;
    for (const [label, value] of pairs) {
        if (!value) continue;
        const pair = document.createElement("div");
        const description = document.createElement("dd");
        description.append(value);
        pair.append(element("dt", label), description);
        list.append(pair);
    }
    if (list.childElementCount) parent.append(list);
}

function section(parent, heading) {
    const block = document.createElement("section");
    block.append(element("h2", heading));
    parent.append(block);
    return block;
}

// Reviewed summaries apply only to the identified decision and docket.
function ruling(id, docket) {
    if (id === "1953-069" && ["1", "2", "4", "10"].includes(docket)) {
        return {
            result: "Remedy deferred",
            text: "The Court unanimously held that racial segregation in public schools violated the Fourteenth Amendment’s Equal Protection Clause. It kept the cases on its docket for further argument about how to end segregation.",
            cite: "347 U.S. 483, 495–496", page: 13,
            related: "1954-085", label: "Brown II (1955) · The remedy"
        };
    }
    if (id === "1954-085" && ["1", "2", "3", "4", "5"].includes(docket)) {
        const delaware = docket === "5";
        return {
            result: delaware ? "Affirmed and remanded" : "Reversed and remanded",
            text: delaware
                ? "The Court upheld Delaware’s order admitting the plaintiffs immediately and sent the case back to the Delaware Supreme Court for further proceedings."
                : "The Court reversed the lower court’s judgment and sent the case back to the district court to oversee desegregation. It directed the court to require a prompt start and to assess any request for more time.",
            cite: "349 U.S. 294, 300–301", page: 7,
            related: "1953-069", label: "Brown I (1954) · The constitutional ruling"
        };
    }
    return null;
}

function resultFor(id, group, entry) {
    const summary = ruling(id, group.docket);
    if (summary) return summary.result;
    if (group.caseDispositionUnusual !== "1") return outcomes[group.caseDisposition];
    // A broad SCDB category can be misleading when the disposition falls outside it.
    const url = entry.official.find(o => o.pdf)?.pdf || entry.opinions?.[0]?.[2];
    return url ? link("Read the ruling", url) : null;
}

function renderGroup(parent, group, entry, names, id, note) {
    const summary = ruling(id, group.docket);
    note.hidden = group.caseDispositionUnusual !== "1";
    note.textContent = note.hidden ? "" : [
        "SCDB marks this result as outside its standard categories.",
        outcomes[group.caseDisposition] && "Closest category in SCDB — " + outcomes[group.caseDisposition] + "."
    ].filter(Boolean).join(" ");
    parent.replaceChildren();
    const tally = group.majVotes != null && group.minVotes != null
        ? group.majVotes + "–" + group.minVotes : "";
    facts(parent, [
        [summary || !note.hidden ? "Disposition" : "Disposition (SCDB)", resultFor(id, group, entry)], ["Vote", tally],
        ["Opinion or judgment by", group.writer], ["Issue area", areas[group.issueArea]]
    ], "verdict");
    if (group.voteUnclear === "1") parent.append(element("p", "SCDB flags uncertainty in the vote."));
    if (summary) {
        const block = section(parent, "What the Court decided");
        block.append(element("p", summary.text));
        const pdf = entry.official.find(o => o.pdf && o.cite === summary.cite.split(",")[0])?.pdf;
        block.append(pdf ? link(summary.cite, pdf + "#page=" + summary.page) : summary.cite,
            " · ", link(summary.label, "?case=" + summary.related));
    }
    const columns = document.createElement("div");
    columns.className = "case-columns";
    parent.append(columns);
    const history = section(columns, "Case history");
    facts(history, [
        ["Docket", group.docket || entry.docket], ["Originating court", group.origin],
        ["Court under review", group.reviewed], ["Lower court result (SCDB)", lowerOutcomes[group.lcDisposition]],
        ["Argued", displayDate(group.dateArgument)], ["Reargued", displayDate(group.dateRearg)],
        ["Decided", displayDate(entry.date)], ["Decision type", kinds[group.decisionType]]
    ], "history");
    if (!history.querySelector("dl")) history.remove();
    const votes = (group.votes || []).filter(([, code]) => code);
    if (votes.length) {
        const panel = section(columns, "How the justices voted");
        const list = document.createElement("ul");
        list.className = "ballots";
        const order = ["1", "3", "4", "5", "8", "2", "6", "7"];
        votes.sort((a, b) => order.indexOf(a[1]) - order.indexOf(b[1]));
        for (const [code, vote] of votes) {
            const item = document.createElement("li");
            item.dataset.vote = vote;
            const profile = "justices.html?id=" + encodeURIComponent(code) + "&term=" + id.slice(0, 4);
            item.append(names[code] ? link(names[code], profile) : element("span", "Justice " + code),
                element("small", ballots[vote] || "Vote unavailable"));
            list.append(item);
        }
        panel.append(list);
        if (votes.length < group.votes.length) {
            panel.append(element("small", "Only justices with recorded votes are shown."));
        }
    }
    const refs = [entry.citation, group.sctCite, group.ledCite, group.lexisCite].filter(Boolean);
    if (refs.length) facts(parent, [["Citations", refs.join(" · ")]], "references");
}

function renderDetails(article, id, entry, data) {
    const groups = entry.groups?.length ? entry.groups : [{}];
    const meta = element("p", [entry.citation || entry.official[0]?.cite, id.slice(0, 4) + " term",
        groups[0].chief && groups[0].chief + " Court", displayDate(entry.date)].filter(Boolean).join("  ·  "));
    meta.className = "reader-subtitle";
    byId("title").after(meta);
    byId("title").classList.add("record-title");
    const content = document.createElement("div");
    const note = document.createElement("p");
    if (groups.length > 1) {
        const label = element("label", "Docket, issue and vote record");
        label.className = "record-choice";
        const select = document.createElement("select");
        select.className = "form-select";
        groups.forEach((g, i) => select.add(new Option([g.docket && "No. " + g.docket,
            areas[g.issueArea], g.ref].filter(Boolean).join(" · "), i)));
        select.addEventListener("change", () => renderGroup(content, groups[select.value], entry, data.justices, id, note));
        label.append(select);
        article.append(label);
    }
    article.append(content);
    renderGroup(content, groups[0], entry, data.justices, id, note);
    const guides = {"2017-021": "carpenter-v-united-states", "2013-065": "riley-v-california"};
    if (entry.official.length || entry.opinions?.length || guides[id]) {
        const docs = section(article, "Opinions and documents");
        if (guides[id]) docs.append(link("Read the case overview", "cases/" + guides[id] + ".html"));
        for (const o of entry.official) {
            const line = document.createElement("p");
            const label = "U.S. Reports · " + (o.cite || o.id || "GovInfo record");
            line.append(o.record ? link(label, o.record) : document.createTextNode(label));
            if (o.pdf) line.append(" · ", link("Read official PDF", o.pdf));
            docs.append(line);
        }
        const records = new Map();
        for (const [kind, author, url, date, caption] of entry.opinions || []) {
            if (!records.has(url)) records.set(url, new Set());
            const description = [opinionKinds[kind] || "Opinion", author,
                date && date !== entry.date && displayDate(date),
                caption && normalize(caption) !== normalize(entry.name || "") && caption];
            records.get(url).add(description.filter(Boolean).join(" · "));
        }
        for (const [url, descriptions] of records) {
            const line = document.createElement("p");
            const number = url.match(/\/opinion\/(\d+)/)?.[1];
            line.append(link("CourtListener" + (number ? " #" + number : ""), url),
                " · " + [...descriptions].join(" / "));
            docs.append(line);
        }
    }
    if (entry.sessions?.length) {
        const sessions = section(article, "Oral argument sessions");
        for (const [date, label, url] of entry.sessions) {
            const line = element("p", label || displayDate(date) || "Argument session");
            if (url) line.append(" · ", link("Open on Oyez", url));
            sessions.append(line);
        }
    }
    if (entry.briefCount) {
        const briefs = section(article, "Amicus briefs");
        briefs.append(element("p", entry.briefCount + " matched " +
            (entry.briefCount === 1 ? "record" : "records") + " in the UC Merced Amici Space dataset."));
    }
    const source = data.sources[entry.release];
    const info = document.createElement("details");
    info.append(element("summary", "Sources and identifiers · SCDB " + id), element("p", source.credit));
    if (source.url) info.append(link("Supreme Court Database release", source.url), " · ");
    info.append(link("SCDB codebook", "https://scdb.la.psu.edu/online-codebook/"));
    info.append(element("p", "Justice names from the Federal Judicial Center. Vote categories follow SCDB and may simplify split opinions."));
    if (entry.sessions?.length) info.append(link("Argument records via ConvoKit", "https://convokit.cornell.edu/documentation/supreme.html"));
    if (entry.briefCount) info.append(" ", link("Amici Space", "https://amicispace.ucmerced.edu/data"));
    info.append(note);
    article.append(info);
}

async function readCase(id) {
    const results = new URLSearchParams(params);
    results.delete("case");
    if (results.size) {
        byId("back").href = "?" + results;
        byId("back").textContent = "← Back to results";
    }
    byId("back").hidden = false;
    byId("title").textContent = "Case record";
    let entry;
    let data;
    if (/^\d{4}-\d+$/.test(id)) {
        const response = await fetch("catalog/data/" + id.slice(0, 4) + ".json?v=3");
        if (response.ok) {
            data = await response.json();
            entry = data.cases[id];
        } else if (response.status !== 404) {
            throw new Error("HTTP " + response.status);
        }
    }
    if (!entry) {
        byId("status").textContent = "This SCDB case ID is absent from the published catalog.";
        return;
    }
    const title = caseTitle(entry.name, id);
    byId("title").textContent = title;
    document.title = title + " · SCOTUS Atlas";
    const article = byId("detail");
    renderDetails(article, id, entry, data);
    article.hidden = false;
    byId("status").hidden = true;
}

const view = params.has("case") ? readCase(params.get("case")) : browse();
view.catch(() => {
    byId("status").textContent = "The case data could not be loaded. Refresh the page to try again.";
});
