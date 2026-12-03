"use strict";

const byId = id => document.getElementById(id);
const params = new URLSearchParams(location.search);
const clean = text => text.toLowerCase().replace(/[^a-z0-9]/g, "");
const aliases = {
    "5": "John Blair Jr.",
    "15": "William Johnson Jr.",
    "16": "Henry Brockholst Livingston",
    "49": "Samuel M. Blatchford",
    "50": "Lucius Quintus Cincinnatus Lamar",
    "54": "George Shiras Jr.",
    "59": "Oliver Wendell Holmes Jr.",
    "87": "Frederick Moore Vinson",
    "88": "Tom C. Clark",
    "92": "William Joseph Brennan Jr.",
    "100": "Harry Andrew Blackmun",
    "101": "Lewis Franklin Powell Jr.",
    "102": "William Hubbs Rehnquist",
    "106": "Anthony McLeod Kennedy",
    "107": "David Hackett Souter",
    "110": "Stephen Gerald Breyer",
    "111": "John Glover Roberts Jr.",
    "112": "Samuel A. Alito Jr."
};
function el(tag, text, className) {
    const node = document.createElement(tag);
    node.textContent = text;
    if (className) node.className = className;
    return node;
}
function link(text, href) {
    const a = el("a", text);
    a.href = href;
    return a;
}

