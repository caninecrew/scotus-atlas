// Case text and source links have already been matched to the decision during import.
function paragraphs(text) {
    return (text || "").split(/\n\s*\n/).map(part => part.trim()).filter(Boolean);
}

function appendParagraphs(parent, parts) {
    for (const text of parts) parent.append(Atlas.node("p", text));
}

function sourceLink(text, url) {
    const anchor = Atlas.node("a", text);
    anchor.href = url;
    return anchor;
}

function appendOyez(block, oyez, hasAtlasSummary) {
    const overview = paragraphs(oyez.summary);
    const conclusion = paragraphs(oyez.conclusion);
    // Some decisions start with a standalone "Yes." or "No." before explaining the ruling.
    const leadCount = conclusion[0]?.length < 32 && conclusion.length > 1 ? 2 : 1;
    const lead = overview.length ? overview : conclusion.slice(0, leadCount);
    if (!lead.length) return false;

    let body = block;
    if (hasAtlasSummary) {
        body = Atlas.node("details");
        body.append(Atlas.node("summary", "Read the Oyez case summary"));
        block.append(body);
    } else {
        block.append(Atlas.node("h2", "Case summary"));
    }
    const question = paragraphs(oyez.question);
    const showQuestion = !overview.length && question.length && /^(yes|no)\b/i.test(lead[0]);
    if (showQuestion) {
        body.append(Atlas.node("h3", "Question before the Court"));
        appendParagraphs(body, question);
        body.append(Atlas.node("h3", "Decision"));
    }
    appendParagraphs(body, lead);
    const credit = Atlas.node("p", "", "oyez-credit");
    credit.append("From ", sourceLink("Oyez", oyez.url), " · ",
        sourceLink("CC BY-NC 4.0", "https://creativecommons.org/licenses/by-nc/4.0/"), " · Formatting adapted.");
    body.append(credit);

    const remaining = overview.length ? conclusion : conclusion.slice(lead.length);
    const sections = [
        [overview.length ? "Decision" : "Decision, continued", remaining],
        ["Question before the Court", showQuestion ? [] : question],
        ["Facts of the case", paragraphs(oyez.facts)]
    ].filter(([, values]) => values.length > 0 && values.join("\n\n") !== lead.join("\n\n"));
    if (sections.length) {
        if (!hasAtlasSummary) {
            body = Atlas.node("details");
            body.append(Atlas.node("summary", "Read more from Oyez"));
            block.append(body);
        }
        for (const [title, values] of sections) {
            body.append(Atlas.node("h3", title));
            appendParagraphs(body, values);
        }
    }
    return true;
}

async function sourcesFor(id) {
    const term = id.slice(0, 4);
    const terms = await Atlas.json("case-summaries/terms");
    if (!terms.includes(term)) return null;
    const cases = await Atlas.json("case-summaries/" + term);
    return cases[id];
}

async function loadInto(id, block, hasAtlasSummary) {
    const data = await sourcesFor(id);
    if (!data) return false;
    const hasOyez = data.oyez && appendOyez(block, data.oyez, hasAtlasSummary);
    if (data.official) {
        const link = sourceLink("Read the official summary (PDF)", data.official.url + "#page=" + data.official.page);
        const source = Atlas.node("p", "", "official-syllabus");
        source.append(link, " · Reporter’s syllabus");
        const details = block.querySelector(":scope > details");
        block.insertBefore(source, details);
    }
    return hasOyez;
}

export async function showCatalogSources(article, id, hasAtlasSummary) {
    const block = Atlas.node("div", "", "case-summary-sources");
    const overview = article.querySelector(".decision-overview")?.parentElement;
    const hasOyez = await loadInto(id, block, Boolean(overview && hasAtlasSummary));
    if (!block.hasChildNodes()) return;
    // A reviewed Atlas summary takes precedence. Oyez replaces the SCDB placeholder.
    if (overview) {
        if (hasOyez && !hasAtlasSummary) overview.hidden = true;
        overview.after(block);
    } else {
        article.prepend(block);
    }
}

const guide = document.querySelector("[data-guide-summary]");
if (guide) {
    loadInto(guide.dataset.guideSummary, guide, true)
        .catch(error => console.warn("Could not load supplementary case sources.", error));
}
