// Filter the published catalogue. Cards remain readable when JavaScript is off.
const form = document.getElementById("library-form");
const query = document.getElementById("query");
const term = document.getElementById("term");
const clear = document.getElementById("clear-filters");
const results = document.getElementById("results-heading");
const empty = document.getElementById("no-results");

function normalize(text) {
    return text.toLowerCase().replaceAll(".", "").replace(/[^a-z0-9]+/g, " ").trim();
}

const cases = Array.from(document.querySelectorAll("[data-case]"), element => ({
    element,
    term: element.dataset.term,
    text: normalize(element.textContent + " " + element.dataset.keywords + " " + element.dataset.term),
}));

function updateResults() {
    const words = normalize(query.value).split(" ").filter(Boolean);
    let count = 0;
    for (const item of cases) {
        const matches = (!term.value || item.term === term.value)
            && words.every(word => item.text.includes(word));
        item.element.hidden = !matches;
        if (matches) count++;
    }
    results.textContent = count === 1 ? "1 case" : count + " cases";
    empty.hidden = count > 0;
    clear.hidden = !query.value && !term.value;
}

document.getElementById("tools").hidden = false;
form.addEventListener("submit", event => {
    event.preventDefault();
    updateResults();
});
query.addEventListener("input", updateResults);
term.addEventListener("change", updateResults);
clear.addEventListener("click", () => {
    form.reset();
    updateResults();
    query.focus();
});
window.addEventListener("pageshow", updateResults);
updateResults();