const people = new Map();
const personId = code => code === "75" ? "63" : code; // Hughes returned as Chief Justice.
for (const president of presidents) {
    for (const [name, role, start, end, roster, code, state] of president.seats) {
        const id = personId(code);
        if (!people.has(id)) people.set(id, {id, name, roster, seats: []});
        const from = start.replace(" †", "");
        people.get(id).seats.push({role, start, end, code, state, president: president.name, party: president.party,
            from: Date.parse(from), until: end === "present" ? Infinity : Date.parse(end)});
    }
}
const all = [...people.values()];
for (const j of all) {
    j.seats.sort((a, b) => a.from - b.from);
    j.first = j.seats[0];
    j.last = j.seats.at(-1);
    j.current = j.last.end === "present";
    j.chief = j.last.role === "Chief Justice";
    j.search = [j.name, j.roster, aliases[j.id] || ""].map(clean);
}
const groups = {
    all: ["All", () => true],
    current: ["Current", j => j.current],
    former: ["Former", j => !j.current],
    chief: ["Chief Justices", j => j.seats.some(s => s.role === "Chief Justice")],
    associate: ["Associate Justices", j => j.seats.some(s => s.role === "Associate Justice")]
};
const recent = (a, b) => b.first.from - a.first.from;
const sorts = {
    court: (a, b) => b.current - a.current || (a.current ? b.chief - a.chief || a.first.from - b.first.from : recent(a, b)),
    old: (a, b) => a.first.from - b.first.from,
    new: recent,
    name: (a, b) => a.roster.localeCompare(b.roster) || a.first.from - b.first.from
};
function save() {
    history.replaceState(null, "", location.pathname + (params.size ? "?" + params : ""));
}
function directory() {
    byId("directory").hidden = false;
    const q = byId("q"), sort = byId("sort");
    let active = Object.hasOwn(groups, params.get("group")) ? params.get("group") : "all";
    const states = [...new Set(all.flatMap(j => j.seats.map(s => s.state)))].sort();
    const years = [];
    for (let y = new Date().getFullYear(); y >= 1789; y--) years.push([y, y]);
    const sync = directoryFilters([
        ["president", "Appointing president", "All presidents", presidents.filter(p => p.seats.length).map(p => [p.name, p.name])],
        ["party", "President’s party", "All parties", presidentialParties],
        ["state", "Appointed from", "All locations", states.map(s => [s, s])],
        ["year", "Served in year", "All years", years]
    ], render, () => { active = "all"; });
    for (const [key, [label, filter]] of Object.entries(groups)) {
        const button = el("button", label + " ");
        button.append(el("span", all.filter(filter).length));
        button.dataset.group = key;
        button.onclick = () => { active = key; render(); };
        byId("groups").append(button);
    }
    function render() {
        const state = sync(active === "all" ? "" : active);
        const {president, party, state: location, year} = Object.fromEntries(state);
        const words = q.value.split(/\s+/).map(clean).filter(Boolean);
        const candidates = [];
        for (const j of all) {
            // Keep the service dates, president and role tied to the same appointment.
            const seats = j.seats.filter(s =>
                (!president || president === s.president) && (!party || party === s.party.key) &&
                (!location || location === s.state) &&
                (!year || s.from < new Date(+year + 1, 0, 1) && s.until >= new Date(+year, 0, 1)) &&
                words.every(w => j.search.some(value => value.includes(w)) || clean(s.president).includes(w)));
            if (seats.length) candidates.push({...j, seats});
        }
        for (const button of byId("groups").children) {
            const key = button.dataset.group;
            button.setAttribute("aria-pressed", key === active);
            button.lastElementChild.textContent = candidates.filter(groups[key][1]).length;
        }
        const matches = candidates.filter(groups[active][1]).sort(sorts[sort.value]);
        byId("message").textContent = matches.length ? matches.length + (matches.length === 1 ? " justice" : " justices") : "No justices match this search.";
        document.querySelector(".headings").hidden = !matches.length;
        byId("people").replaceChildren(...matches.map(j => {
            const li = el("li", "");
            const a = link("", "?id=" + j.id + (state.size ? "&" + state : ""));
            const label = el("span", j.name, "person");
            const seats = j.seats.filter(s => active === "chief" ? s.role === "Chief Justice" :
                active !== "associate" || s.role === "Associate Justice");
            label.append(el("small", seats.at(-1).role));
            label.prepend(justicePortrait(j.id, j.name));
            const dates = el("span", "");
            for (const s of seats) {
                const firstYear = s.start.match(/\d{4}/)[0];
                const lastYear = s.end === "present" ? s.end : s.end.slice(-4);
                dates.append(el("span", firstYear === lastYear ? firstYear : firstYear + "–" + lastYear));
            }
            const appointing = el("span", "");
            for (const [president, party] of new Map(seats.map(s => [s.president, s.party]))) {
                const line = el("span", president);
                line.append(el("small", party.label));
                appointing.append(line);
            }
            const arrow = el("span", "→");
            arrow.setAttribute("aria-hidden", "true");
            a.append(label, appointing, dates, arrow);
            li.append(a);
            return li;
        }));
    }
    render();
}

async function read(file) {
    const response = await fetch("catalog/data/" + file + ".json?v=3");
    if (!response.ok) throw new Error("Unavailable term data");
    return response.json();
}

const ballots = ["Vote unavailable", "Majority or plurality", "Dissent", "Concurrence",
    "Concurrence in the judgment", "Judgment of the Court", "Dissent on review or summary action",
    "Jurisdictional dissent", "Equally divided vote"];

