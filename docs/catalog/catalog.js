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
    const response = await fetch("catalog/data/" + file + ".json");
    if (!response.ok) throw new Error("HTTP " + response.status);
    return response.json();
}

function normalize(value) {
    return value.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase()
        .replace(/\./g, "").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
}

async function browse() {
    const cases = (await loadJson("index")).map(([id, name, date, docket, citations]) => ({
        id, name, date, docket, citations, term: id.slice(0, 4),
        search: normalize([id, name, date, docket, ...citations].join(" "))
    }));
    const q = byId("q");
    const term = byId("term");
    for (const year of [...new Set(cases.map(c => c.term))].sort().reverse()) {
        term.add(new Option(year, year));
    }
    q.value = params.get("q") || "";
    term.value = params.get("term") || "";
    let page = Math.floor(Number(params.get("page"))) || 1;
    function render() {
        const words = normalize(q.value).split(" ").filter(Boolean);
        const hits = cases.filter(c => (!term.value || c.term === term.value)
            && words.every(word => c.search.includes(word)));
        const pages = Math.ceil(hits.length / pageSize) || 1;
        page = Math.min(pages, Math.max(1, page));
        const start = (page - 1) * pageSize;
        const visible = hits.slice(start, start + pageSize);
        const rows = document.createDocumentFragment();
        for (const c of visible) {
            const item = document.createElement("li");
            item.append(link(caseTitle(c.name, c.id), "?case=" + encodeURIComponent(c.id)));
            item.append(element("small", [c.date, ...c.citations, "SCDB " + c.id].filter(Boolean).join(" · ")));
            rows.append(item);
        }
        byId("rows").replaceChildren(rows);
        byId("count").textContent = hits.length
            ? (start + 1).toLocaleString() + "–" + (start + visible.length).toLocaleString()
                + " of " + hits.length.toLocaleString() + " cases"
            : "No cases match. Try another name, citation, or term.";
        byId("prev").disabled = page === 1;
        byId("next").disabled = page === pages;
        const state = new URLSearchParams();
        if (q.value) state.set("q", q.value);
        if (term.value) state.set("term", term.value);
        if (page > 1) state.set("page", page);
        history.replaceState(null, "", location.pathname + (state.size ? "?" + state : ""));
    }
    function resetPage() { page = 1; render(); }
    function changePage(amount) {
        page += amount;
        render();
        byId("rows").querySelector("a")?.focus();
    }
    q.addEventListener("input", resetPage);
    term.addEventListener("change", resetPage);
    byId("filters").addEventListener("submit", event => { event.preventDefault(); resetPage(); });
    byId("filters").addEventListener("reset", event => {
        event.preventDefault();
        q.value = ""; term.value = ""; resetPage(); q.focus();
    });
    byId("prev").addEventListener("click", () => changePage(-1));
    byId("next").addEventListener("click", () => changePage(1));
    render();
    byId("browse").hidden = false;
    byId("status").hidden = true;
}

async function readCase(id) {
    byId("back").hidden = false;
    byId("title").textContent = "Case record";
    let entry;
    let data;
    if (/^\d{4}-\d+$/.test(id)) {
        const response = await fetch("catalog/data/" + id.slice(0, 4) + ".json");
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
    const facts = document.createElement("dl");
    for (const [label, value] of [
        ["SCDB case ID", id], ["Court term", id.slice(0, 4)], ["Decision date", entry.date],
        ["Docket", entry.docket], ["Reporter citation (SCDB)", entry.citation]
    ]) {
        if (value) facts.append(element("dt", label), element("dd", value));
    }
    article.append(facts);
    const guides = {"2017-021": "carpenter-v-united-states", "2013-065": "riley-v-california"};
    if (guides[id]) article.append(link("Read the case overview", "cases/" + guides[id] + ".html"));
    if (entry.official.length) {
        article.append(element("h2", "Official U.S. Reports"));
        for (const o of entry.official) {
            const line = document.createElement("p");
            const label = o.cite || o.id || "GovInfo record";
            line.append(o.record ? link(label, o.record) : document.createTextNode(label));
            if (o.pdf) line.append(" · ", link("Read official PDF", o.pdf));
            article.append(line);
        }
    }
    const source = data.sources[entry.release];
    article.append(element("h2", "Source for this case record"), element("p", source.credit));
    if (source.url) article.append(link("Supreme Court Database release", source.url));
    article.hidden = false;
    byId("status").hidden = true;
}

const view = params.has("case") ? readCase(params.get("case")) : browse();
view.catch(() => {
    byId("status").textContent = "The case data could not be loaded. Refresh the page to try again.";
});
