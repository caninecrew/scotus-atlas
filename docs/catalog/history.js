"use strict";

const $ = id => document.getElementById(id);
const out = $("output"), control = $("control"), params = new URLSearchParams(location.search);
const node = (tag, text = "", cls = "") => {
    const n = document.createElement(tag);
    n.textContent = text;
    if (cls) n.className = cls;
    return n;
};
function anchor(text, href) {
    const a = node("a", text);
    a.href = href;
    return a;
}
const fmt = n => n.toLocaleString("en-US");
const canonical = code => String(code) === "75" ? "63" : String(code);
const iso = date => {
    if (date === "present") return "9999-12-31";
    const [month, day, year] = date.replace(/,| \+/g, "").split(" ");
    return [year, String("January February March April May June July August September October November December".split(" ").indexOf(month)+1).padStart(2,"0"), day.padStart(2,"0")].join("-");
};
const pretty = date => new Date(date+"T12:00Z").toLocaleDateString("en-US",{month:"long",day:"numeric",year:"numeric",timeZone:"UTC"});
const today = new Intl.DateTimeFormat("sv-SE", {timeZone:"America/New_York"}).format(new Date());
const services = presidents.flatMap(p => p.seats.map(([name,role,start,end,roster,code,state]) =>
    ({name,role,start,end,roster,code,state,p,id:canonical(code),key:seatKey(code,role),
      from:iso(start),to:iso(end),chief:role==="Chief Justice",era:roster.split(",")[0]})))
    .sort((a,b)=>a.from.localeCompare(b.from));
