"use strict";

const find = id => document.getElementById(id);
const search = find("q");
const order = find("sort");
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
    const count = node("span", p.seats.length + (p.seats.length === 1 ? " appointment" : " appointments"));
    heading.append(node("small", p.number), label, bar, count);
    row.append(heading);
    const appointments = document.createElement("ul");
    for (const [name, role, start, end, , code] of p.seats) {
        const item = document.createElement("li");
        const link = node("a", name);
        link.href = "justices.html?id=" + code;
        link.title = "View the justice profile";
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
    const matches = presidents.filter(p => clean(p.name).includes(query)
        || p.seats.some(([name, , , , roster]) => clean(name).includes(query) || clean(roster).includes(query)));
    if (order.value === "first") matches.sort((a, b) => parseInt(a.number) - parseInt(b.number));
    if (order.value === "most") matches.sort((a, b) => b.seats.length - a.seats.length);
    const total = matches.reduce((n, p) => n + p.seats.length, 0);
    find("total").textContent = matches.length
        ? matches.length + (matches.length === 1 ? " president" : " presidents") + " · " + total
            + (total === 1 ? " appointment" : " appointments") + (query ? " across matching presidencies" : "")
        : "No matching presidents or justices.";
    expand.hidden = !matches.length;
    find("reset").hidden = !!matches.length;
    list.replaceChildren(...matches.map((p, i) => {
        const row = makeRow(p);
        row.open = i === 0 || Boolean(query);
        return row;
    }));
    updateToggle();
    const state = new URLSearchParams();
    if (search.value) state.set("q", search.value);
    if (order.value !== "recent") state.set("sort", order.value);
    history.replaceState(null, "", location.pathname + (state.size ? "?" + state : ""));
}

search.value = params.get("q") || "";
if (["first", "most"].includes(params.get("sort"))) order.value = params.get("sort");
search.addEventListener("input", render);
order.addEventListener("change", render);
list.addEventListener("toggle", updateToggle, true);
expand.addEventListener("click", () => {
    const open = !!list.querySelector("details:not([open])");
    for (const row of list.children) row.open = open;
    updateToggle();
});
find("reset").addEventListener("click", () => { search.value = ""; render(); search.focus(); });
render();
