"use strict";

const find = id => document.getElementById(id);
const search = find("q");
const order = find("sort");
const list = find("list");
const expand = find("expand");
const decadeOf = start => Math.floor(Number(start.match(/\d{4}/)[0]) / 10) * 10;
const decades = [...new Set(presidents.flatMap(p => p.seats.map(s => decadeOf(s[2]))))].sort((a,b) => b-a);
const sync = directoryFilters([
    ["party", "Political party", "All parties", presidentialParties],
    ["count", "Total appointments", "Any number", [["0","None"], ["1","One"], ["2-3","2–3"], ["4-5","4–5"], ["6+","6 or more"]]],
    ["role", "Appointed as", "Both roles", [["chief","Chief Justice"], ["associate","Associate Justice"]]],
    ["decade", "Oath decade", "All decades", decades.map(y => [y, y + "s"])],
    ["service", "Service in role", "All service", [["current","Still serving"], ["ended","Service ended"]]]
], render);
const max = Math.max(...presidents.map(p => p.seats.length));
const clean = text => text.toLowerCase().replace(/[^a-z0-9]/g, "");
const node = (tag, value) => {
    const el = document.createElement(tag);
    el.textContent = value;
    return el;
};

function makeRow(p, state) {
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
    const profile = node("a", "View " + p.name + "’s profile →");
    profile.className = "profile-link";
    profile.href = "history.html?president=" + parseInt(p.number, 10) + (state.size ? "&" + state : "");
    row.append(profile);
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
        link.href = "justices.html?id=" + code + "&from=presidents" + (state.size ? "&" + state : "");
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
    const state = sync();
    const {party, count, role, decade, service} = Object.fromEntries(state);
    const matches = [];
    for (const p of presidents) {
        if (party && p.party.key !== party) continue;
        const n = p.seats.length;
        const bucket = n < 2 ? String(n) : n <= 3 ? "2-3" : n <= 5 ? "4-5" : "6+";
        if (count && bucket !== count) continue;
        const presidentMatch = clean(p.name).includes(query);
        const seats = p.seats.filter(([name, office, start, end, roster]) =>
            (presidentMatch || clean(name).includes(query) || clean(roster).includes(query)) &&
            (!role || office === (role === "chief" ? "Chief Justice" : "Associate Justice")) &&
            (!decade || decadeOf(start) === +decade) &&
            (!service || (end === "present") === (service === "current")));
        if (seats.length || (!n && presidentMatch && !role && !decade && !service)) {
            matches.push({...p, seats, fullCount: n});
        }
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
    list.replaceChildren(...matches.map((p, i) => {
        const row = makeRow(p, state);
        row.open = i === 0 || Boolean(query);
        return row;
    }));
    updateToggle();
}

list.addEventListener("toggle", updateToggle, true);
expand.addEventListener("click", () => {
    const open = !!list.querySelector("details:not([open])");
    for (const row of list.children) row.open = open;
    updateToggle();
});
render();
