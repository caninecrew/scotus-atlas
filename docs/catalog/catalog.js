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
    const [index, facets] = await Promise.all([Atlas.json("index"), Atlas.json("filters").catch(() => null)]);
    const ready = !!facets && index.every(([id]) => facets.cases?.[id]);
    const cases = index.map(([id, name, date, docket, citations]) => {
        const [materials, groups] = ready ? facets.cases[id] : [0, []];
        return {id, name, date, docket, citations, materials, groups,
            term: id.slice(0, 4), year: date?.slice(0, 4),
            search: normalize([id, name, date, docket, ...citations].join(" "))};
    });
    const q = byId("q"), sort = byId("sort"), more = byId("more");
    const filters = [...byId("case-filters").querySelectorAll("select,input")];
    const fields = [q, ...filters, sort];
    const number = n => n.toLocaleString("en-US");
    const add = (id, key, label) => byId(id).add(new Option(label, key));
    const years = [...new Set(cases.map(c => c.year).filter(Boolean))].sort().reverse();
    const terms = [...new Set(cases.map(c => c.term))].sort().reverse();
    for (const year of years) add("year", year, year);
    for (const term of terms) add("term", term, term);
    const groups = cases.flatMap(c => c.groups);
    for (const court of new Set(groups.map(g => g[0]).filter(Boolean))) add("court", court, court + " Court");
    for (const [id, labels] of [["issue", areas], ["result", outcomes], ["type", kinds], ["position", ballots]]) {
        labels.forEach((label, i) => { if (i && label) add(id, i, label); });
    }
    add("result", "unusual", "Unusual disposition (SCDB)");
    add("result", "deferred", "Remedy deferred");
    add("result", "affirmed-remand", "Affirmed and remanded");
    add("split", "zero", "No minority votes");
    add("split", "divided", "With minority votes");
    add("split", "one", "One-vote margin");
    const splits = [...new Set(groups.map(g => g[4]).filter(Boolean))];
    for (const tally of splits.sort((a,b) => b.localeCompare(a, "en", {numeric:true}))) {
        add("split", tally, tally.replace("-", "–"));
    }
    for (const [bit, label] of [[1, "Official PDF"], [2, "CourtListener record"], [4, "Oral argument link"], [8, "Amicus brief records"]]) {
        add("material", bit, label);
    }
    const justiceLookup = new Map();
    for (const [id, name] of Object.entries(facets?.justices || {})) {
        if (id === "75" || !name) continue;
        const suffix = id === "45" ? " (1877)" : id === "91" ? " (1955)" : "";
        justiceLookup.set(id, name + suffix);
    }
    const surname = name => name.replace(/ \(.*\)$|,? (Jr\.?|II)$/i, "").split(" ").at(-1);
    for (const [id, name] of [...justiceLookup].sort((a,b) => surname(a[1]).localeCompare(surname(b[1])) || a[1].localeCompare(b[1]))) {
        add("justice", id, name);
    }
    for (const id of ["writer","second","also"]) {
        const source = byId(id === "also" ? "issue" : "justice");
        for (const o of [...source.options].slice(1)) add(id,o.value,o.text);
    }
    for (const label of [...(facets?.courts || [])].sort()) {
        for (const id of ["origin","reviewed"]) add(id,label,label);
    }
    if (ready && facets.version !== 2) {
        for (const id of ["origin","reviewed","writer","argued"]) byId(id).disabled = true;
        byId("advanced").append(element("p","Rebuild the filter index for author, court and argument filters."));
    }
    function showMore(open) {
        byId("advanced").hidden = !open;
        more.setAttribute("aria-expanded", String(open));
        more.querySelector("span").textContent = open ? "Fewer filters" : "More filters";
    }
    more.onclick = () => showMore(byId("advanced").hidden);
    if (!ready) {
        for (const field of filters.slice(2)) field.parentElement.hidden = true;
        more.hidden = true;
        byId("case-filters").append(element("p", "Additional filters are unavailable. Only search, term and year are applied."));
    }
    for (const field of fields) {
        field.value = params.get(field.id) || "";
        if (field.tagName === "SELECT" && field.selectedIndex < 0) field.selectedIndex = 0;
    }
    showMore(ready && (params.has("advanced") || filters.slice(4).some(field => field.value)));
    byId("scope").textContent = number(cases.length) + " Supreme Court cases · " + years.at(-1) + "–" + years[0];
    let page = Math.floor(Number(params.get("page"))) || 1;
    const collator = new Intl.Collator("en-US", {sensitivity: "base", numeric: true});
    let byName, oldest;
    const shortDate = new Intl.DateTimeFormat("en-US", {month: "short", day: "numeric", year: "numeric", timeZone: "UTC"});
    function render() {
        byId("position").disabled = !byId("justice").value;
        if (byId("position").disabled) byId("position").value = "";
        byId("alignment").disabled = !byId("justice").value || !byId("second").value;
        if (byId("alignment").disabled) byId("alignment").value = "";
        const state = new URLSearchParams();
        const chips = byId("chips");
        chips.replaceChildren();
        for (const field of fields) {
            if (!field.value || (field === sort && field.value === "newest")) continue;
            state.set(field.id, field.value);
            if (field === sort) continue;
            const text = field.tagName !== "SELECT" ? field.value : field.selectedOptions[0].text;
            const label = field === q ? "Search" : field.parentElement.firstChild.textContent.trim();
            const chip = element("button", label + " · " + text + " ×");
            chip.type = "button";
            chip.setAttribute("aria-label", "Remove " + label + " filter " + text);
            chip.onclick = () => {
                field.value = "";
                resetPage();
                (field.closest("#advanced") && byId("advanced").hidden ? more : field).focus();
            };
            chips.append(chip);
        }
        byId("applied").hidden = !chips.childElementCount;
        const {term, year, court, issue, result, type, split, justice, position, material} = Object.fromEntries(state);
        const {writer,origin,reviewed,second,alignment,also,from,to,argued,min,max,exclude} = Object.fromEntries(state);
        const excluded = normalize(exclude||"").split(" ").filter(Boolean);
        const exact = [...q.value.matchAll(/"([^"]+)"/g)].map(m=>normalize(m[1]));
        const query = normalize(q.value).replace(/\bu s\b/g, "us");
        const words = query.split(" ").filter(Boolean);
        const caseId = /^(?:scdb\s+)?(\d{4}-\d+)$/i.exec(q.value.trim())?.[1];
        const reporter = /^\d+ us \d+$/.test(query);
        const docketQuery = ready && (/^no\.?\s+\d/i.test(q.value.trim()) || /^\d{1,3}[-–]\d+$/.test(q.value.trim()))
            ? query.replace(/^no /, "") : "";
        const groupFilter = court || issue || result || type || split || justice || docketQuery || writer || second || also || origin || reviewed || argued || min || max;
        const outcomeLabel = byId("result").selectedOptions[0].text;
        function matches(c, g) {
            // Same order as compact() in scripts/build_case_filters.py.
            const [chief, area, disposition, kind, tally, votes, , docket] = g;
            if (docketQuery && normalize(docket || c.docket || "") !== docketQuery) return false;
            if (court && chief !== court || (issue || also) && area !== issue && area !== also || type && kind !== type) return false;
            if (writer && Atlas.canonical(g[8]) !== writer || origin && facets.courts[g[9]] !== origin ||
                reviewed && facets.courts[g[10]] !== reviewed || argued && g[11] !== argued) return false;
            if (min || max) {
                if (!tally) return false;
                const [yes,no] = tally.split("-").map(Number);
                if (min && yes-no < +min || max && yes-no > +max) return false;
            }
            if (second) {
                const vote = id => votes.find(v=>Atlas.canonical(Math.floor(v/10))===id)%10;
                const a=vote(justice), b=vote(second);
                if (!b || justice===second || alignment && (![1,2].includes(a) || ![1,2].includes(b) ||
                    (a===b)!==(alignment==="same"))) return false;
            }
            if (result) {
                const summary = ruling(c.id, docket || c.docket);
                if (summary ? summary.result !== outcomeLabel
                    : disposition !== result) return false;
            }
            if (split) {
                if (!tally) return false;
                const [a,b] = tally.split("-").map(Number);
                if (!(split === "zero" ? b === 0 : split === "divided" ? b > 0 :
                    split === "one" ? a - b === 1 : split === tally)) return false;
            }
            if (justice && !votes.some(v => {
                const code = Math.floor(v / 10);
                return (code === +justice || code === 75 && justice === "63") && (!position || v % 10 === +position);
            })) return false;
            return true;
        }
        if (sort.value === "name" && !byName) byName = [...cases].sort((a,b) => collator.compare(a.name || a.id, b.name || b.id));
        if (sort.value === "oldest" && !oldest) oldest = [...cases].sort((a,b) => (a.date || "9999").localeCompare(b.date || "9999"));
        const ordered = sort.value === "name" ? byName : sort.value === "oldest" ? oldest : cases;
        const hits = [];
        for (const c of ordered) {
            if (state.has("consistent") && (!c.groups[0]?.[4] || c.groups.some(g=>g[4]!==c.groups[0][4]))) continue;
            if (from && c.date<from || to && c.date>to || excluded.some(w=>c.search.includes(w)) ||
                exact.some(w=>!c.search.includes(w))) continue;
            if (term && c.term !== term || year && c.year !== year || material && !(c.materials & +material)) continue;
            if (caseId && c.id !== caseId || reporter && !c.citations.some(value => normalize(value) === query)) continue;
            const unmatched = caseId || reporter || docketQuery ? [] : words.filter(word => !c.search.includes(word));
            const match = groupFilter || unmatched.length ? c.groups.find(g =>
                (!unmatched.length || g[7] && unmatched.every(w => normalize(g[7]).includes(w))) && matches(c,g)) : c.groups[0];
            if ((groupFilter || unmatched.length) && !match) continue;
            hits.push([c, match]);
        }
        const actions = byId("case-tools");
        const exportRows = () => hits.map(([c,g])=>[c.id,c.name,c.date,c.term,g?.[7]||c.docket,c.citations.join(" / "),
            g?.[0],areas[g?.[1]],g?.[4],g?.[6],Atlas.people.get(Atlas.canonical(g?.[8]))?.label]);
        actions.replaceChildren(Atlas.button("Save search",()=>Atlas.save("Cases · "+(q.value||byId("count").textContent))),
            Atlas.button("Export CSV",()=>Atlas.csv("atlas-cases",[["Case ID","Name","Date","Term","Docket","Citations","Court","Issue","Vote","Record ID","Writer"],...exportRows()])),
            Atlas.link("Compare cases","explore.html?view=compare&kind=case"),
            Atlas.button("Study results",()=>{
                if(!hits.length)return;
                if(Atlas.write("study-results",hits.map(([c])=>c.id)))location.href="learn.html?view=practice&results=1&mode=cards";
            }));
        const pages = Math.ceil(hits.length / pageSize) || 1;
        page = Math.min(pages, Math.max(1, page));
        const start = (page - 1) * pageSize;
        const visible = hits.slice(start, start + pageSize);
        if (page > 1) state.set("page", page);
        const suffix = state.size ? "&" + state : "";
        const rows = document.createDocumentFragment();
        for (const [c, group] of visible) {
            const [chief, area, , , tally, , ref, otherDocket] = group || [];
            const item = document.createElement("li");
            const record = ref && group !== c.groups[0] ? "&record=" + encodeURIComponent(ref) : "";
            const anchor = link("", "?case=" + encodeURIComponent(c.id) + record + suffix);
            const main = element("span", caseTitle(c.name, c.id));
            main.className = "caption";
            const docket = (otherDocket || c.docket) && "No. " + (otherDocket || c.docket);
            const details = [areas[area], chief && chief + " Court", c.term + " term", "SCDB " + c.id];
            if (c.groups.length > 1) details.push(c.groups.length + " records");
            main.append(element("small", details.filter(Boolean).join("  ·  ")));
            const cite = element("span", c.citations.join(" · ") || docket || "—");
            if (c.citations.length && docket) cite.append(element("small", docket));
            cite.className = "cite";
            const date = new Date(c.date + "T00:00:00Z");
            const decided = element("span", isNaN(date) ? c.date || "—" : shortDate.format(date));
            const vote = element("span", tally ? tally.replace("-", "–") : "—");
            vote.className = "tally";
            vote.setAttribute("aria-label", tally ? "Vote " + tally : "Vote unavailable or unclear");
            if (c.groups.length > 1) vote.title = "Vote for the record opened by this link";
            const arrow = element("span", "→");
            arrow.setAttribute("aria-hidden", "true");
            anchor.append(main, cite, decided, vote, arrow);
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
        history.replaceState(null, "", location.pathname + (state.size ? "?" + state : "?browse=1"));
    }
    function resetPage() { page = 1; render(); }
    function changePage(target) {
        page = target;
        render();
        byId("count").focus({preventScroll:true});
        byId("count").scrollIntoView({block:"start"});
    }
    q.addEventListener("input", resetPage);
    for (const field of [...filters, sort]) field.addEventListener("change", resetPage);
    byId("filters").addEventListener("submit", event => { event.preventDefault(); changePage(1); });
    byId("filters").addEventListener("reset", event => {
        event.preventDefault();
        for (const field of fields) field.value = field === sort ? "newest" : "";
        resetPage();
        q.focus();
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

function copyButton(label, value) {
    const button = element("button", label);
    button.type = "button";
    button.setAttribute("aria-live", "polite");
    let reset;
    button.addEventListener("click", async () => {
        const text = value();
        try {
            await navigator.clipboard.writeText(text);
            button.textContent = "Copied";
            clearTimeout(reset);
            reset = setTimeout(() => { button.textContent = label; }, 1800);
        } catch {
            window.prompt(label, text);
        }
    });
    return button;
}

// Only use a same-day combined opinion's short caption when both parties
// can be located on their respective sides of the full SCDB caption.
function shortCaption(entry) {
    const captions = new Set((entry.opinions || [])
        .filter(([kind, , , date, name]) => kind === "010combined" && date && date === entry.date && name)
        .map(row => row[4]));
    if (captions.size !== 1 || !entry.name) return;
    const [caption] = captions;
    const sides = text => normalize(text).split(/ (?:v|versus) /);
    const full = sides(entry.name), short = sides(caption);
    if (short.length === 2 && full.length === 2 && caption.length < entry.name.length &&
        short.every((part, i) => part && (" " + full[i] + " ").includes(" " + part + " "))) return caption;
}

function caseHeader(id, entry, group) {
    const title = byId("title");
    const short = shortCaption(entry);
    const cite = entry.citation;
    const pdf = entry.official.find(o => o.pdf && o.cite && o.cite === cite);
    title.classList.add("record-title");
    if (short) title.textContent = short;
    const meta = element("div", "");
    meta.className = "case-meta";
    for (const part of [cite, id.slice(0, 4) + " term", group.chief && group.chief + " Court",
        entry.date && "Decided " + displayDate(entry.date)].filter(Boolean)) meta.append(element("span", part));
    title.before(meta);
    const actions = element("div", "");
    actions.className = "case-actions";
    if (readerDocument(entry)) actions.append(link("Opinion reader", "reader.html?" + params));
    if (pdf) actions.append(link("Read official PDF ↗", pdf.pdf));
    if (cite && entry.name?.trim()) actions.append(copyButton("Copy citation", () => {
        const year = entry.date?.match(/^\d{4}/)?.[0];
        return title.textContent + ", " + cite + (year ? " (" + year + ")" : "");
    }));
    actions.append(copyButton("Copy link", () => {
        const url = new URL(location.href);
        url.search = new URLSearchParams({case: id});
        url.hash = "";
        if (params.has("record")) url.searchParams.set("record", params.get("record"));
        return url.href;
    }));
    title.after(actions);
    const trail = element("div", "");
    trail.className = "history-links";
    trail.append(link(id.slice(0,4) + " term", "history.html?term=" + id.slice(0,4)));
    if (group.chief) trail.append(link(group.chief + " Court", "history.html?era=" + encodeURIComponent(group.chief)));
    if (entry.date) trail.append(link("Court on decision day", "history.html?date=" + entry.date));
    trail.append(link("Citation history", "#citations"));
    actions.after(trail);
    if (short) {
        const caption = element("p", entry.name);
        caption.className = "case-caption";
        title.after(caption);
    }
}

function renderGroup(parent, group, entry, names, id) {
    const summary = ruling(id, group.docket);
    const unusual = group.caseDispositionUnusual === "1";
    parent.replaceChildren();
    const tally = group.majVotes != null && group.minVotes != null
        ? group.majVotes + "–" + group.minVotes : "";
    facts(parent, [
        [summary || unusual ? "Disposition" : "Disposition (SCDB)", resultFor(id, group, entry)],
        ["Opinion or judgment by", group.writer], ["Issue area", areas[group.issueArea]], ["Vote", tally]
    ], "verdict");
    if (tally && group.voteUnclear !== "1" && +group.majVotes + +group.minVotes <= 12) {
        const dots = element("span", "");
        dots.className = "vote-dots";
        dots.setAttribute("aria-hidden", "true");
        for (let i = 0; i < +group.majVotes + +group.minVotes; i++) {
            const dot = document.createElement("i");
            if (i >= +group.majVotes) dot.className = "minority";
            dots.append(dot);
        }
        parent.querySelector(".verdict div:last-child dd").append(dots);
    }
    if (unusual) parent.append(element("p", "SCDB flags an unusual disposition." +
        (outcomes[group.caseDisposition] ? " The closest SCDB category is “" + outcomes[group.caseDisposition] + ".”" : "")));
    if (group.voteUnclear === "1") parent.append(element("p", "SCDB flags uncertainty in the vote."));
    if (summary) {
        const block = section(parent, "What the Court decided");
        block.append(element("p", summary.text));
        const pdf = entry.official.find(o => o.pdf && o.cite === summary.cite.split(",")[0])?.pdf;
        block.append(pdf ? link(summary.cite, pdf + "#page=" + summary.page) : summary.cite,
            " · ", link(summary.label, "?case=" + summary.related));
    }
    const study=element("div","");
    study.className="v-tools";
    const toggle=Atlas.button("",()=>{
        if(params.has("quick"))params.delete("quick");else params.set("quick","1");
        window.history.replaceState(null,"","?"+params);update();
    });
    const update=()=>{
        const quick=params.get("quick")==="1";
        toggle.textContent=quick?"Full research":"Quick read";
        for(const el of parent.querySelectorAll(".case-columns,.references,.v-related"))el.hidden=quick;
        parent.closest("article").classList.toggle("quick-read",quick);
    };
    study.append(toggle,link("Test yourself","learn.html?view=practice&case="+id),
        link("Trace citations","learn.html?view=opinions&case="+id));
    parent.append(study);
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
    const panel = section(columns, "How the justices voted");
    if (!votes.length) panel.append(element("p", "Individual votes are unavailable for this record."));
    const order = ["1", "3", "4", "5", "8", "2", "6", "7"];
    for (const vote of new Set([...order, ...votes.map(row => row[1])])) {
        const members = votes.filter(row => row[1] === vote);
        if (!members.length) continue;
        const heading = element("h3", ballots[vote] || "Vote unavailable");
        heading.dataset.vote = vote;
        heading.append(element("span", members.length));
        const list = document.createElement("ul");
        list.className = "ballots";
        for (const [code] of members) {
            const item = document.createElement("li");
            const profile = "justices.html?id=" + encodeURIComponent(code) + "&term=" + id.slice(0, 4);
            if (names[code]) {
                const justice = link(names[code], profile);
                justice.prepend(justicePortrait(code, names[code]));
                item.append(justice);
            } else {
                item.append(element("span", "Justice " + code));
            }
            list.append(item);
        }
        panel.append(heading, list);
    }
    if (votes.length && votes.length < group.votes.length) {
        panel.append(element("small", "Only justices with recorded votes are shown."));
    }
    const refs = [entry.citation, group.sctCite, group.ledCite, group.lexisCite].filter(Boolean);
    if (refs.length) facts(parent, [["Citations", refs.join(" · ")]], "references");
    Explore.related(parent,id,entry,group);
    update();
}

function renderDetails(article, id, entry, data) {
    const groups = entry.groups?.length ? entry.groups : [{}];
    const content = document.createElement("div");
    const selected = groups.find(g => g.ref && g.ref === params.get("record"));
    const current = selected || groups[0];
    caseHeader(id, entry, current);
    const warning = element("p", "The requested record is unavailable. Showing the first record for this case.");
    if (params.has("record") && !selected) {
        article.append(warning);
        params.delete("record");
    }
    if (groups.length > 1) {
        const label = element("label", "Docket, issue and vote record");
        label.className = "record-choice";
        const select = document.createElement("select");
        select.className = "form-select";
        groups.forEach((g, i) => select.add(new Option([g.docket && "No. " + g.docket,
            areas[g.issueArea], g.ref].filter(Boolean).join(" · "), i)));
        select.value = groups.indexOf(current);
        select.addEventListener("change", () => {
            warning.remove();
            const group = groups[select.value];
            if (group.ref) params.set("record", group.ref);
            else params.delete("record");
            history.replaceState(null, "", "?" + params);
            renderGroup(content, group, entry, data.justices, id);
        });
        label.append(select);
        article.append(label);
    }
    const tools = Atlas.actions(entry.name || id,"case",id);
    tools.append(Atlas.button("Export case",()=>Atlas.csv(id,[["Case","Name","Citation","Decision","Record","Docket","Writer","Majority","Minority"],...groups.map(g=>[id,entry.name,entry.citation,entry.date,g.ref,g.docket,g.writer,g.majVotes,g.minVotes])])));
    article.append(tools,content);
    renderGroup(content, current, entry, data.justices, id);
    const resources = element("div", "");
    resources.className = "case-resources";
    article.append(resources);
    const guides = {"2017-021": "carpenter-v-united-states", "2013-065": "riley-v-california"};
    if (entry.official.length || entry.opinions?.length || guides[id]) {
        const docs = section(resources, "Opinions and documents");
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
    if (!resources.children.length) {
        section(resources, "Opinions and documents").append(element("p", "No opinion or document is linked to this case yet."));
    }
    if (entry.sessions?.length) {
        const sessions = section(resources, "Oral argument sessions");
        for (const [date, label, url] of entry.sessions) {
            const line = element("p", label || displayDate(date) || "Argument session");
            if (url) line.append(" · ", link("Open on Oyez", url));
            sessions.append(line);
        }
    }
    if (entry.briefCount) {
        const briefs = section(resources, "Amicus briefs");
        briefs.append(element("p", entry.briefCount + " matched " +
            (entry.briefCount === 1 ? "record" : "records") + " in the UC Merced Amici Space dataset."));
    }
    const network = element("div", "");
    network.id = "citations";
    article.append(network);
    citationNetwork(network, id);
    const source = data.sources[entry.release];
    const info = document.createElement("details");
    info.append(element("summary", "Sources and identifiers · SCDB " + id), element("p", source.credit));
    if (source.url) info.append(link("Supreme Court Database release", source.url), " · ");
    info.append(link("SCDB codebook", "https://scdb.la.psu.edu/online-codebook/"));
    info.append(element("p", "Justice names from the Federal Judicial Center. Vote categories follow SCDB and may simplify split opinions."));
    if (entry.sessions?.length) info.append(link("Argument records via ConvoKit", "https://convokit.cornell.edu/documentation/supreme.html"));
    if (entry.briefCount) info.append(" ", link("Amici Space", "https://amicispace.ucmerced.edu/data"));

    article.append(info);
}

async function readCase(id) {
    const results = new URLSearchParams(params);
    results.delete("case");
    results.delete("record");
    results.delete("quick");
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
    import("./case-summaries.js?v=2").then(module => module.showCatalogSources(article, id, Boolean(entry.summary?.text), entry, data.sources[entry.release]))
        .catch(error => console.warn("Could not load supplementary case sources.", error));
}

const view = params.has("case") ? readCase(params.get("case")) : params.size ? browse() : Explore.home();
view.catch(error => {
    console.error(error);
    const warning = byId("status") || byId("content").appendChild(element("p", ""));
    warning.textContent = "The case data could not be loaded. Refresh the page to try again.";
});
