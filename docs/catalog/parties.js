"use strict";

// Each president is counted once, including nonconsecutive terms.
// These labels describe the president, never the justice or the justice's votes.
// The key is the first presidential number in appointments.js.
const presidentialParties = [
    ["republican", "Republican", [16, 18, 19, 20, 21, 23, 25, 26, 27, 29, 30, 31, 34, 37, 38, 40, 41, 43, 45]],
    ["democratic", "Democratic", [7, 8, 11, 14, 15, 17, 22, 28, 32, 33, 35, 36, 39, 42, 44, 46]],
    ["democratic-republican", "Democratic-Republican", [3, 4, 5]],
    ["federalist", "Federalist", [2]],
    ["national-republican", "National Republican", [6]],
    ["whig", "Whig", [9, 12, 13]],
    ["unaffiliated", "No party", [1, 10]]
];

const affiliationNotes = {
    1: ["Washington served without a formal party affiliation.",
        "https://www.mountvernon.org/george-washington/the-first-president/political-parties"],
    6: ["The Democratic-Republican coalition split during this period. Atlas follows the House historian’s National Republican label for Adams’s presidency. Other lists group him with the Democratic-Republicans.",
        "https://history.house.gov/people/other-office/member-president/"],
    10: ["Tyler became president as a Whig. The Whigs expelled him in 1841, before he appointed Samuel Nelson in 1845. Atlas counts that appointment under No party.",
        "https://trumpwhitehouse.archives.gov/about-the-white-house/presidents/john-tyler/"],
    16: ["Lincoln was a Republican. He ran for reelection on the National Union ticket in 1864 with Andrew Johnson, a War Democrat.",
        "https://millercenter.org/president/johnson/campaigns-and-elections"],
    17: ["Johnson was a War Democrat who ran for vice president on the National Union ticket in 1864. He succeeded Lincoln in 1865.",
        "https://millercenter.org/president/johnson/campaigns-and-elections"]
};
for (const p of presidents) {
    const number = parseInt(p.number, 10);
    const group = presidentialParties.find(([, , members]) => members.includes(number));
    p.party = group ? {key: group[0], label: group[1], note: affiliationNotes[number]} :
        {key: "unknown", label: "Affiliation unavailable"};
}
