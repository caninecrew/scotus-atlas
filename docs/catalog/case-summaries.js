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

const areaTopics = {
    1: "criminal procedure", 2: "civil rights", 3: "the First Amendment", 4: "due process",
    5: "privacy", 6: "the legal profession", 7: "labor unions", 8: "economic activity",
    9: "the powers of the courts", 10: "federal and state authority", 11: "relations between states",
    12: "federal taxation", 14: "private law"
};
const judgments = {
    2: "affirmed the judgment under review, leaving it in place",
    3: "reversed the judgment under review",
    4: "reversed the judgment and sent the case back for further proceedings",
    5: "set aside the judgment and sent the case back for further proceedings",
    6: "upheld part of the judgment and reversed or set aside another part",
    7: "upheld part of the judgment, reversed or set aside another part, and sent the case back",
    8: "set aside the judgment under review"
};

function readableDate(raw) {
    if (!raw) return "";
    const value = raw.replace(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/, (_, m, d, y) =>
        y + "-" + m.padStart(2, "0") + "-" + d.padStart(2, "0"));
    const parsed = new Date(value + "T00:00:00Z");
    if (!Number.isFinite(parsed.valueOf()) || parsed.toISOString().slice(0, 10) !== value) return "";
    return parsed.toLocaleDateString("en-US", {dateStyle: "long", timeZone: "UTC"});
}

function reviewedCourt(label) {
    if (!label) return "";
    const general = {
        "State supreme court": "a state supreme court",
        "Circuit Court of the District of Columbia": "the Circuit Court of the District of Columbia",
        "Federal Circuit": "the U.S. Court of Appeals for the Federal Circuit",
        "State appellate court": "a state appellate court",
        "State trial court": "a state trial court",
        "Territorial supreme court": "a territorial supreme court",
        "U.S. Court of Claims / Federal Claims": "the federal claims court"
    };
    if (general[label]) return general[label];
    const [name, place] = label.split(" · ");
    if (place && name === "U.S. Court of Appeals") return "the U.S. Court of Appeals for the " + place;
    if (place && ["U.S. Circuit Court", "U.S. District Court"].includes(name)) return "the " + name + " (" + place + ")";
    if (/^(U\.S\. |Court of |Supreme Court of |District of Columbia)/.test(label)) return "the " + label;
    return "";
}

function recordText(entry, group, detailedTopic) {
    const date = readableDate(entry.date);
    const topic = detailedTopic || areaTopics[group.issueArea];
    const text = [];
    if (topic) text.push("The Supreme Court Database classifies the issue in this record as " + topic + ".");
    const court = reviewedCourt(group.reviewed);
    if (court) text.push("The case came to the Supreme Court from " + court + ".");
    const argument = readableDate(group.dateArgument);
    const oralConflict = group.decisionType === "2" && (argument || group.dateRearg);
    if (!court && argument && !oralConflict) text.push("The Court heard argument on " + argument + ".");
    const reargument = readableDate(group.dateRearg);
    if (reargument && !oralConflict && reargument !== argument) text.push("The Court heard reargument on " + reargument + ".");
    const when = date ? "On " + date + ", the Court " : "The Court ";
    const outcome = group.caseDispositionUnusual === "1" ? null : group.caseDisposition;
    if (group.decisionType === "5") {
        text.push(when + "was equally divided.");
    } else if (judgments[outcome]) {
        text.push(when + judgments[outcome] + ".");
    } else {
        const event = {1: "issued an opinion after oral argument", 2: "issued a per curiam decision without oral argument",
            4: "entered a decree", 6: "issued a per curiam decision after oral argument",
            7: "entered judgment after oral argument", 8: "issued separate opinions from the justices"};
        text.push(when + (oralConflict ? "issued a per curiam decision" : event[group.decisionType] || "recorded its decision") + ".");
        if (outcome === "9") text.push("SCDB groups this outcome with denied petitions and dismissed appeals.");
        if (outcome === "1") text.push("SCDB records that a stay, petition, or motion was granted.");
        if (outcome === "10") text.push("The record concerns a question of law certified between courts.");
    }
    if (text.length === 1 && entry.citation) text.push("The decision is reported at " + entry.citation + ".");
    return text.join(" ");
}

function appendRecord(block, id, entry, group, source, topic) {
    block.append(Atlas.node("h2", "Case at a glance"), Atlas.node("p", recordText(entry, group, topic)));
    const credit = Atlas.node("p", "", "oyez-credit");
    credit.append("Atlas case record · ", sourceLink("Supreme Court Database", source.url),
        " · " + (group.ref || id));
    block.append(credit);
}