async function profile(j) {
    byId("tools").hidden = true;
    const back = byId("back");
    const filters = new URLSearchParams(params);
    filters.delete("id");
    filters.delete("term");
    back.hidden = false;
    if (filters.get("from") === "presidents") {
        filters.delete("from");
        back.href = "presidents.html" + (filters.size ? "?" + filters : "");
        back.textContent = "← Back to presidents";
    } else if (filters.size) {
        back.href = "?" + filters;
        back.textContent = "← Back to results";
    }
    if (!j) {
        byId("title").textContent = "Justice unavailable";
        byId("intro").textContent = "Choose a justice from the directory.";
        return;
    }
    byId("profile").hidden = false;
    document.title = j.name + " · SCOTUS Atlas";
    byId("title").textContent = j.name;
    const identity = el("div", "", "justice-identity");
    const text = el("div", "");
    back.after(identity);
    text.append(byId("title"), byId("intro"));
    identity.append(justicePortrait(j.id, j.name, true), text);
    byId("intro").textContent = (j.current ? "Current" : "Former") + " " + j.last.role + " · " + j.seats.map(s => s.start + " – " + s.end).join(" / ");
    for (const s of j.seats) {
        const block = el("section", "");
        const appointment = el("p", "Appointed by ");
        const p = presidents.find(p => p.name === s.president);
        appointment.append(link(s.president, "history.html?president=" + presidentNumber(p)),
            " · ", link(s.party.label, "presidents.html?party=" + s.party.key));
        block.append(el("h3", s.role), el("p", s.start + " – " + s.end), appointment,
            el("p", "Appointed from " + s.state));
        const key = seatKey(s.code, s.role);
        block.append(link("Trace seat succession", "history.html?seat=" + key));
        if (s.role === "Chief Justice") block.append(" · ", link("Explore era", "history.html?era=" + encodeURIComponent(j.roster.split(",")[0])));
        byId("service").append(block);
    }
    const analytics = el("div","");
    byId("service").after(analytics);
    Explore.justice(Atlas.people.get(j.id),analytics);
    const select = byId("term"), status = byId("status"), cases = byId("cases");
    const related = el("div", "", "history-links");
    const termPage = link("Explore term", "history.html?term=all");
    const peer = all.find(other => other.id !== j.id && other.seats.some(s =>
        j.seats.some(t => s.from < t.until && t.from < s.until)));
    if (peer) related.append(link("Compare votes", "history.html?compare=votes&a=" + j.id + "&b=" + peer.id));
    related.append(termPage);
    status.before(related);
    try {
        const terms = new Set();
        for (const [id, , date] of await read("index")) {
            const day = Date.parse(date + "T00:00:00");
            if (j.seats.some(s => day >= s.from && day <= s.until)) terms.add(id.slice(0,4));
        }
        for (const year of [...terms].sort().reverse()) select.add(new Option(year, year));
        if (!terms.size) {
            status.textContent = "No case dates in the library overlap this justice’s service.";
            select.parentElement.hidden = true;
            return;
        }
        if (terms.has(params.get("term"))) select.value = params.get("term");
        select.disabled = false;
    } catch {
        status.textContent = "Could not load Court terms. Refresh to try again.";
        return;
    }
    let latestRequest = 0;
    async function showVotes() {
        const request = ++latestRequest;
        const term = select.value;
        termPage.href = "history.html?term=" + term;
        termPage.textContent = "Explore " + term + " term";
        params.set("term", term);
        save();
        cases.replaceChildren();
        status.textContent = "Loading votes…";
        try {
            const data = await read(term);
            if (request !== latestRequest) return;
            for (const [id, entry] of Object.entries(data.cases)) {
                const votes = new Set();
                for (const group of entry.groups || []) {
                    for (const [code, vote] of group.votes || []) {
                        if (personId(String(code)) === j.id && vote) votes.add(ballots[vote] || "Vote unavailable");
                    }
                }
                if (!votes.size) continue;
                const item = el("li", "");
                const a = link(entry.name || id, "index.html?case=" + encodeURIComponent(id));
                a.append(el("small", [entry.date, entry.citation, id].filter(Boolean).join(" · ")));
                item.append(a, el("span", [...votes].join(" · ")));
                cases.append(item);
            }
            const count = cases.childElementCount;
            status.textContent = count ? count + (count === 1 ? " case" : " cases") + " with recorded votes. Labels combine all voting records for each case."
                : "No votes recorded in Atlas for this term. Coverage varies by term.";
        } catch {
            if (request === latestRequest) status.textContent = "Could not load votes for this term. Refresh to try again.";
        }
    }
    select.onchange = showVotes;
    await showVotes();
}
if (params.has("id")) profile(people.get(personId(params.get("id"))));
else directory();
