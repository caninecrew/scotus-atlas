"use strict";

// Columns of the Federal Judicial Center succession chart, keyed by Atlas service code.
// The first occupant identifies the lineage, not an official seat number.
// https://www.fjc.gov/history/courts/supreme-court-united-states-succession-chart
const seatLines = {
    chief: [1,9,11,14,25,40,44,51,56,70,75,74,87,90,99,102,111],
    rutledge: [9,7,8,16,20,30,43,49,56,64,78,101,106,116],
    cushing: [3,19,31,33,35,48,59,77,80,96,97,100,110,118],
    wilson: [4,12,23,32,41,46,50,55,57,62,67,83,85,89,92,107,113],
    blair: [5,10,18,26,29,37,53,61,65,68,81,103,114],
    iredell: [6,13,15,24],
    todd: [17,21,22,36,47,52,63,69,71,79,93,95,109,117],
    catron: [27],
    mckinley: [28,34,38,45,66,73,76,86,94,104,112],
    field: [39,58,74,84,91,102,105,115],
    bradley: [42,54,60,72,82,88,98,108]
};
function seatKey(code, role) {
    return role === "Chief Justice" ? "chief" :
        Object.keys(seatLines).find(k => k !== "chief" && seatLines[k].includes(Number(code)));
}
const presidentNumber = p => parseInt(p.number, 10);
