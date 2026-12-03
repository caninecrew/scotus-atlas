"use strict";
const Atlas = (() => {
    const base = document.querySelector(".brand").getAttribute("href").startsWith("../") ? "../" : "";
    const node = (tag, text="", cls="") => {
        const n=document.createElement(tag); n.textContent=text; n.className=cls; return n;
    };
    function link(text,href,cls="") {
        const a=node("a",text,cls); a.href=base+href; return a;
    }
    function button(label,fn,cls="v-btn") {
        const b=node("button",label,cls);b.type="button";b.onclick=fn;return b;
    }
    const fmt=n=>n.toLocaleString("en-US");
    const norm=s=>String(s||"").normalize("NFKD").replace(/\p{M}/gu,"").toLowerCase().replace(/[.'’]/g,"").replace(/[^\p{L}\p{N}]+/gu," ").trim();
    const canonical=x=>String(x)==="75"?"63":String(x);
    const people=new Map(), seats=[];
    const today=new Intl.DateTimeFormat("sv-SE",{timeZone:"America/New_York"}).format(new Date());
    const day=date=>Date.parse(date+"T00:00:00Z")/86400000;
    const dayOf=s=>s==="present"?day(today):Date.parse(s.replace(/\s*†\s*$/,"")+" UTC")/86400000;
    const presidentURL=p=>"history.html?president="+parseInt(p.number,10);
    const justiceURL=id=>"justices.html?id="+canonical(id);
    const caseURL=id=>"index.html?case="+encodeURIComponent(id);
    for(const p of presidents) for(const [name,role,start,end,roster,code,state] of p.seats) {
        const id=canonical(code);
        if(!people.has(id)) people.set(id,{name,id,roster,seats:[]});
        const s={p,id,code,name,role,start,end,state,roster,from:dayOf(start),to:dayOf(end),chief:role==="Chief Justice"};
        seats.push(s);people.get(id).seats.push(s);
    }
    seats.sort((a,b)=>a.from-b.from);
    for(const j of people.values()) {
        j.seats.sort((a,b)=>a.from-b.from);
        j.days=j.seats.reduce((sum,s)=>sum+s.to-s.from,0);
        j.label=j.name+(["45","91"].includes(j.id)?" ("+j.seats[0].start.slice(-4)+")":"");
    }
    const cache=new Map();
    function json(file) {
        if(!cache.has(file))cache.set(file,fetch(base+"catalog/data/"+file+".json?v=4").then(r=>{
            if(!r.ok)throw Error(file);return r.json();
        }));
        return cache.get(file);
    }
    function csv(name,rows) {
        const cell=value=>{
            let s=String(value??"");
            if(/^\s*[=+@-]/.test(s))s="'"+s;
            return '"'+s.replaceAll('"','""')+'"';
        };
        const data=rows.map(r=>r.map(cell).join(",")).join("\r\n");
        const a=node("a");a.download=name+".csv";
        a.href=URL.createObjectURL(new Blob(["\uFEFF",data],{type:"text/csv;charset=utf-8"}));
        a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
    }
    function read(key,def=[]) {
        try{return JSON.parse(localStorage.getItem("atlas2-"+key))??def;}catch{return def;}
    }
    function write(key,value,quiet=false) {
        try{localStorage.setItem("atlas2-"+key,JSON.stringify(value));return true;}
        catch{if(!quiet)window.alert("Browser storage is unavailable. Export your notes before leaving.");return false;}
    }
    function modal(label) {
        const dlg=node("dialog","","v-dialog"),head=node("div","","v-tools");
        dlg.setAttribute("aria-label",label);
        head.append(node("h2",label),button("Close",()=>dlg.close()));
        dlg.append(head);document.body.append(dlg);dlg.onclose=()=>dlg.remove();
        dlg.showModal();return dlg;
    }
    function current() {return (location.pathname.split("/").pop()||"index.html")+location.search;}
    function save(title,url=current(),quote="") {
        const dlg=modal("Save to research"), saved=read("saved"), prior=saved.find(s=>s.url===url);
        const fields=[["Title",prior?.title||title],["Collection",prior?.folder||"General"],["Research notes",[prior?.note,quote].filter(Boolean).join("\n\n")]];
        const inputs=fields.map(([label,value],i)=>{
            const wrap=node("label",label),f=node(i===2?"textarea":"input","","form-control");
            f.value=value;wrap.append(f);dlg.append(wrap);return f;
        });
        dlg.append(node("p","Saved in this browser on this site. Export your research to keep a separate copy."),button("Save",()=>{
            const [t,folder,note]=inputs.map(i=>i.value.trim());
            if(write("saved",[{title:t||title,folder:folder||"General",note,url},...read("saved").filter(x=>x.url!==url)]))dlg.close();
        }));
        inputs[2].focus();
    }
    function remember(title) {
        const url=current();
        write("recent",[{title,url},...read("recent").filter(r=>r.url!==url)].slice(0,20),true);
    }
    function actions(title,kind,id) {
        const bar=node("div","","v-tools");
        bar.append(button("Save & annotate",()=>save(title)),button("Print",()=>window.print()));
        if(kind)bar.append(link("Compare →","explore.html?view=compare&kind="+kind+"&a="+encodeURIComponent(id)));
        remember(title);return bar;
    }
    function searchField(input,box) {
        let index=null;
        input.oninput=async()=>{
            const words=norm(input.value).split(" ").filter(Boolean);
            box.replaceChildren();box.hidden=!words.length;
            if(!words.length)return;
            const matches=s=>words.every(w=>s.includes(w));
            const group=(label,items)=>{
                if(!items.length)return;
                box.append(node("strong",label),...items.slice(0,5).map(([name,url])=>link(name,url)));
            };
            group("Justices",[...people.values()].filter(j=>matches(norm(j.name+" "+j.roster))).map(j=>[j.label,justiceURL(j.id)]));
            group("Presidents",presidents.filter(p=>matches(norm(p.name))).map(p=>[p.name,presidentURL(p)]));
            group("Court history",seats.filter(s=>s.chief&&matches(norm(s.name+" court"))).map(s=>[s.name+" · Chief Justice","history.html?era="+people.get(s.id).roster.split(",")[0]]));
            const token=input.value;
            try {
                const rows=await json("index");
                if(input.value!==token)return;
                index??=rows.map(([id,name,date,docket,cites])=>[norm([id,name,date,docket,...cites].join(" ")),name||id,id]);
                group("Cases",index.filter(r=>matches(r[0])).slice(0,5).map(([,name,id])=>[name+" · "+id,caseURL(id)]));
                if(/^\d{4}$/.test(token)&&rows.some(r=>r[0].startsWith(token+"-")))box.append(link("Explore "+token+" term","history.html?term="+token));
            } catch {box.append(node("p","Could not load case suggestions."));}
            box.append(link("Search all cases for “"+token+"” →","index.html?q="+encodeURIComponent(token)));
        };
    }
    function searchBox() {
        const wrap=node("div","","v-search"),form=node("form"),input=node("input"),box=node("div","","v-results");
        input.type="search";input.name="q";input.placeholder="Case, citation, justice or president";input.setAttribute("aria-label","Search Atlas");
        form.action=base+"index.html";const submit=node("button","Search");
        form.append(input,submit);box.hidden=true;wrap.append(form,box);searchField(input,box);
        input.onkeydown=e=>{if(e.key==="Escape"&&!box.hidden){e.preventDefault();box.hidden=true;}};
        return wrap;
    }
    const search=()=>{const dlg=modal("Search Atlas"),box=searchBox();dlg.append(box);box.querySelector("input").focus();};
    const nav=document.querySelector(".atlas-nav nav"),menu=node("details","","v-menu");
    const panel=node("div");
    menu.append(node("summary","Research"),panel);
    for(const [label,view] of [["Compare records","compare"],["Interactive timelines","timeline"],["Voting matrix","matrix"],["My research","saved"],["Coverage & methods","sources"],["About Atlas","about"]])
        panel.append(link(label,"explore.html?view="+view));
    const theme=button("Dark mode",()=>{apply(document.documentElement.dataset.theme!=="dark");write("dark",document.documentElement.dataset.theme==="dark");});
    function apply(dark) {
        document.documentElement.dataset.theme=dark?"dark":"light";
        document.documentElement.dataset.bsTheme=dark?"dark":"light";
        theme.textContent=dark?"Light mode":"Dark mode";
    }
    apply(read("dark",false));
    const size=node("select","","form-select");size.setAttribute("aria-label","Text size");
    for(const n of [100,110,125,150])size.add(new Option("Text "+n+"%",n));
    size.value=read("size",100);
    size.onchange=()=>{document.documentElement.style.fontSize=size.value+"%";write("size",size.value);};
    document.documentElement.style.fontSize=size.value+"%";
    panel.append(theme,size);
    const searchBtn=button("Search",search,"v-find");searchBtn.title="Search Atlas ( / )";
    const learn=link("Learn","learn.html");
    if(location.pathname.endsWith("/learn.html"))learn.setAttribute("aria-current","page");
    nav.append(link("Statistics","explore.html?view=stats"),learn,menu,searchBtn);
    const stats=nav.querySelector('a[href$="view=stats"]');
    if(location.pathname.endsWith("/explore.html")&&["stats",null].includes(new URLSearchParams(location.search).get("view")))stats.setAttribute("aria-current","page");
    const toggle=button("Menu",()=>setNav(!nav.classList.contains("is-open")),"site-toggle");
    nav.id="site-navigation";
    toggle.setAttribute("aria-controls",nav.id);
    function setNav(open){
        nav.classList.toggle("is-open",open);
        toggle.setAttribute("aria-expanded",String(open));
        toggle.textContent=open?"Close menu":"Menu";
        if(!open)menu.open=false;
    }
    setNav(false);nav.before(toggle);
    const guide=document.querySelector(".opinion-card .prose");
    if(guide){
        const file=location.pathname.split("/").pop(),title=document.querySelector("h1").textContent;
        const id=file.startsWith("riley-")?"2013-065":"2017-021";
        const wrap=node("div","","guide-choice"),options=node("div","","v-tools");
        const answer=guide.querySelectorAll(":scope > h2")[1];
        const result=node("div");
        while(answer.nextSibling)result.append(answer.nextSibling);
        result.prepend(answer);guide.append(wrap,result);
        const studying=new URLSearchParams(location.search).has("decide");
        result.hidden=studying;
        const record=link("Full case record",caseURL(id));
        function decide(choice){
            const item={title,day:today,answer:choice,url:"cases/"+file};
            write("reflections",[item,...read("reflections").filter(r=>r.url!==item.url)]);
            wrap.replaceChildren(node("p","You chose “"+choice+"”. Compare your reasoning with the Court’s decision."),record,
                node("span"," · "),link("Study progress","learn.html?view=progress"));
            result.hidden=false;answer.tabIndex=-1;answer.focus();
        }
        if(studying){
            for(const label of ["Yes","No","It depends"])options.append(button(label,()=>decide(label)));
            wrap.append(node("p","How would you decide? Your choice stays in this browser and is ungraded."),options);
        }else{
            options.append(record,link("You be the justice","cases/"+file+"?decide=1"));
            wrap.append(options);
        }
    }
    document.addEventListener("keydown",e=>{
        if(e.key==="Escape"&&nav.classList.contains("is-open")&&!menu.open&&!document.querySelector("dialog[open]")){
            setNav(false);toggle.focus();
        }
    });
    document.addEventListener("click",e=>{
        if(!nav.contains(e.target)&&e.target!==toggle)setNav(false);
    });
    panel.prepend(link("Search opinions","learn.html?view=opinions"),link("Historical records","learn.html?view=records"));
    const foot=document.querySelector(".footer-inner");
    foot.firstElementChild.replaceWith(link("About Atlas","explore.html?view=about"));
    foot.append(link("Sources & coverage","explore.html?view=sources"),button("Back to top ↑",()=>window.scrollTo(0,0)));
    document.addEventListener("click",e=>{if(!menu.contains(e.target))menu.open=false;});
    document.addEventListener("keydown",e=>{
        if(e.key==="Escape")menu.open=false;
        if(e.key==="/"&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&!e.target.closest("input,textarea,select,dialog,[contenteditable]")){
            e.preventDefault();search();
        }
    });
    return {node,button,link,fmt,people,seats,day,dayOf,today,json,csv,read,write,save,remember,actions,canonical,presidentURL,justiceURL,caseURL,searchBox,norm};
})();
