"use strict";

const find = id => document.getElementById(id);
const search = find("q");
const order = find("sort");
const party = find("party");
for (const [key, label] of presidentialParties) party.add(new Option(label, key));
const list = find("list");
const expand = find("expand");
const params = new URLSearchParams(location.search);
const max = Math.max(...presidents.map(p => p.seats.length));
const clean = text => text.toLowerCase().replace(/[^a-z0-9]/g, "");
const node = (tag, value) => {
    const el = document.createElement(tag);
    el.textContent = value;
    return el;
};

function makeRow(p) {
    const row = document.createElement("details");
    const heading = document.createElement("summary");
    const label = node("span", p.name);
    label.append(node("small", p.term));
    const bar = document.createElement("meter");
    bar.max = max;
    bar.value = p.seats.length;
    bar.setAttribute("aria-hidden", "true");
    const count = node("span", p.fullCount > p.seats.length
        ? p.seats.length + " of " + p.fullCount + " appointments"
        : p.seats.length + (p.seats.length === 1 ? " appointment" : " appointments"));
    const affiliation = node("span", p.party.label);
    affiliation.className = "affiliation";
    affiliation.dataset.party = p.party.key;
    heading.append(node("small", p.number), label, affiliation, bar, count);
    row.append(heading);
    if (p.party.note) {
        const [text, url] = p.party.note;
        const note = node("p", text + " ");
        note.className = "party-note";
        const source = node("a", "Source ↗");
        source.href = url;
        note.append(source);
        row.append(note);
    }
    const appointments = document.createElement("ul");
    for (const [name, role, start, end, , code] of p.seats) {
        const item = document.createElement("li");
        const link = node("a", name);
        link.href = "justices.html?id=" + code;
        link.title = "View the justice profile";
        link.prepend(justicePortrait(code, name));
        item.append(link, node("span", role), node("span", start + " – " + end));
        appointments.append(item);
    }
    if (p.seats.length) row.append(appointments);
    else row.append(node("p", "No Supreme Court appointee took office under this president."));
    return row;
}

function updateToggle() {
    expand.textContent = list.querySelector("details:not([open])") ? "Expand all" : "Collapse all";
}

function render() {
    const query = clean(search.value);
    const matches = [];
    for (const p of presidents) {
        if (party.value && p.party.key !== party.value) continue;
        if (clean(p.name).includes(query)) {
            matches.push(p);
            continue;
        }
        const seats = p.seats.filter(([name, , , , roster]) =>
            clean(name).includes(query) || clean(roster).includes(query));
        if (seats.length) matches.push({...p, seats, fullCount: p.seats.length});
    }
    if (order.value === "first") matches.sort((a, b) => parseInt(a.number) - parseInt(b.number));
    if (order.value === "most") matches.sort((a, b) => b.seats.length - a.seats.length);
    const seats = matches.flatMap(p => p.seats);
    const total = seats.length;
    const people = new Set(seats.map(s => s[5] === "75" ? "63" : s[5])).size;
    const chiefs = seats.filter(s => s[1] === "Chief Justice").length;
    find("total").textContent = matches.length
        ? matches.length + (matches.length === 1 ? " president" : " presidents") + " · " + total
            + (total === 1 ? " appointment" : " appointments")
            + " · " + people + (people === 1 ? " justice" : " justices")
            + " · " + chiefs + (chiefs === 1 ? " Chief Justice" : " Chief Justices")
        : "No matching presidents or justices.";
    expand.hidden = !matches.length;
    find("reset").hidden = !search.value && !party.value;
    list.replaceChildren(...matches.map((p, i) => {
        const row = makeRow(p);
        row.open = i === 0 || Boolean(query);
        return row;
    }));
    updateToggle();
    const state = new URLSearchParams();
    if (search.value) state.set("q", search.value);
    if (party.value) state.set("party", party.value);
    if (order.value !== "recent") state.set("sort", order.value);
    history.replaceState(null, "", location.pathname + (state.size ? "?" + state : ""));
}

search.value = params.get("q") || "";
if (presidentialParties.some(([key]) => key === params.get("party"))) party.value = params.get("party");
party.addEventListener("change", render);
if (["first", "most"].includes(params.get("sort"))) order.value = params.get("sort");
search.addEventListener("input", render);
order.addEventListener("change", render);
list.addEventListener("toggle", updateToggle, true);
expand.addEventListener("click", () => {
    const open = !!list.querySelector("details:not([open])");
    for (const row of list.children) row.open = open;
    updateToggle();
});
find("reset").addEventListener("click", () => {
    search.value = "";
    party.value = "";
    render();
    search.focus();
});
render();
