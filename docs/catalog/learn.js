"use strict";
const Learn=(()=>{
    const {node:n,link:a,button:btn,people,seats,day,today,read,write,fmt,caseURL:cu,justiceURL:ju,presidentURL:pu}=Atlas;
    const {full,block,sub,row,pair,tools,counts,select,issueNames,outcome,pct,unique}=Explore;
    const query=new URLSearchParams(location.search);
    const labels={today:"Learn",practice:"Practice",progress:"My progress",bench:"Court in motion",career:"Justice careers",
        votes:"Voting connections",trends:"Case trends",records:"Records",places:"Geography",opinions:"Opinions & citations"};
    const view=Object.hasOwn(labels,query.get("view"))?query.get("view"):"today";
    const url=(v,opts={})=>"learn.html?"+new URLSearchParams({view:v,...opts});
    const iso=d=>new Date(d*86400000).toISOString().slice(0,10);
    const nav=tools(...Object.entries(labels).map(([k,title])=>{
        const el=a(title,url(k));if(view===k)el.setAttribute("aria-current","page");return el;
    }));
    const jump=select("Section",Object.entries(labels),view,k=>location.href=url(k));
    jump.className="l-jump";
    const root=n("div","","container-xl v-body learn");
    document.title=labels[view]+" · SCOTUS Atlas";
    document.getElementById("content").replaceChildren(full("div","v-head",full("div","container-xl",nav,jump,n("h1",labels[view]))),root);
    const all=[...people.values()].sort((x,y)=>x.roster.localeCompare(y.roster));
    function table(headers,rows) {
        const t=n("table","","v-table"),body=n("tbody");
        t.append(full("thead","",full("tr","",...headers.map(h=>n("th",h)))),body);
        for(const r of rows)body.append(full("tr","",...r.map((x,i)=>full(i?"td":"th","",x??"—"))));
        const wrap=full("div","v-scroll",t);wrap.tabIndex=0;return wrap;
    }
    function choose(label,items,key,initial,reset=[]){
        return select(label,items,query.get(key)??initial,value=>{
            const p=new URLSearchParams(query);
            for(const name of reset)p.delete(name);
            if(value)p.set(key,value);else p.delete(key);
            location.search="?"+p;
        });
    }
    const label=c=>c.name||c.id;
    const pick=list=>list[Math.floor(Math.random()*list.length)];
    function shuffle(arr){
        const copy=arr.slice();
        for(let i=copy.length-1;i;i--){const k=Math.floor(Math.random()*(i+1));[copy[i],copy[k]]=[copy[k],copy[i]];}
        return copy;
    }
    function fact(c){
        const uniform=i=>{const v=unique(c.groups.map(g=>g[i]));return v.length===1?v[0]:null;};
        return {writer:people.get(Atlas.canonical(uniform(8)))?.label,issue:issueNames[uniform(1)],split:uniform(4),
            court:uniform(0),result:outcome[uniform(2)],year:c.date.slice(0,4)};
    }
    const topics={mix:"Mixed trivia",portrait:"Guess the justice",appointment:"Appointing presidents",bench:"Court composition",
        decision:"Predict the disposition",writer:"Opinion writers",case:"Case knowledge"};
    const caseKinds=["decision","writer","case"];
    function track(item){
        const saved=read("learning",[]);
        write("learning",[item,...saved].slice(0,2000));
    }
    function progress(){
        const log=read("learning"),quiz=log.filter(x=>!x.card),cards=log.filter(x=>x.card);
        root.append(counts([["Questions",quiz.length],["Accuracy",pct(quiz.filter(x=>x.right).length,quiz.length)],
            ["Cards reviewed",cards.length],["Days studied",unique(log.map(x=>x.day)).length]]),
            sub("The last 2,000 answers and card reviews stay in this browser. Flashcard self-ratings are separate from quiz scores."));
        if(log.length){
            root.append(block("Practice by topic",table(["Topic","Correct","Attempted","Accuracy"],Object.entries(topics).slice(1).map(([key,title])=>{
                const entries=quiz.filter(x=>x.kind===key),ok=entries.filter(x=>x.right).length;
                return [a(title,url("practice",{topic:key})),ok,entries.length,pct(ok,entries.length)];
            }))));
            const latest=new Map();
            for(const item of log)if(!latest.has(item.key))latest.set(item.key,item);
            const review=[...latest.values()].filter(x=>!x.right);
            if(review.length)root.append(block("Review again",...review.slice(0,20).map(x=>row(x.prompt,x.source,x.answer+" · "+x.day))));
            root.append(tools(btn("Export progress",()=>Atlas.csv("study-progress",[["Day","Topic","Activity","Prompt","Answer","Correct or known","Record"],
                ...log.map(x=>[x.day,topics[x.kind],x.card?"Flashcard":"Quiz",x.prompt,x.answer,x.right,x.source])])),
                btn("Clear progress",()=>{if(confirm("Erase practice history on this browser?")&&write("learning",[]))location.reload();})));
        }
        root.append(a("Start practicing →",url("practice")));
        const reflections=read("reflections");
        if(reflections.length)root.append(block("You be the justice",sub("Your choices are recorded separately from quiz scores."),
            ...reflections.map(r=>row(r.title,r.url,r.day+" · Your answer: "+r.answer)),
            btn("Clear reflections",()=>{if(confirm("Clear your case choices?")&&write("reflections",[]))location.reload();})));
    }
    function daily({cases}){
        const index=day(today),c=cases[index%cases.length],j=all[index%all.length],s=j.seats[0],f=fact(c);
        const feature=block("Case of the day",row(label(c),cu(c.id),[c.cites[0],c.date,f.court&&f.court+" Court"].filter(Boolean).join(" · ")),
            sub([f.issue,f.split&&"Vote "+f.split,f.writer&&"Recorded writer: "+f.writer].filter(Boolean).join(" · ")),
            tools(a("Test yourself",url("practice",{case:c.id})),a("Open case",cu(c.id))));
        const person=block("Justice of the day",full("div","l-person",justicePortrait(j.id,j.name),
            full("div","",row(j.label,ju(j.id),s.role+" · "+s.start),a("Appointed by "+s.p.name,pu(s.p)))),
            tools(a("Explore this career",url("career",{id:j.id})),a("Voting connections",url("votes",{id:j.id}))));
        root.append(n("p",today+" · Daily selections rotate on Eastern time","v-kicker"),pair(feature,person));
        const lessons=block("Practice with the archive",row("Start a mixed quiz →",url("practice"),"Choose 5, 10 or 20 questions and check each answer against its record."),
            ...Object.entries(topics).slice(1).map(([key,title])=>row(title,url("practice",{topic:key}))));
        const study=block("Study at your own pace",row("Review flashcards",url("practice",{mode:"cards"})),
            row("Study saved cases",url("practice",{mode:"cards",saved:1}),"Use Save & annotate on case pages to build a collection."),
            row("Build a set from search results","index.html?browse=1&advanced=1","Filter the catalog and choose Study results."),
            row("Review your progress",url("progress")),row("Read a chain of decisions",url("opinions"),"Follow source pages and compare earlier decisions."));
        root.append(pair(lessons,study),block("You be the justice",sub("Consider a question from the existing case guides, choose an answer and compare it with the decision."),
            row("Riley v. California","cases/riley-v-california.html?decide=1","Cell phone searches after arrest"),
            row("Carpenter v. United States","cases/carpenter-v-united-states.html?decide=1","Cell-site location records")),
            block("Explore a question",
            row("How did membership change?",url("bench"),"Move through the years and inspect succession gaps."),
            row("Which justices most often voted together?",url("votes"),"See shared votes and recurring groups."),
            row("How did the docket change over time?",url("trends"),"Compare terms, subjects and voting splits."),
            row("Where did cases come from?",url("places"),"Explore the recorded courts and appointment locations.")));
    }
    function practice({cases,terms}){
        const single=query.get("case"),saved=query.has("saved"),results=query.has("results");
        const folders=unique(read("saved").map(s=>s.folder));
        const folder=query.get("folder")||"";
        const ids=new Set(results?read("study-results"):read("saved").filter(s=>!folder||s.folder===folder)
            .map(s=>new URL(s.url,location.href)).filter(u=>/\/(index\.html)?$/.test(u.pathname)).map(u=>u.searchParams.get("case")));
        const limited=!!single||saved||results||query.has("term")||query.has("issue");
        const pool=cases.filter(c=>(!single||single===c.id)&&(!(saved||results)||ids.has(c.id))&&
            (!query.has("term")||c.term===query.get("term"))&&(!query.has("issue")||c.groups.some(g=>g[1]===query.get("issue"))));
        const opts=Object.entries(topics).filter(([k])=>!limited||k==="mix"||caseKinds.includes(k));
        const topic=opts.some(([k])=>k===query.get("topic"))?query.get("topic"):"mix";
        const cards=query.get("mode")==="cards",limit=[5,10,20].includes(+query.get("size"))?+query.get("size"):5;
        const settings=tools(choose("Activity",[["quiz","Practice exam"],["cards","Flashcards"]],"mode","quiz"),
            choose("Topic",opts,"topic",topic),choose("Questions",[5,10,20].map(x=>[x,x]),"size",limit));
        if(saved)settings.append(choose("Collection",[["","All saved cases"],...folders.map(f=>[f,f])],"folder",""));
        if(!single)settings.append(choose("Case term",[["","Any term"],...terms.map(t=>[t,t])],"term","",["topic"]),
            choose("Case subject",[["","All subjects"],...issueNames.slice(1).map((v,i)=>[i+1,v])],"issue","",["topic"]));
        const menu=full("details","l-options",n("summary",(cards?"Flashcards":"Practice exam")+" · "+topics[topic]+" · Settings"),settings);
        menu.open=!matchMedia("(max-width:680px)").matches;
        root.append(menu,tools(a("All topics",url("practice")),a("My progress",url("progress"))));
        if(limited)root.append(sub(fmt(pool.length)+" matching cases. Filters limit questions to case records."));
        if(!pool.length){root.append(sub("No matching cases. Save a case or choose a broader set."),a("Browse cases","index.html?browse=1"));return;}
        const questions=[],used=new Set();
        function add(kind,key,prompt,answer,others,source,note,portrait){
            if(!answer||used.has(key))return;
            const choices=shuffle(unique(others.filter(x=>x&&x!==answer))).slice(0,3);
            if(choices.length<2)return;
            questions.push({kind,key,prompt,answer,choices:shuffle([...choices,answer]),source,note,portrait});used.add(key);
        }
        const peopleNames=all.map(j=>j.label),eras=seats.filter(s=>s.chief).map(s=>s.roster.split(",")[0]);
        const splits=unique(cases.flatMap(c=>c.groups.map(g=>g[4])).filter(Boolean));
        const deck=shuffle(pool);
        function ask(kind,c){
            const j=pick(all),s=pick(j.seats),name=j.label;
            if(kind==="portrait")return add(kind,"face"+j.id,"Who is shown in this portrait?",name,peopleNames,ju(j.id),s.role+" · "+s.start,j);
            if(kind==="appointment")return add(kind,"oath"+j.id+s.start,"Who appointed "+name+" as "+s.role+" for the oath on "+s.start+"?",s.p.name,presidents.map(p=>p.name),ju(j.id),s.role+" · "+s.state);
            if(kind==="bench"){
                const d=day(c.date),here=all.filter(x=>x.seats.some(t=>t.from<d&&t.to>d)),away=all.filter(x=>x.seats.every(t=>t.from>d||t.to<d));
                if(!here.length)return;
                const x=pick(here);
                return add(kind,"bench"+c.date,"Who served on the Court on "+c.date+"?",x.label,away.map(y=>y.label),"history.html?date="+c.date,"Based on recorded service dates.");
            }
            const f=fact(c),title=label(c)+" ("+c.id+")",source=cu(c.id);
            const options=[
                ["year","In which year was this case decided?",f.year,[-5,-3,-1,1,3,5].map(v=>+f.year+v).filter(y=>y>=1791&&y<=+today.slice(0,4)).map(String)],
                ["split","What was the recorded vote split?",f.split,splits],
                ["era","Which Chief Justice era is recorded?",f.court,eras],
                ["issue","Which issue area does SCDB assign?",f.issue,issueNames.slice(1)],
                ["writer","Who is the recorded opinion or judgment writer?",f.writer,peopleNames],
                ["decision","Which disposition does SCDB record?",f.result,outcome.slice(1)]
            ];
            const allowed=options.filter(([key,,ans])=>ans&&!(key==="issue"&&query.has("issue"))&&
                (kind==="case"?!["decision","writer"].includes(key):kind===key)&&!used.has(c.id+key));
            if(!allowed.length)return;
            const [key,question,answer,choices]=pick(allowed);
            add(kind,c.id+key,question+" "+title,answer,choices,source,[c.date,c.cites[0],f.issue,f.split].filter(Boolean).join(" · "));
        }
        const kinds=opts.slice(1).map(([k])=>k);
        for(let i=0;i<Math.min(3000,Math.max(100,deck.length*8))&&questions.length<limit;i++){
            const kind=topic==="mix"?pick(kinds):topic;
            ask(kind,deck[i%deck.length]);
        }
        if(!questions.length){root.append(sub("No unambiguous answers for this selection. Try mixed trivia or a broader set."));return;}
        const stage=n("section","","l-stage");root.append(stage);
        let i=0,score=0;
        function draw(){
            const q=questions[i];
            if(!q){
                stage.replaceChildren(n("h2",score+" of "+i+(cards?" known":" correct")),sub("Session complete. Your review list is in My progress."),
                    tools(btn("Practice again",()=>location.reload()),a("Review answers",url("progress"))));return;
            }
            const bar=n("progress");bar.max=questions.length;bar.value=i;bar.setAttribute("aria-label","Session progress");
            const heading=n("h2",q.prompt);heading.tabIndex=-1;
            const actions=n("div","","l-answers"),feedback=n("div");feedback.setAttribute("aria-live","polite");
            stage.replaceChildren(n("p",topics[q.kind]+" · "+(i+1)+" of "+questions.length,"v-kicker"),bar,heading);
            if(q.portrait){
                const pic=justicePortrait(q.portrait.id,q.portrait.name);
                pic.firstChild.textContent="?";stage.append(pic);
                const clue=n("details");clue.append(n("summary","Use a text clue"),sub(q.note+" · Appointed by "+q.portrait.seats[0].p.name));stage.append(clue);
            }
            stage.append(actions,feedback);
            function finish(right){
                if(right)score++;
                track({day:today,key:q.key,kind:q.kind,prompt:q.prompt,answer:q.answer,source:q.source,right,card:cards});
                const next=btn(i+1===questions.length?"See score":"Next →",()=>{i++;draw();});
                actions.replaceChildren();
                feedback.replaceChildren(n("strong",(cards?right?"Known":"Review again":right?"Correct":"Incorrect")+" · "+q.answer),
                    sub(q.note),tools(a("Check the source record",q.source),next));
                const source=feedback.querySelector("a");source.target="_blank";source.rel="noopener";
                next.focus({preventScroll:true});
            }
            if(cards)actions.append(btn("Reveal answer",()=>{
                actions.replaceChildren(n("strong",q.answer),tools(btn("Review again",()=>finish(false)),btn("I knew it",()=>finish(true))));
            }));
            else for(const choice of q.choices)actions.append(btn(choice,()=>finish(choice===q.answer)));
            if(i)heading.focus();
        }
        draw();
        root.append(sub("Questions use recorded metadata. Disposition means the coded outcome, not a statement of the Court’s reasoning. Conflicting answers are skipped. Changing settings starts a new session."));
    }
    async function start(){
        try{
            if(view==="progress")return progress();
            root.append(sub("Loading the archive…"));
            const data=await Explore.load();root.replaceChildren();
            if(view==="today")return daily(data);
            if(view==="practice")return practice(data);
            if(view==="opinions")return await OpinionLibrary(data);
            Patterns[view](data);
        }catch(e){console.error(e);root.replaceChildren(sub("This view could not load. Refresh or check the published catalog files."));}
    }
    document.addEventListener("DOMContentLoaded",start);
    return {root,query,all,url,table,choose,iso,fact,label};
})();