const chiefs = services.filter(s=>s.chief);
const lines = Object.entries(seatLines).map(([key,codes]) => {
    const seats = codes.map(code=>services.find(s=>s.key===key && +s.code===code));
    return {key,seats,name:key==="chief"?"Chief Justice":seats[0].name+" seat"};
});
const lineFor = s => lines.find(l=>l.key===s.key);
const person = s => anchor(s.name,"justices.html?id="+s.id);
const president = p => anchor(p.name,"?president="+presidentNumber(p));
const period = s => s.start+" – "+s.end;
function title(name,description) {
    $("heading").textContent=name;
    document.title=name+" · SCOTUS Atlas";
    $("subtitle").textContent=description;
}
function sub(text, parent=out) {
    const h=node("h2",text);
    parent.append(h);
    return h;
}
function source(text,url) {
    $("notes").append(anchor(text,url));
}
function controls(name,label,options,value) {
    const wrap=node("label",label), select=node("select","","form-select");
    select.id=name;
    for (const [key,text] of options) select.add(new Option(text,key));
    select.value=value;
    wrap.append(select);
    control.append(wrap);
    return select;
}
function choose(key,label,options,value) {
    const select=controls(key,label,options,value);
    select.onchange=()=>location.search=new URLSearchParams({[key]:select.value});
}
function row(s, parent, note="") {
    const item=node("div","","member");
    const main=node("div"), a=person(s);
    main.append(a,node("small",note||s.role));
    const info=node("div");
    info.append(node("small",period(s)),president(s.p));
    item.append(justicePortrait(s.id,s.name),main,info);
    if (params.get("seat")===s.key) item.append(anchor("Court at oath →","?date="+s.from));
    else item.append(anchor(s.chief?"Chief Justice line":lineFor(s).name,"?seat="+s.key));
    parent.append(item);
}
function explain(text) { $("notes").append(node("p",text)); }
function snapshot() {
    const requested=params.get("date") ?? today;
    const valid=/^\d{4}-\d{2}-\d{2}$/.test(requested) && requested>="1789-09-24" && requested<=today &&
        !isNaN(Date.parse(requested)) && new Date(requested).toISOString().slice(0,10)===requested;
    const day=valid?requested:today;
    title("Court History","Choose a date to see who served, who appointed them and how each seat changed hands.");
    const label=node("label","Court on"),input=node("input","","form-control");
    input.type="date"; input.min="1789-09-24";input.max=today;input.value=day;
    label.append(input);
    const form=node("form"), submit=node("button","View Court");
    input.name="date";input.required=true;
    form.append(label,submit);
    control.append(form,anchor("Today","?date="+today),anchor("Brown v. Board · 1954","?date=1954-05-17"));
    if(!valid) out.append(node("p","That date is outside the available range. Showing today."));
    const members=services.filter(s=>s.from<=day && s.to>=day)
        .filter((s,_,all)=>!all.some(t=>t.from>s.from && (t.id===s.id || t.key===s.key)))
        .sort((a,b)=>b.chief-a.chief || a.from.localeCompare(b.from));
    const chief=members.find(s=>s.chief);
    sub(pretty(day));
    out.append(Atlas.actions("Court on "+pretty(day)));
    const info=node("p","","study-meta");
    info.append(fmt(members.length)+(members.length===1?" justice":" justices")," · ",
        chief?anchor(chief.era+" Court","?era="+chief.era):"No sitting Chief Justice recorded");
    out.append(info);
    const grid=node("div","","bench");
    for(const s of members) {
        const card=node("section"), text=node("div");
        const pic=justicePortrait(s.id,s.name);
        text.append(node("small",s.role),person(s),node("small","In this role since "+s.start),
            node("small","Appointed by "),president(s.p),anchor("Trace seat →","?seat="+s.key));
        card.append(pic,text);
        grid.append(card);
    }
    out.append(grid);
    if(!members.length) out.append(node("p","No judicial oaths are recorded for this date or earlier."));
    const changes=[...new Set(services.flatMap(s=>[s.from,s.to]).filter(d=>d<=today))].sort();
    const previous=changes.filter(d=>d<day).at(-1), next=changes.find(d=>d>day);
    const nav=node("div","","adjacent");
    if(previous) nav.append(anchor("← "+pretty(previous),"?date="+previous));
    if(next) nav.append(anchor(pretty(next)+" →","?date="+next));
    sub("Nearby service dates");out.append(nav);
    explain("The roster shows service, not case participation. The Chief Justice appears first, then associates by oath date in their role. End dates are included. On a shared transition date the incoming appointment takes priority. Dates marked + are uncertain. The recorded roster may lag recent changes.");
}
function succession() {
    const line=lines.find(l=>l.key===params.get("seat"));
    title(line?line.name:"Seat succession","Follow the Chief Justices and ten associate seat lines, including the two that ended in the 1860s.");
    choose("seat","Seat", [["","All seat lines"],...lines.map(l=>[l.key,l.name])],line?.key||"");
    if(line) {
        sub(line.seats.length+(line.seats.length===1?" appointment":" appointments"));
        line.seats.forEach((s,i)=>row(s,out,i?"Succeeded "+line.seats[i-1].name:"First occupant"));
        if(line.seats.at(-1).end!=="present") out.append(node("p","This line ended without a successor under the 1866 reduction."));
    } else {
        for(const l of lines) {
            const last=l.seats.at(-1);
            const a=anchor(l.name,"?seat="+l.key);
            a.append(node("span",last.end==="present"?last.name:"Ended · "+last.end.slice(-4)),node("span","→"));
            a.className="study-line"; out.append(a);
        }
    }
    explain("Associate seat labels use the first occupant for navigation. They follow the Federal Judicial Center chart. A promotion to Chief Justice starts a different line of service.");
}
async function presidentPage() {
    const p=presidents.find(p=>String(presidentNumber(p))===params.get("president"));
    if(!p) {title("President unavailable","Select a president to continue.");out.append(anchor("All presidents","presidents.html"));return;}
    title(p.name,"Presidency "+p.number+" · "+p.term+" · "+p.party.label);
    const back=new URLSearchParams(params);back.delete("president");
    control.append(anchor("← Presidents","presidents.html"+(back.size?"?"+back:"")),anchor("Compare "+p.party.label,"presidents.html?party="+p.party.key));
    const list=services.filter(s=>s.p===p);
    const intro=node("section","","pres-intro"), fig=node("figure"), text=node("div");
    intro.append(fig,text);out.append(intro);
    sub("Supreme Court appointments",text);
    const people=new Set(list.map(s=>s.id)).size;
    text.append(node("p",list.length+(list.length===1?" appointment":" appointments")+" · "+people+
        (people===1?" distinct appointee":" distinct appointees")+" · "+list.filter(s=>s.chief).length+" as Chief Justice"));
    if(!list.length)text.append(node("p","No appointee took office under this president."));
    if(p.party.note)text.append(node("p",p.party.note[0]),anchor("Party history",p.party.note[1]));
    if(p.name==="William Howard Taft")text.append(person(chiefs.find(s=>s.name===p.name)));
    Explore.president(p,out);
    if(list.length)sub("In order of judicial oath");
    for(const s of list) {
        const seats=lineFor(s).seats,prev=seats[seats.indexOf(s)-1];
        row(s,out,s.role+(prev?" · Succeeded "+prev.name:" · New seat"));
    }
    explain("Only appointments that resulted in service are counted. Separate appointments to the office of Chief Justice count again. Party is the president’s affiliation.");
    source("Presidential chronology","https://guides.loc.gov/presidents-portraits/chronological");
    try {
        const id=presidentNumber(p), refs=await json("catalog/presidential-portraits.json");
        const img=new Image(); img.alt="Portrait of "+p.name;
        img.onerror=()=>{img.remove();fig.prepend(node("p","Portrait unavailable locally."));};
        img.src="catalog/presidents/"+id+".jpg";
        fig.append(img,anchor("Library of Congress ↗","https://www.loc.gov/resource/"+refs[id]+"/"));
    } catch {fig.remove();}
}
async function json(url) {
    const r=await fetch(url);
    if(!r.ok)throw new Error("Missing "+url);
    return r.json();
}
function caseList(rows,parent) {
    const list=node("div"), more=node("button","Show more cases");
    let at=0;
    function append() {
        for(const c of rows.slice(at,at+20)) {
            const a=anchor(c.name||c.id,"index.html?case="+c.id+(c.ref?"&record="+encodeURIComponent(c.ref):""));
            a.className="study-line";
            a.append(node("span",c.date),node("span","→"));
            list.append(a);
        }
        at+=20;more.hidden=at>=rows.length;
    }
    more.onclick=append;append();parent.append(list,more);
}
function metrics(items) {
    const dl=node("dl","","metrics");
    for(const [n,label] of items) {
        const div=node("div");
        div.append(node("dt",label),node("dd",typeof n==="number"?fmt(n):n));
        dl.append(div);
    }
    out.append(dl);
}
function eraOrTerm(cases,terms,isEra) {
    const era=chiefs.find(s=>s.era===params.get("era"));
    const term=terms.find(t=>t===params.get("term"));
    const label=isEra?"era":"term";
    const choices=isEra?[...chiefs].reverse().map(s=>[s.era,s.era+" Court"]):terms.map(t=>[t,t+" term"]);
    choose(label,isEra?"Chief Justice era":"Court term",[["","Browse all"],...choices],isEra?era?.era||"":term||"");
    if(isEra?!era:!term) {
        title(isEra?"Chief Justice eras":"Court terms",isEra?"Browse decisions by the era assigned in the Supreme Court Database.":"Explore the justices, vote splits and decisions recorded for each term.");
        const totals=new Map();
        for(const c of cases) {
            const key=isEra?c.groups[0][0]:c.term;
            totals.set(key,(totals.get(key)||0)+1);
        }
        const grid=node("div","",isEra?"era-list":"term-list");out.append(grid);
        for(const [key,name] of choices) {
            const a=anchor(name,"?"+label+"="+key);
            if(isEra) {
                const s=chiefs.find(s=>s.era===key);
                a.prepend(justicePortrait(s.id,s.name));a.append(node("small",period(s)));
            }
            a.append(node("small",fmt(totals.get(key)||0)+" cases"));grid.append(a);
        }
        return;
    }
    const rows=cases.filter(c=>isEra?c.groups[0][0]===era.era:c.term===term);
    const keys=new Set(rows.map(c=>c.groups[0][0]));
    const start=rows.at(-1)?.date, end=rows[0]?.date;
    title(isEra?era.era+" Court":term+" term",isEra?"Chief Justice "+era.name+" · "+period(era):
        "Recorded decisions from "+pretty(start)+" to "+pretty(end));
    control.append(anchor("Filter these cases →","index.html?"+(isEra?"court="+era.era:"term="+term)));
    out.append(Atlas.actions($("heading").textContent,isEra?null:"term",term));
    if(isEra) row(era,out,"Chief Justice");
    else for(const key of keys)out.append(anchor(key+" Court →","?era="+key),"  ");
    let zero=0,divided=0;
    for(const c of rows) {
        const categories=new Set(c.groups.map(g=>!g[4]?"unknown":g[4].endsWith("-0")?"zero":"divided"));
        if(categories.size!==1)continue;
        if(categories.has("zero"))zero++;
        if(categories.has("divided"))divided++;
    }
    metrics([[rows.length,"Cases"],[zero,"No minority votes"],[divided,"Divided"],[rows.length-zero-divided,"Mixed or unclear"]]);
    const voters=new Set(rows.flatMap(c=>c.groups.flatMap(g=>g[5].map(v=>String(Math.floor(v/10))))));
    const roster=services.filter(s=>isEra?s!==era && s.from<=era.to && s.to>=era.from && !s.chief && s.id!==era.id:
        voters.has(s.code) && rows.some(c=>c.date>=s.from && c.date<=s.to && c.groups.some(g=>g[5].some(v=>Math.floor(v/10)===+s.code))));
    const details=node("details"),summary=node("summary",isEra?"Associate service during this era":"Justices with votes during recorded service");
    details.append(summary);
    for(const s of roster)row(s,details);
    out.append(details);
    if(!isEra) {
        const changes=services.flatMap(s=>[[s.from,"Took oath",s],[s.to,"Service ended",s]])
            .filter(([day])=>day>=start && day<=end).sort(([a],[b])=>a.localeCompare(b));
        if(changes.length) {
            sub("Changes between recorded decisions");
            for(const [day,event,s] of changes) {
                const line=node("p");line.append(anchor(pretty(day),"?date="+day)," · "+event+" · ",person(s));out.append(line);
            }
        }
    } else {
        const links=node("div","","adjacent");
        for(const t of new Set(rows.map(c=>c.term)))links.append(anchor(t,"?term="+t));
        sub("Terms with decisions in this era");out.append(links);
    }
    explain("SCDB assigns each case to a term and era. Term dates here span recorded decisions only. Era labels can extend beyond a Chief Justice’s service. Roster dates come from the Court. No minority votes does not imply that every justice joined the opinion. Mixed or unclear covers missing tallies and cases with conflicting categories.");
    sub("Decisions");
    const search=node("input","","form-control");search.type="search";search.placeholder="Find a case by name, citation or ID";search.setAttribute("aria-label",search.placeholder);
    const box=node("div");out.append(search,box);
    search.oninput=()=>{
        const q=search.value.trim().toLowerCase();
        const hits=q?rows.filter(c=>[c.id,c.name,...c.cites].join(" ").toLowerCase().includes(q)):rows;
        box.replaceChildren(node("p",fmt(hits.length)+(hits.length===1?" case":" cases"),"study-meta"));caseList(hits,box);
    };
    search.oninput();
}
function compare(cases,terms) {
    title("Compare votes","Choose two justices to see where their recorded votes agreed or differed.");
    const people=[...new Map(services.map(s=>[s.id,s])).values()].sort((a,b)=>a.roster.localeCompare(b.roster));
    const names=people.map(s=>[s.id,s.roster+" ("+s.from.slice(0,4)+")"]);
    const pick=(key,fallback)=>people.some(s=>s.id===params.get(key))?params.get(key):fallback;
    const a=controls("a","First justice",names,pick("a","111")),b=controls("b","Second justice",names,pick("b","114"));
    const term=controls("during","Court term",[["","All terms"],...terms.map(t=>[t,t])],terms.includes(params.get("during"))?params.get("during"):"");
    explain("Each case counts once. Compare only SCDB majority or plurality (1) and dissent (2) on the same voting record. Concurrences, other codes and missing votes are excluded. Cases with conflicting comparisons across records are set aside. Agreement measures vote alignment, not shared reasoning.");
    function calculate() {
        out.replaceChildren();
        const q=new URLSearchParams({compare:"votes",a:a.value,b:b.value});
        if(term.value)q.set("during",term.value);
        history.replaceState(null,"","?"+q);
        if(a.value===b.value){out.append(node("p","Choose two different justices."));return;}
        const same=[],different=[];
        let mixed=0;
        for(const c of cases) {
            if(term.value&&c.term!==term.value)continue;
            const results=new Map();
            for(const g of c.groups) {
                const votes=new Map();
                for(const n of g[5]) if(n%10===1||n%10===2)votes.set(canonical(Math.floor(n/10)),n%10);
                if(votes.has(a.value)&&votes.has(b.value)) results.set(votes.get(a.value)===votes.get(b.value),g[6]);
            }
            if(results.size>1)mixed++;
            else if(results.size)(results.has(true)?same:different).push({...c,ref:[...results.values()][0]});
        }
        const total=same.length+different.length;
        if(!total){out.append(node("p","No comparable cases for this pair and period. Try another term or pair."));return;}
        metrics([[(100*same.length/total).toFixed(1)+"%","Agreement"],[total,"Comparable cases"],[same.length,"Aligned"],[different.length,"Opposed"]]);
        out.append(node("p",fmt(mixed)+" cases set aside for conflicting comparisons."));
        for(const [group,label] of [[different,"Opposed"],[same,"Aligned"]]) {
            if(!group.length)continue;
            const d=node("details");d.open=group===different;
            d.append(node("summary",label+" · "+fmt(group.length)));caseList(group,d);out.append(d);
        }
    }
    a.onchange=b.onchange=term.onchange=calculate;calculate();
}
async function init() {
    const view=["president","era","term","seat","compare"].find(key=>params.has(key))||"date";
    for(const [key,name] of [["date","Court by date"],["era","Chief Justice eras"],["term","Terms"],["seat","Seat succession"],["compare","Compare votes"]]) {
        const a=anchor(name,key==="date"?"history.html":"?"+key+"=all");
        if(view===key)a.setAttribute("aria-current","page");
        $("views").append(a);
    }
    source("Court roster","https://www.supremecourt.gov/about/members_text.aspx");
    source("FJC succession chart","https://www.fjc.gov/history/courts/supreme-court-united-states-succession-chart");
    if(view==="date")return snapshot();
    if(view==="seat")return succession();
    if(view==="president")return presidentPage();
    source("SCDB codebook","https://scdb.la.psu.edu/online-codebook/");
    out.textContent="Loading case records…";
    const [index,facets]=await Promise.all(["index","filters"].map(key=>json("catalog/data/"+key+".json?v=3")));
    const cases=index.map(([id,name,date,,cites])=>({id,name,date,cites,term:id.slice(0,4),groups:facets.cases[id][1]})).sort((a,b)=>b.date.localeCompare(a.date));
    const terms=[...new Set(cases.map(c=>c.term))].sort().reverse();
    out.replaceChildren();
    if(view==="compare")compare(cases,terms);
    else eraOrTerm(cases,terms,view==="era");
}
init().catch(error=>{
    console.error(error);
    out.replaceChildren(node("p","This research view could not load. Refresh or return to Court History."),anchor("Court History","history.html"));
});
