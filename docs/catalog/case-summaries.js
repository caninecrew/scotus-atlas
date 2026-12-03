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

function sectionText(parent, title, parts) {
    if (!parts.length) return;
    parent.append(Atlas.node("h3", title));
    appendParagraphs(parent, parts);
}

function appendOyez(block, oyez, hasAtlasSummary) {
    const facts = paragraphs(oyez.facts);
    const question = paragraphs(oyez.question);
    const conclusion = paragraphs(oyez.conclusion);
    const overview = paragraphs(oyez.summary);
    if (!facts.length && !conclusion.length && !overview.length) return false;

    let body = block;
    if (hasAtlasSummary) {
        body = Atlas.node("details");
        body.append(Atlas.node("summary", "Read the Oyez case summary"));
        block.append(body);
    } else {
        body.append(Atlas.node("h2", "Case summary"));
    }

    // Keep the full factual account together, including events in later paragraphs.
    sectionText(body, "What brought the case", facts);
    const needsQuestion = /^(yes|no)\b/i.test(conclusion[0] || "");
    if (needsQuestion) sectionText(body, "Question before the Court", question);
    sectionText(body, conclusion.length ? "What the Court decided" : "Case overview",
        conclusion.length ? conclusion : overview);

    const credit = Atlas.node("p", "", "oyez-credit");
    credit.append("From ", sourceLink("Oyez", oyez.url), " · ",
        sourceLink("CC BY-NC 4.0", "https://creativecommons.org/licenses/by-nc/4.0/"), " · Formatting adapted.");
    body.append(credit);
    const extras = Atlas.node("details");
    extras.append(Atlas.node("summary", "More from Oyez"));
    if (!needsQuestion) sectionText(extras, "Question before the Court", question);
    if (conclusion.length && overview.join(" ") !== conclusion.join(" ")) {
        sectionText(extras, "Case overview", overview);
    }
    if (extras.children.length > 1) body.append(extras);
    return true;
}

function appendBrief(block, brief) {
    block.append(Atlas.node("h2", "Case summary"));
    sectionText(block, "What brought the case", [brief.background]);
    sectionText(block, "What the Court decided", [brief.result]);
    const details = Atlas.node("details");
    details.append(Atlas.node("summary", "Sources for this summary"));
    const cited = new Set();
    for (const source of brief.sources) {
        const key = JSON.stringify([source.url, source.locator]);
        if (cited.has(key)) continue;
        cited.add(key);
        const line = Atlas.node("p", "", "oyez-credit");
        line.append(sourceLink(source.locator, source.url));
        details.append(line);
    }
    block.append(details);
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
    block.append(Atlas.node("h2", "Case record"), Atlas.node("p", recordText(entry, group, topic)));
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
    let data = {}, passages = {}, brief = {};
    const draw = () => {
        const groups = entry.groups?.length ? entry.groups : [{}];
        const record = new URLSearchParams(location.search).get("record");
        const group = groups.find(g => g.ref === record) || groups[0];
        const alternate = group !== groups[0];
        const showBrief = Boolean(brief.background && brief.result) && !alternate;
        if (legacy) legacy.hidden = !hasAtlasSummary || showBrief || alternate;
        block.replaceChildren();
        if (alternate) {
            appendRecord(block, id, entry, group, scdbSource, passages.topics?.[group.ref]);
            return;
        }
        if (!showBrief && hasAtlasSummary && !legacy && entry.summary?.text) {
            appendPassage(block, {text: entry.summary.text, url: entry.summary.sourceUrl},
                "Case summary", "SCOTUS Atlas", entry.summary.locator || "Source");
        }
        let hasNarrative = hasAtlasSummary;
        if (showBrief) {
            appendBrief(block, brief);
            const related = Atlas.node("details");
            related.append(Atlas.node("summary", "Earlier Atlas notes and report excerpts"));
            if (entry.summary?.text && entry.summary.sourceUrl) {
                appendPassage(related, {text: entry.summary.text, url: entry.summary.sourceUrl},
                    "Atlas case note", "SCOTUS Atlas", entry.summary.locator || "Source");
            }
            if (passages.atlas) appendPassage(related, passages.atlas, "Atlas case note", "SCOTUS Atlas", passages.atlas.locator);
            if (passages.syllabus) appendPassage(related, passages.syllabus, "Reporter’s syllabus", "U.S. Reports", "Read the source page");
            if (passages.headnote) appendPassage(related, passages.headnote, "Reporter’s headnote", "U.S. Reports", "Read the historical report");
            if (related.children.length > 1) block.append(related);
            if (data.oyez) appendOyez(block, data.oyez, true);
            hasNarrative = true;
        } else if (data.oyez) {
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
        if (!hasNarrative) appendRecord(block, id, entry, group, scdbSource, passages.topics?.[group.ref]);
        officialLink(block, data);
    };
    draw();
    article.querySelector(".record-choice select")?.addEventListener("change", draw);
    const safeLoad = folder => sourcesFor(id, folder).catch(error => {
        console.warn("Could not load " + folder, error);
        return {};
    });
    [data, passages, brief] = await Promise.all([
        safeLoad("case-summaries"), safeLoad("case-passages"), safeLoad("case-explanations")
    ]);
    draw();
}

const guide = document.querySelector("[data-guide-summary]");
if (guide) {
    sourcesFor(guide.dataset.guideSummary, "case-summaries").then(data => {
        if (data.oyez) appendOyez(guide, data.oyez, true);
        officialLink(guide, data);
    }).catch(error => console.warn("Could not load supplementary case sources.", error));
}
