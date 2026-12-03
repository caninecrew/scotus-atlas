"use strict";
const Patterns=(()=>{
    const {root,query,all,url,table,choose,iso}=Learn;
    const {full,block,sub,pair,tools,counts,bars,tally,unique,breakdown,issueNames,justiceData,pct,years,listing}=Explore;
    const {node:n,link:a,button:btn,day,today,people,seats,canonical:cid,caseURL:cu,justiceURL:ju,presidentURL:pu,fmt}=Atlas;
    const sorted=items=>items.sort((x,y)=>y[1]-x[1]);
    const byTerm=t=>"history.html?term="+t;
    const names=all.map(j=>[j.id,j.label]);
    const line=s=>seatKey(s.code,s.role);
    const lines=Object.entries(seatLines).map(([key,codes])=>[key,codes.map(code=>seats.find(s=>s.id===cid(code)&&line(s)===key))]);
    const roster=d=>seats.filter(s=>s.from<=d&&s.to>=d)
        .filter((s,_,group)=>!group.some(t=>t.from>s.from&&(t.id===s.id||line(t)===line(s))))
        .sort((s,t)=>t.chief-s.chief||s.from-t.from);
    const changes=unique(seats.flatMap(s=>[s.from,s.to+1])).sort((x,y)=>x-y);
    const gaps=lines.flatMap(([key,list])=>list.slice(1).map((s,i)=>[key,list[i],s,s.from-list[i].to-1])).filter(r=>r[3]>0).sort((x,y)=>y[3]-x[3]);
    const folds=(title,...children)=>full("details","v-fold",n("summary",title),...children);
    function bench(){
        const end=+today.slice(0,4),slider=n("input"),output=n("div"),year=n("output");
        slider.type="range";slider.min=1789;slider.max=end;slider.setAttribute("aria-label","Year");
        slider.value=+query.get("year")||end;
        const skip=step=>{slider.value=+slider.value+step;draw();};
        let timer;
        const stop=()=>{clearInterval(timer);timer=null;play.textContent="Play years";};
        const play=btn("Play years",()=>{
            if(timer){stop();return;}
            if(+slider.value===end){slider.value=1789;draw();}
            play.textContent="Pause";
            timer=setInterval(()=>{skip(1);if(+slider.value===end)stop();},900);
        });
        function draw(){
            const y=+slider.value,d=y===end?today:y+"-12-31",members=roster(day(d));
            history.replaceState(null,"",url("bench",{year:y}));year.textContent=y;
            const grid=n("div","","v-bench");
            for(const s of members)grid.append(fullLink(ju(s.id),justicePortrait(s.id,s.name),n("span",people.get(s.id).label),n("small",s.chief?"Chief Justice":s.p.name)));
            output.replaceChildren(tools(a("Court on "+d,"history.html?date="+d),a("Service timeline","explore.html?view=timeline")),grid,
                pair(block("Appointing presidents",bars(tally(members.map(s=>s.p)).map(([p,x])=>[p.name,x,pu(p)]))),
                    block("Appointing parties",bars(tally(members.map(s=>s.p.party.label))))));
            if(!members.length)output.append(sub("No recorded judicial oaths by this date."));
        }
        function fullLink(href,...kids){const item=a("",href);item.append(...kids);return item;}
        slider.oninput=()=>{stop();draw();};
        document.addEventListener("visibilitychange",()=>{if(document.hidden)stop();});
        root.append(sub("Year-end membership through the present. On transition days, the incoming appointment takes priority. Party describes the appointing president."),
            full("div","l-slider",year,slider),tools(btn("← Earlier",()=>{stop();skip(-1);}),play,btn("Later →",()=>{stop();skip(1);})),output);draw();
        const selected=query.get("line");
        root.append(block("Gaps between successive appointments",sub("Full days between recorded end and oath dates. Excludes abolished seats and open-ended intervals. A dagger marks an uncertain date."),
            choose("Seat line",[["","All lines"],...lines.map(([k,list])=>[k,k==="chief"?"Chief Justice":list[0].name+" seat"])],"line",""),
            table(["Outgoing","End","Successor","Oath","Days"],gaps.filter(([k])=>!selected||selected===k).map(([k,x,y,num])=>
                [a(x.name,"history.html?seat="+k),x.end,a(y.name,ju(y.id)),y.start,num]))));
    }
    function summary(rows,id){
        const data=justiceData(people.get(id),rows);
        return [data.participated,data.written,data.majority,data.dissent,data.concur,data.participated-data.majority-data.dissent-data.concur];
    }
    function career({cases}){
        const j=people.get(query.get("id"))||people.get("111");
        root.append(choose("Justice",names,"id",j.id),tools(a("Full profile",ju(j.id)),a("Voting connections",url("votes",{id:j.id}))));
        const terms=new Map(),subjects=new Map(),written=[];
        for(const c of cases){
            const relevant=c.groups.filter(g=>g[5].some(v=>cid(Math.floor(v/10))===j.id)||cid(g[8])===j.id);
            if(!relevant.length)continue;
            if(relevant.some(g=>cid(g[8])===j.id))written.push(c);
            if(!terms.has(c.term))terms.set(c.term,[]);
            terms.get(c.term).push(c);
            for(const k of unique(relevant.map(g=>g[1]).filter(Boolean))){
                if(!subjects.has(k))subjects.set(k,[]);
                subjects.get(k).push({...c,groups:relevant.filter(g=>g[1]===k)});
            }
        }
        const t=[...terms].sort(([x],[y])=>x.localeCompare(y)).map(([k,r])=>[k,...summary(r,j.id)]);
        const issues=[...subjects].map(([k,r])=>[k,...summary(r,j.id)]).sort((x,y)=>y[1]-x[1]);
        const timeline=block(j.label,...j.seats.map(s=>Explore.row(s.role+" · "+s.start+" – "+s.end,pu(s.p),"Appointed by "+s.p.name+" · "+s.state)));
        const snapshots=block("Court membership during service");
        for(const s of j.seats){
            const dates=changes.filter(d=>d>=s.from&&d<=s.to&&roster(d).includes(s));
            snapshots.append(folds(s.role+" · "+dates.length+" roster dates",...dates.map(d=>Explore.row(iso(d),"history.html?date="+iso(d),
                roster(d).map(x=>people.get(x.id).label).join(" · ")))));
        }
        root.append(pair(timeline,snapshots));
        const measure=[["1","Recorded votes"],["2","Writer credits"],["3","Majority / plurality share"],["4","Dissent share"],["5","Concurrence share"]];
        const chart=n("div");
        function draw(k){
            const series=t.map(([term,...r])=>[term,+k<3?r[k-1]:r[0]?100*r[k-1]/r[0]:null,"index.html?term="+term+"&"+(k==="2"?"writer":"justice")+"="+j.id]).filter(r=>r[1]!=null);
            chart.replaceChildren(bars(series,+k<3?fmt:x=>x.toFixed(1)+"%"));
        }
        root.append(block("Voting and writing by term",Explore.select("Show",measure,"4",draw),chart));draw("4");
        const headers=["Cases with votes","Writer","Majority / plurality","Dissent","Concurrence","Other / mixed"];
        const stats=(series,issue)=>table([issue?"Issue":"Term",...headers],series.map(([k,...r])=>[a(issue?issueNames[k]:k,"index.html?justice="+j.id+"&"+(issue?"issue":"term")+"="+k),...r]));
        root.append(sub("Shares use cases with a vote. Writer credits are counted independently. Each case counts once per subject. Other includes conflicting codes."),
            block("Voting by issue",stats(issues,true)),folds("Term totals",stats(t,false)),tools(btn("Export career",()=>Atlas.csv("career-"+j.id,[["Group","Period or subject",...headers],
                ...t.map(r=>["Term",...r]),...issues.map(([k,...r])=>["Subject",issueNames[k],...r])]))),
            block("Recent cases as recorded writer",listing(written),a("Browse writer credits","index.html?writer="+j.id)));
    }
    function pairCounts(rows){
        const result=new Map(),groups=new Map();
        for(const c of rows){
            const seen=new Map(),coalitions=new Set();
            for(const g of c.groups){
                const voters=g[5].filter(v=>[1,2].includes(v%10)).map(v=>[cid(Math.floor(v/10)),v%10]).sort(([x],[y])=>+x-y);
                for(let i=0;i<voters.length;i++){
                    const [x,v]=voters[i];
                    for(let k=i+1;k<voters.length;k++){
                        const [y,w]=voters[k],key=x+"/"+y;
                        seen.set(key,(seen.get(key)||0)|(v===w?1:2));
                    }
                }
                const split=g[4]?.split("-").map(Number),major=voters.filter(v=>v[1]===1).map(v=>v[0]);
                coalitions.add(split&&split[0]>split[1]&&split[1]>0&&major.length===split[0]&&voters.length===split[0]+split[1]?major.join("/"):"");
            }
            if(coalitions.size===1&&![...coalitions].includes("")){
                const key=[...coalitions][0];if(!groups.has(key))groups.set(key,[]);groups.get(key).push(c);
            }
            for(const [key,code] of seen)if(code!==3){
                if(!result.has(key))result.set(key,[...key.split("/"),0,0]);
                const record=result.get(key);record[3]++;if(code===1)record[2]++;
            }
        }
        return {pairs:[...result.values()],groups:[...groups].sort((x,y)=>y[1].length-x[1].length)};
    }
    function votes({cases,terms}){
        const term=query.get("term")||"",rows=term?cases.filter(c=>c.term===term):cases;
        const {pairs,groups}=pairCounts(rows);
        const ids=new Set(pairs.flatMap(r=>r.slice(0,2)));
        const j=people.get([query.get("id"),"111",...ids].find(id=>ids.has(id)));
        root.append(tools(choose("Term",[["","All terms"],...terms.map(t=>[t,t])],"term",""),
            a("Agreement matrix","explore.html?view=matrix"+(term?"&term="+term:""))));
        if(!j){root.append(sub("No comparable voting pairs for this term."));return;}
        const min=Number(query.get("min")||(term?1:50));
        root.append(tools(choose("Justice",names.filter(([id])=>ids.has(id)),"id",j.id),
            choose("Minimum shared cases",[1,10,50,100,500].map(v=>[v,v]),"min",min)));
        const compare=(x,y)=>"history.html?compare=votes&a="+x+"&b="+y+(term?"&during="+term:"");
        const list=pairs.filter(r=>r[3]>=min);
        const peers=list.filter(([x,y])=>x===j.id||y===j.id).map(([x,y,num,total])=>[x===j.id?y:x,num,total]);
        const rank=(opposed)=>bars(sorted(peers.map(([id,num,total])=>[people.get(id).label,opposed?total-num:num,compare(j.id,id)])).slice(0,8));
        root.append(sub("Only majority or plurality (1) and dissent (2) on the same record are comparable. Conflicting pair results are excluded. Alignment measures votes, not reasoning."),
            pair(block("Most votes together",rank(false)),block("Most votes apart",rank(true))));
        const rate=([,,num,total])=>num/total;
        list.sort((x,y)=>rate(y)-rate(x)||y[3]-x[3]);
        root.append(network(j,peers,compare));
        const links=peers.sort((x,y)=>y[2]-x[2]).map(([id,num,total])=>[a(people.get(id).label,url("votes",{id,term,min})),num,total-num,total,a(pct(num,total),compare(j.id,id))]);
        root.append(block("Connections to "+j.label,sub("Select a justice to center the list on them. Select a percentage to inspect the cases."),
            table(["Justice","Together","Apart","Shared","Agreement"],links)));
        const extremes=rows=>table(["Pair","Aligned","Shared","Agreement"],rows.map(([x,y,num,total])=>[a(people.get(x).label+" / "+people.get(y).label,compare(x,y)),num,total,pct(num,total)]));
        if(list.length)root.append(pair(block("Highest agreement",extremes(list.slice(0,5))),block("Lowest agreement",extremes(list.slice(-5).reverse()))),
            btn("Export all pairs",()=>Atlas.csv("pairs",[["Justice","Partner","Aligned","Shared","Term"],...list.map(([x,y,u,v])=>[people.get(x).label,people.get(y).label,u,v,term||"All"])])));
        else root.append(sub("No pairs meet this minimum. Lower the threshold."));
        root.append(block("Recurring majorities",sub("Across the selected period, these divided cases have complete majority and dissent codes matching the tally, with the same majority across records. The pair threshold does not apply."),
            ...groups.slice(0,12).map(([key,set])=>folds(fmt(set.length)+" · "+key.split("/").map(id=>people.get(id).label).join(", "),listing(set,10),
                btn("Export cases",()=>Atlas.csv("coalition",[["Case","Title"],...set.map(c=>[c.id,c.name])]))))));
    }
    function termRows(cases){
        const groups=new Map();
        for(const c of cases){if(!groups.has(c.term))groups.set(c.term,[]);groups.get(c.term).push(c);}
        return [...groups].sort(([x],[y])=>x.localeCompare(y)).map(([term,set])=>{
            const d=breakdown(set),known=d.zero+d.divided;
            return [term,set.length,d.zero,d.divided,d.close,d.gaps.length?d.gaps.reduce((x,y)=>x+y,0)/d.gaps.length:null,
                known?d.zero*100/known:null,known?d.divided*100/known:null,set.length-known,d.gaps.length];
        });
    }
    const metrics=["Term","Cases","No recorded minority","Divided","5–4","Mean days from argument","No minority (%)","Divided (%)","Unclear or mixed","Usable intervals"];
    function trends({cases}){
        const issue=query.get("issue"),era=query.get("era"),grouped=[];
        for(const c of cases){
            const groups=c.groups.filter(g=>(!issue||g[1]===issue)&&(!era||g[0]===era));
            if(groups.length)grouped.push({...c,groups});
        }
        const rows=termRows(grouped),k=+query.get("measure")||1;
        root.append(tools(choose("Subject",[["","All subjects"],...issueNames.slice(1).map((v,i)=>[i+1,v])],"issue",""),
            choose("Era",[["","All eras"],...unique(cases.map(c=>c.groups[0][0])).map(v=>[v,v+" Court"])],"era",""),
            choose("Measure",metrics.slice(1).map((v,i)=>[i+1,v]),"measure","1")));
        const points=rows.filter(r=>r[k]!=null);
        if(!points.length){root.append(sub("No observations. Try a different subject or period."));return;}
        const chart=n("div","","l-trend"),max=Math.max(1,...points.map(r=>r[k]));
        const value=num=>Number.isInteger(num)?fmt(num):num.toFixed(1);
        for(const r of rows){
            const el=a("","index.html?term="+r[0]+(issue?"&issue="+issue:"")+(era?"&court="+era:""));
            el.title=r[0]+" · "+metrics[k]+" · "+(r[k]==null?"Unavailable":value(r[k]));el.setAttribute("aria-label",el.title);
            const ink=n("span");ink.style.height=(100*(r[k]||0)/max)+"%";el.append(ink);chart.append(el);
        }
        const peak=points.reduce((x,y)=>y[k]>x[k]?y:x);
        root.append(block(metrics[k],counts([["Cases",grouped.length],["Terms",rows.length],["Peak term",peak[0],byTerm(peak[0])],["Peak value",value(peak[k])]]),
            chart,full("div","l-axis",n("span",rows[0][0]),n("span","Court term"),n("span",rows.at(-1)[0])),
            sub("One bar per represented term. Select a bar for cases in the term. Rates exclude mixed or unclear results. Mean intervals require a single recorded argument date on or before decision. Missing values appear as dashes below."),
            tools(btn("Export trends",()=>Atlas.csv("trends",[metrics,...rows]))),
            table(metrics,[...rows].reverse().map(([t,...r])=>[a(t,byTerm(t)),...r.map(x=>x==null?"—":value(x))]))));
    }
    function records({cases}){
        const rows=termRows(cases);
        const top=k=>bars(sorted(rows.map(r=>[r[0],r[k],byTerm(r[0])])).slice(0,8));
        const rank=sorted(all.map(j=>[j.label,j.days,ju(j.id)]));
        const intervals=[];
        for(const c of cases){
            const dates=unique(c.groups.map(g=>g[11]).filter(Boolean));
            if(dates.length===1&&dates[0]<=c.date)intervals.push([c.name||c.id,day(c.date)-day(dates[0]),cu(c.id)]);
        }
        const spans=[];
        for(let i=0;i<changes.length-1;i++){
            const d=changes[i],set=roster(d),key=set.map(s=>s.id+s.role).join("/");
            if(!key)continue;
            if(spans.at(-1)?.key===key)spans.at(-1).end=changes[i+1];
            else spans.push({start:d,end:changes[i+1],key});
        }
        const lengths=sorted(spans.map(s=>[iso(s.start)+" – "+iso(s.end-1),s.end-s.start,"history.html?date="+iso(s.start)]));
        root.append(sub("Rankings use case counts and recorded service. No minority votes does not imply full participation. Ties at a cutoff may be omitted."),
            tools(a("Opinion, dissent and concurrence rankings","explore.html?view=stats"),a("Highest and lowest agreement",url("votes")),a("Appointment gaps",url("bench"))),
            pair(block("Longest service",bars(rank.slice(0,8),years)),block("Shortest service",bars(rank.slice(-8).reverse(),years))),
            pair(block("Tenure distribution",bars(Array.from({length:9},(_,i)=>[(i*5)+(i===8?"+ years":" to under "+(i*5+5)+" years"),all.filter(j=>Math.floor(j.days/365.2425/5)===i).length]))),
                block("Most appointments",bars(sorted(presidents.map(p=>[p.name,p.seats.length,pu(p)])).slice(0,9)))),
            pair(block("Busiest terms",top(1)),block("Most 5–4 cases",top(4))),
            pair(block("Most divided decisions",top(3)),block("Most with no minority",top(2))),
            pair(block("Longest unchanged rosters · days",bars(lengths.slice(0,8))),block("Argument to decision · days",bars(sorted(intervals).slice(0,8)))),
            sub("Service uses elapsed days across appointments. Rosters count calendar days, including the end date unless a successor takes office that day. Intervals use one distinct known argument date per case. Dates marked † in the roster are uncertain."));
    }
// Tile positions are a schematic layout. Counts use only explicit catalog labels.
    function geography(states,groups,facets,route,mode){
        const tiles=[
            "AK -- -- -- -- -- -- -- -- -- -- ME",
            "-- WA ID MT ND MN WI MI -- VT NH --",
            "-- OR NV WY SD IA IL IN OH PA NY MA",
            "-- CA UT CO NE MO KY WV VA MD NJ CT",
            "-- -- AZ NM KS AR TN NC SC DC DE RI",
            "HI -- -- -- OK LA MS AL GA -- -- --",
            "-- -- -- -- TX -- -- -- -- FL -- --"
        ];
        const names="Alabama Alaska Arizona Arkansas California Colorado Connecticut Delaware Florida Georgia Hawaii Idaho Illinois Indiana Iowa Kansas Kentucky Louisiana Maine Maryland Massachusetts Michigan Minnesota Mississippi Missouri Montana Nebraska Nevada New_Hampshire New_Jersey New_Mexico New_York North_Carolina North_Dakota Ohio Oklahoma Oregon Pennsylvania Rhode_Island South_Carolina South_Dakota Tennessee Texas Utah Vermont Virginia Washington West_Virginia Wisconsin Wyoming District_of_Columbia".split(" ").map(s=>s.replaceAll("_"," "));
        const codes="AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split(" ");
        const map=n("div","","l-map"),detail=n("div"),options=tools();
        const appointments=state=>seats.filter(s=>s.state===(state==="District of Columbia"?"Washington, D.C.":state));
        const method=Explore.select("Map measure",[["cases",mode===9?"Originating cases":"Cases under review"],["seats","Appointments"]],"cases",draw);
        const match=key=>facets.courts[key].split(" · ")[1]?.replace(/^(Northern|Southern|Eastern|Western|Middle|Central) District of /,"");
        function draw(kind){
            const count=state=>kind==="cases"?states.get(state)?.size||0:appointments(state).length;
            const maximum=Math.max(1,...names.map(count));
            map.replaceChildren();
            const buttons=[];
            for(const code of tiles.join(" ").split(" ")){
                if(code==="--"){map.append(n("span"));continue;}
                const state=names[codes.indexOf(code)],num=count(state);
                const tile=btn(code,()=>{
                    buttons.forEach(el=>el.setAttribute("aria-pressed",String(el===tile)));
                    const items=kind==="cases"?[...groups].filter(([key])=>match(key)===state).map(([key,r])=>Explore.row(facets.courts[key],route(key),fmt(r[0])+" cases")):
                        appointments(state).map(s=>Explore.row(people.get(s.id).label,ju(s.id),s.start+" · "+s.p.name));
                    detail.replaceChildren(n("h3",state+" · "+fmt(num)+(kind==="cases"?" cases":" appointments")),
                        ...(items.length?items:[sub("No explicit match in the exported records.")]));
                },"l-tile");
                tile.style.setProperty("--weight",Math.sqrt(num/maximum).toFixed(3));
                if(num/maximum>.34)tile.classList.add("dense");
                tile.title=state+" · "+fmt(num);tile.setAttribute("aria-label",tile.title);buttons.push(tile);map.append(tile);
            }
            buttons.find(b=>b.textContent==="TN").click();
        }
        draw("cases");
        return block("Explore by state",method,sub("Select a tile for details. Darker shading means more records. A state must be named in the court label. Unspecified state courts, territories and multi-state circuits remain in the table below."),
            full("div","l-map-layout",map,detail));
    }
    function network(j,peers,compare){
        const field=n("div","","l-web");
        const top=peers.slice().sort((x,y)=>y[2]-x[2]).slice(0,8);
        if(!top.length)return field;
        const center=a("",ju(j.id));center.append(justicePortrait(j.id,j.name),n("small",j.roster.split(",")[0]));
        field.append(center);
        for(const [i,[id,num,total]] of top.entries()){
            const peer=people.get(id),angle=2*Math.PI*i/top.length-Math.PI/2;
            const spoke=n("span","","l-spoke");spoke.style.transform="rotate("+angle+"rad)";
            spoke.style.height=(1+5*num/total)+"px";field.append(spoke);
            const link=a("",compare(j.id,id));link.title=peer.label+" · "+num+" of "+total+" aligned";
            link.setAttribute("aria-label",link.title);
            link.style.left=(50+39*Math.cos(angle))+"%";link.style.top=(50+39*Math.sin(angle))+"%";
            link.append(n("small",peer.roster.split(",")[0]),n("b",pct(num,total)));field.append(link);
        }
        return block("Voting network",sub("Up to eight colleagues with the most comparable cases. Thicker lines show higher agreement. Select a name to inspect the shared votes."),field);
    }

    function places({cases,facets}){
        const mode=query.get("court")==="origin"?9:10,key=mode===9?"origin":"reviewed";
        const groups=new Map(),states=new Map();
        for(const c of cases){
            const courts=unique(c.groups.map(g=>g[mode]).filter(v=>v!=null));
            for(const k of courts){
                if(!groups.has(k))groups.set(k,[0,0,0,0]);
                const stats=groups.get(k),codes=unique(c.groups.filter(g=>g[mode]===k).map(g=>g[2]));
                stats[0]++;
                if(codes.length===1&&codes[0]==="2")stats[1]++;
                else if(codes.length===1&&["3","4"].includes(codes[0]))stats[2]++;
                else stats[3]++;
            }
            for(const state of unique(courts.map(k=>facets.courts[k].split(" · ")[1]?.replace(/^(Northern|Southern|Eastern|Western|Middle|Central) District of /,"")).filter(Boolean))){
                if(!states.has(state))states.set(state,new Set());states.get(state).add(c.id);
            }
        }
        const data=[...groups].sort((x,y)=>y[1][0]-x[1][0]),route=k=>"index.html?"+key+"="+encodeURIComponent(facets.courts[k]);
        root.append(choose("Court field",[["reviewed","Court under review"],["origin","Originating court"]],"court","reviewed"),
            sub("Source labels can identify a state, territory, judicial circuit or only a court type. Atlas leaves unspecified locations unassigned. Each case counts once per label."),
            geography(states,groups,facets,route,mode),
            pair(block("Named jurisdictions",bars(sorted([...states].map(([state,set])=>[state,set.size])).slice(0,14))),
                block("Appointments by location",bars(tally(seats.map(s=>s.state)).slice(0,14).map(([state,num])=>[state,num,"justices.html?state="+encodeURIComponent(state)])))),
            block("Court outcomes",sub("Percentages use all cases per court. Affirmed uses SCDB code 2. Reversed includes codes 3 and 4. Other includes mixed, vacated, uncertain and missing outcomes. The origin court may differ from the court under review."),
                btn("Export court totals",()=>Atlas.csv("courts",[["Court","Cases","Affirmed","Reversed","Other"],...data.map(([k,r])=>[facets.courts[k],...r])])),
                table(["Court","Cases","Affirmed","Reversed","Other"],data.map(([k,[total,yes,no,other]])=>[a(facets.courts[k],route(k)),total,yes+" · "+pct(yes,total),no+" · "+pct(no,total),other]))));
    }
    return {bench,career,votes,trends,records,places};
})();
