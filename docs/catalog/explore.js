"use strict";
const Explore = (() => {
    const {node:n,button:btn,link:a,fmt,people,seats,day,dayOf,today,json,csv,read,write,save,actions,canonical:cid,presidentURL:pu,justiceURL:ju,caseURL:cu,searchBox,norm}=Atlas;
    const params=new URLSearchParams(location.search),main=document.getElementById("content");
    const issueNames=["Unclassified","Criminal procedure","Civil rights","First Amendment","Due process","Privacy","Attorneys","Unions","Economic activity","Judicial power","Federalism","Interstate relations","Federal taxation","Miscellaneous","Private action"];
    const years=d=>(d/365.2425).toFixed(1)+" yrs";
    const pct=(a,b)=>b?(100*a/b).toFixed(1)+"%":"—";
    const number=p=>parseInt(p.number,10);
    const byDays=[...people.values()].sort((a,b)=>b.days-a.days);
    const full=(tag,cls,...contents)=>{const el=n(tag,"",cls);el.append(...contents);return el;};
    const block=(title,...items)=>full("section","v-section",n("h2",title),...items);
    const sub=t=>n("p",t,"v-sub");
    const tools=(...items)=>full("div","v-tools",...items);
    const pair=(...items)=>full("div","v-pair",...items);
    const row=(text,href,detail="")=>{const el=a(text,href,"v-row");if(detail)el.append(n("small",detail));return el;};
    const unique=arr=>[...new Set(arr)];
    const total=arr=>arr.reduce((s,x)=>s+x,0);
    const sorted=arr=>arr.sort((a,b)=>b[1]-a[1]);
    const tally=arr=>{
        const count=new Map();
        for(const x of arr)if(x!=null)count.set(x,(count.get(x)||0)+1);
        return sorted([...count]);
    };
    function counts(items) {
        const dl=n("dl","","v-counts");
        for(const [label,val,url] of items)dl.append(full("div","",n("dt",label),full("dd","",url?a(fmt(val),url):fmt(val))));
        return dl;
    }
    function select(label,items,value,fn) {
        const s=n("select","","form-select");
        s.setAttribute("aria-label",label);
        for(const [id,text] of items)s.add(new Option(text,id));
        if(items.some(([id])=>String(id)===String(value)))s.value=value;
        s.onchange=()=>fn(s.value);
        return full("label","",label,s);
    }
    function bars(items,format=fmt) {
        const chart=n("div","","v-bars"), max=Math.max(1,...items.map(r=>r[1]));
        for(const [text,num,url] of items) {
            const bar=n("i");bar.style.width=100*num/max+"%";
            chart.append(full("div","",url?a(text,url):n("span",text),full("span","v-track",bar),n("b",format(num))));
        }
        if(!items.length)chart.append(sub("No recorded observations in this selection."));
        return chart;
    }
    function listing(records,limit=5) {
        const list=n("div");
        for(const c of records.slice(0,limit))list.append(row(c.name||c.id,cu(c.id)+(c.ref?"&record="+encodeURIComponent(c.ref):""),[c.cites[0],c.date].filter(Boolean).join(" · ")));
        if(!records.length)list.append(sub("No other matching records."));
        return list;
    }
    const shape=([id,name,date,docket,cites])=>({id,name,date,docket,cites,term:id.slice(0,4)});
    let model;
    function load() {
        return model??=Promise.all([json("index"),json("filters")]).then(([index,facets])=>{
            if(facets.version!==2)throw Error("Rebuild the case filter index.");
            const cases=index.map(r=>{
                const c=shape(r),[materials,groups]=facets.cases[c.id];
                return {...c,groups,materials};
            });
            return {cases,facets,terms:unique(cases.map(c=>c.term)).sort().reverse()};
        });
    }
    function fail(el,error){console.error(error);el.append(sub("Unable to load this view. Check the catalog export and refresh."));}
    async function home(){
        document.title="SCOTUS Atlas · Explore the Supreme Court";
        document.querySelector(".nav-library")?.removeAttribute("aria-current");
        const hero=full("div","container-xl",n("p","Supreme Court of the United States","v-kicker"),
            n("h1","SCOTUS Atlas"),sub("Explore the decisions, people and history of the Supreme Court."),searchBox());
        const body=n("div","","container-xl v-body");
        main.replaceChildren(full("div","v-hero",hero),body);
        const wait=n("p","Loading the catalog…");body.append(wait);
        const cases=(await json("index")).map(shape),terms=unique(cases.map(c=>c.term));
        wait.remove();
        hero.append(tools(a("Browse cases →","?browse=1"),a("Advanced search","?browse=1&advanced=1"),
            a("Random case",cu(cases[Math.floor(Math.random()*cases.length)].id))));
        body.append(counts([["Cases",cases.length,"?browse=1"],["Justices",people.size,"justices.html"],["Presidents",presidents.length,"presidents.html"],["Court terms",terms.length,"history.html?term=all"]]));
        const members=seats.filter(s=>s.end==="present").sort((a,b)=>b.chief-a.chief||a.from-b.from);
        const roster=n("div","","v-bench");
        for(const s of members){
            const item=a("",ju(s.id));item.append(justicePortrait(s.id,s.name),n("span",s.name));roster.append(item);
        }
        const current=block("The current Court",roster);
        current.firstChild.append(a("Court by date →","history.html"));
        body.append(current);
        const onDay=cases.filter(c=>c.date.slice(5)===today.slice(5));
        const month=new Date(today+"T12:00Z").toLocaleDateString("en-US",{month:"long",day:"numeric"});
        const history=block("On this day · "+month);
        for(const s of seats.filter(s=>new Date(s.from*86400000).toISOString().slice(5,10)===today.slice(5)))
            history.append(row(s.name,ju(s.id),"Judicial oath · "+s.start));
        if(onDay.length)history.append(listing(onDay,3));
        if(history.children.length===1)history.append(sub("No indexed decisions or judicial oaths on this date."));
        body.append(pair(block("Recent decisions",listing(cases,4),a("All cases →","?browse=1")),history));
        body.append(block("Learn about the Court",tools(a("Today’s case and justice","learn.html"),
            a("Take a quiz","learn.html?view=practice"),a("Explore voting patterns","learn.html?view=votes"),
            a("Search published opinions","learn.html?view=opinions"))));
        const featured=["1953-069","1965-122","1967-043","2017-021"].map(id=>cases.find(c=>c.id===id)).filter(Boolean);
        body.append(pair(block("Selected decisions",listing(featured)),block("Research tools",row("Compare two records","explore.html?view=compare","Cases, justices, presidents or terms"),row("Voting agreement","explore.html?view=matrix","Compare justices who served together"),row("Service timeline","explore.html?view=timeline"),row("My research","explore.html?view=saved"))));
        if(read("recent").length)body.append(block("Recently viewed",...read("recent").slice(0,5).map(r=>row(r.title,r.url))));
    }
    function breakdown(rows){
        let zero=0,divided=0,close=0,per=0;
        const gaps=[],participation=[],splits=[],origins=[],issues=[],results=[];
        for(const c of rows){
            const set=fn=>unique(c.groups.map(fn));
            const split=set(g=>g[4]),sides=set(g=>g[4]?g[4].endsWith("-0")?0:1:null);
            if(sides.length===1){if(sides[0]===0)zero++;if(sides[0]===1)divided++;}
            if(split.length===1&&split[0]) {
                splits.push(split[0]);if(split[0]==="5-4")close++;
            }
            if(c.groups.every(g=>["2","6"].includes(g[3])))per++;
            const args=set(g=>g[11]).filter(Boolean);
            if(args.length===1&&args[0]<=c.date)gaps.push(day(c.date)-day(args[0]));
            const voters=unique(c.groups.flatMap(g=>g[5].map(code=>cid(Math.floor(code/10)))));
            if(voters.length)participation.push(voters.length);
            issues.push(...set(g=>g[1]));origins.push(...set(g=>g[10]));
            const codes=set(g=>g[2]);results.push(codes.length===1?codes[0]||"unknown":"mixed");
        }
        return {zero,divided,close,per,gaps,participation,splits,origins,issues,results};
    }
    const mean=arr=>arr.length?(total(arr)/arr.length).toFixed(1):"—";
    const getVote=(g,id)=>g[5].find(v=>cid(Math.floor(v/10))===id)%10;
    function justiceData(j,cases){
        const votes=[],partners=new Map(),topics=[],terms=[];
        let written=0,participated=0;
        for(const c of cases){
            if(c.groups.some(g=>cid(g[8])===j.id))written++;
            const groups=c.groups.filter(g=>getVote(g,j.id));
            if(!groups.length)continue;
            participated++;
            const codes=unique(groups.map(g=>getVote(g,j.id)));
            votes.push(codes.length===1?codes[0]:0);
            topics.push(...unique(groups.map(g=>g[1])));terms.push(c.term);
            const pairVotes=new Map();
            for(const g of groups){
                const v=getVote(g,j.id);
                if(v!==1&&v!==2)continue;
                for(const packed of g[5]){
                    const other=cid(Math.floor(packed/10)),code=packed%10;
                    if(j.id===other||![1,2].includes(code))continue;
                    if(!pairVotes.has(other))pairVotes.set(other,new Set());
                    pairVotes.get(other).add(code===v);
                }
            }
            for(const [id,seen] of pairVotes)if(seen.size===1){
                const count=partners.get(id)||[0,0];count[1]++;if(seen.has(true))count[0]++;partners.set(id,count);
            }
        }
        const num=(...values)=>votes.filter(v=>values.includes(v)).length;
        const majority=num(1),dissent=num(2),concur=num(3,4);
        return {written,participated,majority,dissent,concur,partners,topics,terms};
    }
    const personStats=(j,d)=>[["Service",years(j.days)],["Tenure rank",1+byDays.filter(p=>p.days>j.days).length],["Cases with votes",d.participated],["Recorded writer",d.written],["Majority / plurality",pct(d.majority,d.participated)],["Dissent",pct(d.dissent,d.participated)],["Concurrence",pct(d.concur,d.participated)],["Other or mixed",d.participated-d.majority-d.dissent-d.concur]];
    async function justice(j,root) {
        root.append(actions(j.label,"justice",j.id));
        const detail=n("div");root.append(detail);
        try{
            const {cases}=await load(),d=justiceData(j,cases);
            const peers=[...d.partners].sort((a,b)=>b[1][0]-a[1][0]);
            const stats=block("Service and voting",counts(personStats(j,d)),sub("Percentages use cases with a recorded vote. Mixed classifications count separately. Writer counts are for opinions or judgments identified by SCDB."),
                tools(a("Cases as writer","index.html?writer="+j.id),a("All recorded votes","index.html?justice="+j.id),a("Voting matrix","explore.html?view=matrix&focus="+j.id)));
            const partners=peers.slice(0,6).map(([id,[same,count]])=>[people.get(id)?.label||id,same,"history.html?compare=votes&a="+j.id+"&b="+id,pct(same,count)]);
            const role=block("Most shared votes",...partners.map(([name,num,url,rate])=>row(name,url,fmt(num)+" aligned · "+rate)));
            const issue=block("Cases by issue",bars(tally(d.topics).slice(0,7).map(([i,num])=>[issueNames[i],num,"index.html?justice="+j.id+"&issue="+i])));
            const peersList=byDays.filter(x=>x!==j&&j.seats.some(t=>x.seats.some(s=>s.from<t.to&&s.to>t.from)));
            const folds=full("details","v-fold",n("summary","Fellow justices · "+peersList.length),...peersList.map(x=>a(x.label,ju(x.id))));
            const byTerm=tally(d.terms).sort(([a],[b])=>b.localeCompare(a));
            const chart=full("details","v-fold",n("summary","Cases by term"),bars(byTerm.map(([t,count])=>[t,count,"index.html?justice="+j.id+"&term="+t])));
            detail.append(stats,tools(a("Explore voting partners and opponents","learn.html?view=votes&id="+j.id),
                a("Career by term and subject","learn.html?view=career&id="+j.id)),pair(role,issue),folds,chart);
        }catch(e){fail(detail,e);}
    }
    function presStats(p) {
        const list=seats.filter(s=>s.p===p),durations=list.map(s=>s.to-s.from);
        return [["Appointments",list.length],["Chief appointments",list.filter(s=>s.chief).length],["Still serving in role",list.filter(s=>s.end==="present").length],["Appointment rank",1+presidents.filter(x=>x.seats.length>list.length).length],
            ["Associate appointments",list.filter(s=>!s.chief).length],["Combined service",years(total(durations))],["Mean per appointment",list.length?years(total(durations)/list.length):"—"],["Distinct people",new Set(list.map(s=>s.id)).size]];
    }
    function president(p,parent){
        const list=seats.filter(s=>s.p===p);
        parent.append(actions(p.name,"president",number(p)),counts(presStats(p)));
        if(list.length) {
            parent.append(tools(a("Follow the Court over time","learn.html?view=bench&year="+list[0].start.match(/\d{4}/)[0])));
            const duration=sorted(list.map(s=>[s.name+" · "+s.role,s.to-s.from,ju(s.id)]));
            parent.append(block("Time served by appointment",bars(duration,years),sub("Each role is measured from its judicial oath to its end date or today.")));
            const data=[];
            for(let year=+p.term.slice(0,4);year<=+today.slice(0,4);year++){
                const date=day([year+"-12-31",today].sort()[0]);
                const active=list.filter(s=>s.from<=date&&s.to>=date);
                if(active.length)data.push([year,active.length,"history.html?date="+new Date(date*86400000).toISOString().slice(0,10)]);
            }
            if(data.length)parent.append(full("details","v-fold",n("summary","Appointees serving at year end"),bars(data)));
        }
    }

function scopeUI(parent,terms,cases,draw) {
        const choices=[["","All terms and eras"],...unique(cases.map(c=>c.groups[0][0])).map(x=>[x,x+" Court"]),...terms.map(x=>[x,x+" term"])];
        const key=choices.some(([id])=>params.get("scope")===id)?params.get("scope"):"";
        const output=n("div");
        function change(value){
            if(value)params.set("scope",value);else params.delete("scope");
            history.replaceState(null,"","?"+params);
            output.replaceChildren();draw(output,value?cases.filter(c=>c.term===value||c.groups[0][0]===value):cases,
                value?"&"+(/^\d+$/.test(value)?"term":"court")+"="+value:"");
        }
        parent.append(select("Scope",choices,key,change),output);change(key);
    }
    const outcome=["Unknown","Stay or motion granted","Affirmed","Reversed","Reversed and remanded","Vacated and remanded","Mixed result","Mixed with remand","Vacated","Denied or dismissed","Certification","No disposition"];
    function stats(parent,data){
        const {cases,terms,facets}=data;
        scopeUI(parent,terms,cases,(box,rows,suffix)=>{
            const d=breakdown(rows);
            const route=(key,v)=>"index.html?"+key+"="+encodeURIComponent(v)+suffix+(key==="split"?"&consistent=1":"");
            const dataRows=[["Cases",rows.length,"index.html?browse=1"+suffix],["No minority votes",d.zero],["Divided",d.divided],["Mixed or unclear",rows.length-d.zero-d.divided],
                ["5–4 cases",d.close,route("split","5-4")],["Per curiam",d.per],["Avg. voters recorded",mean(d.participation)],["Avg. days to decision",mean(d.gaps)]];
            box.append(counts(dataRows),sub("Argument interval available for "+fmt(d.gaps.length)+" cases. Each case counts once per issue. Only consistent vote splits enter the split chart."),
                tools(btn("Export summary",()=>csv("court-statistics",[["Scope","Measure","Value"],...dataRows.map(([k,v])=>[params.get("scope")||"All",k,v])])),a("How counts work","?view=sources")));
            const issue=block("Issue areas",bars(tally(d.issues).map(([i,x])=>[issueNames[i],x,route("issue",i)])));
            const split=block("Voting splits",bars(tally(d.splits).slice(0,12).map(([s,x])=>[s.replace("-","–"),x,route("split",s)])));
            const authors=new Map(),votes=new Map();
            for(const c of rows){
                const byJustice=new Map();
                for(const g of c.groups)for(const v of g[5]){
                    const id=cid(Math.floor(v/10));
                    if(!byJustice.has(id))byJustice.set(id,new Set());
                    byJustice.get(id).add(v%10);
                }
                for(const id of unique(c.groups.map(g=>g[8]&&cid(g[8])).filter(Boolean)))authors.set(id,1+(authors.get(id)||0));
                for(const [id,values] of byJustice){
                    const counts=votes.get(id)||[0,0,0,0];counts[0]++;
                    if(values.size===1){
                        const code=[...values][0];
                        if(code===1)counts[1]++;
                        if(code===2)counts[2]++;
                        if(code===3||code===4)counts[3]++;
                    }
                    votes.set(id,counts);
                }
            }
            const ranking=block("Justice records"),chart=n("div");
            function rank(k) {
                const scores=sorted([...votes].map(([id,c])=>[id,k==="writer"?authors.get(id)||0:c[+k]])).filter(x=>x[1]);
                chart.replaceChildren(bars(scores.slice(0,12).map(([id,x])=>[people.get(id)?.label||id,x,ju(id)])),
                    btn("Export all rankings",()=>csv("justice-rankings",[["Justice","Count","Measure","Scope"],...scores.map(([id,x])=>[people.get(id)?.label||id,x,k==="writer"?k:["Votes","Majority","Dissent","Concurrence"][+k],params.get("scope")||"All"])])));
            }
            ranking.append(select("Rank by",[["writer","Recorded writer"],["0","Cases with votes"],["1","Majority / plurality"],["2","Dissents"],["3","Concurrences"]],"writer",rank),chart);rank("writer");
            const trends=block("Decision patterns"),plot=n("div");
            function trend(k){
                const weekday=new Intl.DateTimeFormat("en-US",{weekday:"long",timeZone:"UTC"});
                const groups=tally(rows.map(c=>k==="weekday"?weekday.format(new Date(c.date+"T12:00Z")):
                    k==="term"?c.term:k==="year"?c.date.slice(0,4):k==="era"?c.groups[0][0]:c.date.slice(5,7)));
                if(["term","year","month"].includes(k))groups.sort(([a],[b])=>k==="month"?a.localeCompare(b):b.localeCompare(a));
                const links=groups.map(([label,num])=>[label,num,k==="term"||k==="era"?"history.html?"+k+"="+label:k==="year"?route("year",label):null]);
                plot.replaceChildren(bars(links.slice(0,15)));
                if(links.length>15)plot.append(full("details","v-fold",n("summary","Show earlier periods"),bars(links.slice(15))));
            }
            trends.append(select("Group by",[["term","Court term"],["year","Decision year"],["era","Chief Justice era"],["month","Month number"],["weekday","Day of week"]],"term",trend),plot);trend("term");
            box.append(pair(issue,split),pair(ranking,trends),pair(block("Dispositions · SCDB",bars(tally(d.results).map(([k,x])=>[outcome[k]||k,x]))),
                block("Courts under review",bars(tally(d.origins).slice(0,10).map(([k,x])=>[facets.courts[k],x,route("reviewed",facets.courts[k])])))));
        });
        parent.append(tools(a("Historical rankings","learn.html?view=records"),a("Trends by term","learn.html?view=trends"),
            a("Voting coalitions","learn.html?view=votes"),a("Court geography","learn.html?view=places")));
        const historic=block("Historical records · all years");
        const totals=tally(cases.map(c=>c.term));
        const divided=terms.map(t=>[t,breakdown(cases.filter(c=>c.term===t)).divided]);
        const changes=unique(seats.flatMap(s=>[s.from,s.end==="present"?s.to:s.to+1])).sort((a,b)=>a-b);
        const spans=sorted(changes.slice(1).map((x,i)=>[changes[i],x-changes[i]]).filter(([t])=>seats.some(s=>s.from<=t&&t<=s.to)));
        const stamp=t=>new Date(t*86400000).toISOString().slice(0,10);
        const chiefs=seats.filter(s=>s.chief).sort((a,b)=>(b.to-b.from)-(a.to-a.from));
        const appointment=tally(seats.map(s=>new Date(s.from*86400000).getUTCFullYear()));
        const most=sorted(divided)[0];
        historic.append(pair(full("div","",row("Busiest term · "+totals[0][0],"history.html?term="+totals[0][0],fmt(totals[0][1])+" cases"),
            row("Most divided decisions · "+most[0],"history.html?term="+most[0],fmt(most[1])+" cases"),
            row("Most oaths in a year · "+appointment[0][0],"justices.html?year="+appointment[0][0],appointment[0][1]+" oaths"),
            row("Longest gap between roster changes","history.html?date="+stamp(spans[0][0]),stamp(spans[0][0])+" · "+fmt(spans[0][1])+" days")),
            full("div","",...[["Longest service",byDays[0]],["Shortest service",byDays.at(-1)],["Longest serving Chief Justice",chiefs[0]],["Shortest serving Chief Justice",chiefs.at(-1)]].map(([text,p])=>row(text,ju(p.id),p.name+" · "+years(p.days??p.to-p.from))))));
        parent.append(historic,pair(block("Appointments by president",bars(sorted(presidents.map(p=>[p.name,p.seats.length,pu(p)])).slice(0,10))),
            block("Appointments by party",bars(tally(seats.map(s=>s.p.party.label))),sub("Party affiliation belongs to the appointing president."))));
    }
    function matrix(parent,{cases,terms}){
        const focus=people.get(params.get("focus"));
        const defaultTerm=focus?cases.find(c=>c.groups.some(g=>getVote(g,focus.id)))?.term:terms[0];
        const term=terms.includes(params.get("term"))?params.get("term"):defaultTerm;
        const target=n("div");
        function render(t) {
            params.set("term",t);history.replaceState(null,"","?"+params);
            const rows=cases.filter(c=>c.term===t);
            const ids=unique(rows.flatMap(c=>c.groups.flatMap(g=>g[5].map(v=>cid(Math.floor(v/10)))))).filter(id=>people.has(id));
            const data=Object.fromEntries(ids.map(id=>[id,justiceData(people.get(id),rows).partners]));
            const table=n("table","","v-table"),header=n("tr"),exportRows=[["First","Second","Aligned","Comparable","Term"]];
            header.append(n("th","Justice"));ids.forEach((id,i)=>header.append(n("th",i+1)));table.append(header);
            ids.forEach((id,i)=>{
                const tr=n("tr");tr.append(full("th","",a((i+1)+". "+people.get(id).label,ju(id))));
                ids.forEach((other,k)=>{
                    const td=n("td"),[same,num]=data[id].get(other)||[0,0];
                    if(num){
                        const el=a(pct(same,num),"history.html?compare=votes&a="+id+"&b="+other+"&during="+t);
                        el.title=people.get(id).label+" and "+people.get(other).label+" · "+same+" of "+num+" aligned";
                        el.setAttribute("aria-label",el.title);
                        td.style.background="rgba(83,148,108,"+(same/num)**3*.66+")";td.append(el);
                        if(k>i)exportRows.push([people.get(id).label,people.get(other).label,same,num,t]);
                    }else td.textContent="—";
                    tr.append(td);
                });table.append(tr);
            });
            target.replaceChildren(sub("Darker cells show more agreement. Select a percentage to inspect its cases. A dash means no comparison. Columns use the row numbers."),full("div","v-scroll",table),tools(btn("Export matrix",()=>csv("agreement-"+t,exportRows)),a("Compare across terms","history.html?compare=all")));
        }
        parent.append(select("Court term",terms.map(t=>[t,t]),term,render),target);render(term);
    }
    function timeline(parent){
        const list=n("div"),start=+today.slice(0,4);
        const choices=[["all","All years"],...Array.from({length:Math.floor((start-1789)/25)+1},(_,i)=>[String(1789+i*25),1789+i*25+"–"+Math.min(start,1813+i*25)])];
        const draw=()=>{
            const era=params.get("range"),from=era&&choices.some(([k])=>k===era)&&era!=="all"?+era:1789;
            const end=from===1789&&era!=="1789"?start:Math.min(from+24,start);
            const low=day(from+"-01-01"),high=day(end+"-12-31");
            list.replaceChildren(sub("Service from "+from+" to "+end+". Gold bars indicate Chief Justice service. Select a name for the profile or a bar for the Court at the oath."));
            const groups=seats.filter(s=>s.to>=low&&s.from<=high);
            for(const s of groups) {
                const bar=a("","history.html?date="+new Date(s.from*86400000).toISOString().slice(0,10),s.chief?"v-chief":"");
                bar.title=s.name+" · "+s.role+" · "+s.start+" – "+s.end;bar.setAttribute("aria-label",bar.title);
                bar.style.left=100*(Math.max(low,s.from)-low)/(high-low)+"%";
                bar.style.width=100*(Math.min(high,s.to)-Math.max(low,s.from))/(high-low)+"%";
                list.append(full("div","v-time",a(s.name,ju(s.id)),full("div","",bar),n("small",s.start.match(/\d{4}/)[0]+"–"+s.end.slice(s.end==="present"?0:-4))));
            }
            const party=block("Court composition by appointing party",sub("Year-end snapshots, with the present year measured today. Each segment represents the number of serving appointments."));
            const interval=high-low>365*30?10:1;
            for(let y=from;y<=end;y+=interval){
                const date=y===start?today:y+"-12-31",x=day(date);
                const set=seats.filter(s=>s.from<=x&&s.to>=x);
                const trail=full("div","v-composition",a(y,"history.html?date="+date));
                for(const [key,num] of tally(set.map(s=>s.p.party.label)))trail.append(n("span",key+" "+num));
                party.append(trail);
            }
            list.append(party);
        };
        parent.append(select("Time period",choices,params.get("range")||"all",v=>{params.set("range",v);history.replaceState(null,"","?"+params);draw();}),list);draw();
    }

function compare(parent,{cases,terms}){
        const types={justice:"Justices",president:"Presidents",case:"Cases",term:"Court terms"};
        const kind=Object.hasOwn(types,params.get("kind"))?params.get("kind"):"justice";
        const box=n("div"),picks=tools(),inputs=[];
        const options=kind==="justice"?[...people.values()].sort((a,b)=>a.roster.localeCompare(b.roster)).map(j=>[j.id,j.label]):
            kind==="term"?terms.map(t=>[t,t+" term"]):kind==="president"?presidents.map(p=>[String(number(p)),p.name]):null;
        const defaults={case:["1953-069","1954-085"],justice:["111","114"],president:["1","32"],term:[terms[0],terms[1]]}[kind];
        parent.append(select("Compare",Object.entries(types),kind,k=>location.search="?view=compare&kind="+k),picks,box);
        function dataFor(id){
            if(kind==="term"){
                const rows=cases.filter(c=>c.term===id),d=breakdown(rows);
                return [id+" term","history.html?term="+id,[["Cases",rows.length],["No minority",d.zero],["Divided",d.divided],["5–4 decisions",d.close],["Per curiam",d.per],["Mean days to decision",mean(d.gaps)],["Leading issue",issueNames[tally(d.issues)[0]?.[0]]||"—"]]];
            }
            if(kind==="justice"){
                const j=people.get(id);return [j.label,ju(id),personStats(j,justiceData(j,cases))];
            }
            if(kind==="president"){
                const p=presidents.find(p=>number(p)===+id);return [p.name,pu(p),presStats(p)];
            }
            const c=cases.find(c=>c.id===id);
            const labels=fn=>unique(c.groups.map(fn).filter(Boolean)).join(" · ")||"—";
            return [c.name||id,cu(id),[["Case ID",id],["Citation",c.cites.join(" · ")||"—"],["Decision",c.date],["Court",labels(g=>g[0])],["Issue",labels(g=>issueNames[g[1]])],["Vote",labels(g=>g[4])],["Writer",labels(g=>people.get(cid(g[8]))?.label)],["Disposition (SCDB)",labels(g=>outcome[g[2]]||g[2])],["Records",c.groups.length]]];
        }
        function display(){
            const [x,y]=inputs.map(el=>el.value);
            box.replaceChildren();
            if(x===y){box.append(sub("Select two different records."));return;}
            if(!options&&![x,y].every(id=>cases.some(c=>c.id===id))){box.append(sub("Choose a case from the matching results."));return;}
            const [u,v]=[dataFor(x),dataFor(y)];
            const table=full("table","v-table v-compare",full("tr","",n("th","Measure"),full("th","",a(u[0],u[1])),full("th","",a(v[0],v[1]))));
            const rows=u[2].map(([label,val],i)=>[label,val,v[2][i][1]]);
            for(const [label,left,right] of rows)table.append(full("tr","",n("th",label),n("td",left),n("td",right)));
            const url=new URLSearchParams({view:"compare",kind,a:x,b:y});
            history.replaceState(null,"","?"+url);
            const bar=tools(btn("Export comparison",()=>csv("comparison",[["Measure",u[0],v[0]],...rows])),btn("Save comparison",()=>save(u[0]+" vs. "+v[0])));
            if(kind==="justice")bar.append(a("Inspect paired votes →","history.html?compare=votes&a="+x+"&b="+y));
            box.append(full("div","v-scroll",table),bar);
        }
        for(const [i,key] of ["a","b"].entries()){
            const label=i?"Second record":"First record";
            const initial=params.get(key)||defaults[i];
            if(options){
                const wrap=select(label,options,initial,display);picks.append(wrap);inputs.push(wrap.querySelector("select"));
            }else{
                const field=n("input","","form-control"),choices=n("div","","v-suggest");
                field.type="search";field.value=initial;field.placeholder="Name, citation or ID";inputs.push(field);
                const wrap=full("div","v-picker",full("label","",label,field),choices);picks.append(wrap);
                field.oninput=()=>{
                    choices.replaceChildren();
                    const query=norm(field.value);
                    if(!query)return;
                    for(const c of cases.filter(c=>norm([c.id,c.name,...c.cites].join(" ")).includes(query)).slice(0,8))
                        choices.append(btn(c.id+" · "+c.name,()=>{field.value=c.id;choices.replaceChildren();display();}));
                };
                field.onkeydown=e=>{if(e.key==="Enter"){choices.replaceChildren();display();}};
            }
        }
        if(inputs[0].value===inputs[1].value)inputs[1].value=defaults.find(id=>id!==inputs[0].value);
        display();
    }
    function saved(parent){
        parent.append(sub("Collections, searches, reading notes and recent pages are stored in this browser for this site. Export a copy before clearing site data."));
        const list=n("div");parent.append(list);
        function refresh(folder=""){
            list.replaceChildren();
            const saved=read("saved"),choices=unique(saved.map(s=>s.folder));
            if(!choices.includes(folder))folder="";
            list.append(tools(select("Collection",[["","All collections"],...choices.map(s=>[s,s])],folder,refresh),
                btn("Export notes",()=>csv("research",[["Collection","Record","Notes","URL"],...saved.map(s=>[s.folder,s.title,s.note,new URL(s.url,location.href).href])]))));
            if(saved.length)list.append(a("Study saved cases as flashcards","learn.html?view=practice&mode=cards&saved=1"+(folder?"&folder="+encodeURIComponent(folder):"")));
            if(!saved.length)list.append(sub("Choose Save & annotate on a record or Save search on Cases to start a collection."));
            for(const s of saved.filter(r=>!folder||r.folder===folder)){
                const item=full("div","v-saved",row(s.title,s.url,s.folder),n("p",s.note));
                item.append(tools(btn("Edit",()=>{save(s.title,s.url);document.querySelector("dialog[open]").onclose=function(){this.remove();refresh(folder);};}),
                    btn("Remove",()=>{if(confirm("Remove this saved record and its notes?")){write("saved",read("saved").filter(x=>x.url!==s.url));refresh(folder);}})));
                list.append(item);
            }
            const recent=read("recent");
            if(recent.length)list.append(block("Recently viewed",...recent.map(s=>row(s.title,s.url)),btn("Clear history",()=>{write("recent",[]);refresh(folder);})));
        }
        refresh();
    }
    async function sources(parent,data){
        const {cases,terms}=data;
        const refs=await json("references").catch(()=>null);
        const ncases=cases.length;
        const coverage=[["Cases",ncases],["Terms",terms.length],["Recorded votes",cases.filter(c=>c.groups.some(g=>g[5].length)).length],["Writer identified",cases.filter(c=>c.groups.some(g=>g[8])).length],
            ...[[1,"Official PDF"],[2,"CourtListener"],[4,"Argument link"],[8,"Amicus records"]].map(([bit,label])=>[label,cases.filter(c=>c.materials&bit).length])];
        const eras=tally(cases.map(c=>c.groups[0][0]));
        parent.append(counts(coverage),btn("Export coverage",()=>csv("coverage",[["Measure","Count"],...coverage])),
            block("Published coverage",sub("Counts describe the current public export. A missing link can reflect a gap in the source or in matching. A linked document may describe a different event in the same proceeding."),
                sub(refs?fmt(refs.documents)+" searchable documents in the published reference index.":"Published document index unavailable."),bars(eras.map(([era,count])=>[era+" Court",count,"history.html?era="+era]))),
            block("Case and vote counts",sub("SCDB case IDs are counted once. A case can appear in more than one issue or source group. No minority means zero recorded minority votes across the records, regardless of participation. Divided means every record has minority votes. Mixed or unclear covers conflicts and missing tallies. Vote split counts require identical tallies. Per curiam uses types 2 and 6."),
                sub("Justice profiles count a case once for each recorded voter. A consistent vote code of 1 means majority or plurality, 2 means dissent and 3 or 4 means concurrence. Other and conflicting codes are grouped separately. Pairwise agreement compares only codes 1 and 2 on the same record. Writer counts use the named opinion or judgment writer. They exclude unmatched names."),
                sub("Argument time is the elapsed number of calendar days from a single known original argument date to decision. Negative intervals are excluded. Service years use elapsed days divided by 365.2425. Uncertain dates use the date listed by the Court. Current service runs through today. Appointment service is attributed by role. Party refers to the appointing president.")),
            block("Data dictionary and sources",sub("Term identifies the Court session. Decision year uses the calendar date. Origin is the court where the case began. Court under review identifies the source of the decision reviewed. SCDB dispositions retain source classifications. Automatic references require review and never imply legal treatment."),
                ...[["Supreme Court Database","https://scdb.la.psu.edu/online-codebook/"],["Court membership","https://www.supremecourt.gov/about/members_text.aspx"],["Judicial succession","https://www.fjc.gov/history/courts/supreme-court-united-states-succession-chart"],["U.S. Reports","https://www.govinfo.gov/app/collection/usreports"],["CourtListener","https://www.courtlistener.com/"],["Oral arguments","https://www.oyez.org/"],["Amicus briefs","https://amicispace.ucmerced.edu/"]].map(([t,url])=>row(t,url))));
    }
    function related(root,id,entry,g){
        const view=n("div","","v-related");
        root.append(view);
        const date=parts=>{const m=/^(\d+)\/(\d+)\/(\d{4})$/.exec(parts||"");return m?m[3]+"-"+m[1].padStart(2,"0")+"-"+m[2].padStart(2,"0"):parts;};
        const argument=date(g.dateArgument),days=day(entry.date)-day(argument);
        const events=[[argument,"Argued"],[date(g.dateRearg),"Reargued"],[entry.date,"Decided"]].filter(([d])=>d);
        const time=full("div","v-events",...events.map(([d,label])=>full("div","",n("strong",label),n("span",d))));
        if(days>=0)time.append(full("div","",n("strong",days+" days"),n("span","Argument to decision")));
        if(events.length>1)view.append(block("Case timeline",time));
        load().then(({cases})=>{
            const pos=cases.findIndex(c=>c.id===id);
            const group=cases[pos].groups.find(x=>x[6]===g.ref)||cases[pos].groups[0];
            const bar=tools();
            if(cases[pos+1])bar.append(a("← Older record",cu(cases[pos+1].id)));
            if(cases[pos-1])bar.append(a("Newer record →",cu(cases[pos-1].id)));
            const others=cases.filter(c=>c.id!==id);
            const same=others.filter(c=>c.date===entry.date);
            const cols=[];
            if(same.length)cols.push(block("Also decided that day",listing(same,3),a("All decisions on this date","?from="+entry.date+"&to="+entry.date)));
            const decided=day(entry.date);
            const nearest=others.map(c=>[Math.abs(day(c.date)-decided),c]).sort((x,y)=>x[0]-y[0]).map(item=>item[1]);
            for(const [i,label,key] of [[1,"Same issue area","issue"],[8,"Same recorded writer","writer"]])if(group[i]){
                const matches=nearest.filter(c=>c.groups.some(h=>cid(h[i])===cid(group[i])));
                if(matches.length)cols.push(block(label,listing(matches,3),a("All matching cases","?"+key+"="+cid(group[i]))));
            }
            view.append(bar,sub("Nearby records and metadata matches do not establish a precedent relationship."),pair(...cols));
        }).catch(e=>fail(view,e));
    }
    async function start(){
        const labels={stats:"Court statistics",matrix:"Voting agreement",timeline:"Service timeline",compare:"Compare records",saved:"My research",sources:"Coverage & methods",about:"About SCOTUS Atlas"};
        const key=Object.hasOwn(labels,params.get("view"))?params.get("view"):"stats";
        const nav=tools(...Object.entries(labels).map(([k,v])=>{const l=a(v,"?view="+k);if(k===key)l.setAttribute("aria-current","page");return l;}));
        const body=n("div","","container-xl v-body");
        document.title=labels[key]+" · SCOTUS Atlas";
        main.replaceChildren(full("div","v-head",full("div","container-xl",nav,n("h1",labels[key]))),body);
        if(key==="saved")return saved(body);
        if(key==="timeline")return timeline(body);
        if(key==="about"){
            body.append(block("An interconnected Supreme Court archive",sub("SCOTUS Atlas connects decisions with the justices who heard them and the presidents who appointed them. Use the source links on each record to check the underlying documents."),
                row("Coverage and methodology","?view=sources"),row("Browse the project on GitHub","https://github.com/caninecrew/scotus-atlas"),row("Report a correction","https://github.com/caninecrew/scotus-atlas/issues/new","Include the record URL and a source.")),
                block("Release history",sub("2.1 · Guided practice, case studies, opinion search, voting networks, historical trends and a shared mobile menu."),sub("2.0 · Global search, comparisons, research collections, statistics and accessibility controls."),sub("Court History · Court snapshots, service lines, voting comparisons and searchable documents.")),
                block("Keyboard shortcuts",sub("Press / to search, Escape to close the dialog, and Ctrl+P or Command+P to print. Find text size and dark mode in Research.")));return;
        }
        const wait=n("p","Preparing records…");body.append(wait);
        try {const data=await load();wait.remove();await ({stats,matrix,compare,sources})[key](body,data);}
        catch(e){wait.remove();fail(body,e);}
    }
    if(location.pathname.endsWith("/explore.html"))start();
    return {home,justice,president,related,load,full,sub,block,tools,pair,counts,bars,row,select,
        tally,unique,sorted,breakdown,issueNames,outcome,justiceData,pct,years,listing};
})();