function appendPassage(block, source, label, credit, linkText) {
    block.append(Atlas.node("h2", label), Atlas.node("p", source.text));
    const line = Atlas.node("p", "", "oyez-credit");
    line.append(credit + " · ", sourceLink(linkText, source.url));
    if (source.pdf) line.append(" · ", sourceLink("U.S. Reports (PDF)", source.pdf));
    block.append(line);
}

async function sourcesFor(id, folder) {
    const term = id.slice(0, 4);
    const terms = await Atlas.json(folder + "/terms");
    if (!terms.includes(term)) return {};
    return (await Atlas.json(folder + "/" + term))[id] || {};
}

function officialLink(block, data) {
    if (!data.official) return;
    const link = sourceLink("Read the official summary (PDF)", data.official.url + "#page=" + data.official.page);
    const source = Atlas.node("p", "", "official-syllabus");
    source.append(link, " · Reporter’s syllabus");
    block.insertBefore(source, block.querySelector(":scope > details"));
}

export async function showCatalogSources(article, id, hasAtlasSummary, entry, scdbSource) {
    // Older cached case pages call this module without the already-loaded term.
    if (!entry) {
        const term = await Atlas.json(id.slice(0, 4));
        entry = term.cases[id];
        scdbSource = term.sources[entry.release];
    }
    scdbSource ||= {url: "https://scdb.la.psu.edu/data/"};
    const block = Atlas.node("div", "", "case-summary-sources");
    const legacy = article.querySelector(".decision-overview")?.parentElement;
    if (legacy) legacy.after(block);
    else article.prepend(block);
    let data = {}, passages = {};
    const draw = () => {
        const groups = entry.groups?.length ? entry.groups : [{}];
        const record = new URLSearchParams(location.search).get("record");
        const group = groups.find(g => g.ref === record) || groups[0];
        const alternate = group !== groups[0];
        if (legacy) legacy.hidden = !hasAtlasSummary;
        block.replaceChildren();
        if (hasAtlasSummary && !legacy && entry.summary?.text) {
            appendPassage(block, {text: entry.summary.text, url: entry.summary.sourceUrl},
                "Case summary", "SCOTUS Atlas", entry.summary.locator || "Source");
        }
        let hasNarrative = hasAtlasSummary;
        if (data.oyez) {
            appendOyez(block, data.oyez, hasAtlasSummary);
            hasNarrative = true;
        } else if (!hasAtlasSummary && passages.atlas) {
            appendPassage(block, passages.atlas, "Case summary", "SCOTUS Atlas", passages.atlas.locator);
            hasNarrative = true;
        } else if (!hasAtlasSummary && passages.syllabus?.kind === "holding") {
            appendPassage(block, passages.syllabus, "From the Reporter’s syllabus", "U.S. Reports · excerpt", "Read the source page");
            hasNarrative = true;
        } else if (!hasAtlasSummary && passages.headnote) {
            const heading = passages.headnote.kind === "syllabus" ? "From the Reporter’s syllabus" : "From the U.S. Reports headnote";
            appendPassage(block, passages.headnote, heading, "U.S. Reports · historical excerpt", "Harvard Caselaw Access Project");
            hasNarrative = true;
        } else if (!hasAtlasSummary && passages.syllabus) {
            appendPassage(block, passages.syllabus, "From the Reporter’s syllabus", "U.S. Reports · opening excerpt", "Read the source page");
        }
        if (!hasNarrative || alternate) appendRecord(block, id, entry, group, scdbSource, passages.topics?.[group.ref]);
        officialLink(block, data);
    };
    draw();
    article.querySelector(".record-choice select")?.addEventListener("change", draw);
    const safeLoad = folder => sourcesFor(id, folder).catch(error => {
        console.warn("Could not load " + folder, error);
        return {};
    });
    [data, passages] = await Promise.all([safeLoad("case-summaries"), safeLoad("case-passages")]);
    draw();
}

const guide = document.querySelector("[data-guide-summary]");
if (guide) {
    sourcesFor(guide.dataset.guideSummary, "case-summaries").then(data => {
        if (data.oyez) appendOyez(guide, data.oyez, true);
        officialLink(guide, data);
    }).catch(error => console.warn("Could not load supplementary case sources.", error));
}
