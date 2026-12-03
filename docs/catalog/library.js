"use strict";
async function OpinionLibrary({cases}){
    const {root,query,url,label}=Learn;
    const {full,block,sub,tools,row,unique,pair}=Explore;
    const {node:n,link:a,button:btn,json,caseURL:cu,fmt}=Atlas;
    const byId=new Map(cases.map(c=>[c.id,c]));
    const graph=await json("references").catch(()=>null);
    const links=Object.values(graph?.neighbors||{}).flat();
    const ids=unique(links.map(r=>r[0])).filter(id=>byId.has(id)).sort().reverse();
    const reader=(id,page=1,q="")=>"reader.html?"+new URLSearchParams({case:id,sheet:page,find:q});
    const trace=id=>url("opinions",{case:id});
    const focus=query.get("case");
    if(focus&&byId.has(focus)){
        const reviewed=reviewedLinks.filter(([x,y])=>x===focus||y===focus);
        const known=new Set(reviewed.map(([x,y])=>x+"/"+y));
        const auto=(graph?.neighbors?.[focus]||[]).filter(([x,y])=>!known.has(x+"/"+y));
        const history=block(label(byId.get(focus)),tools(a("Case record",cu(focus)),a("All indexed documents",url("opinions"))),
            sub("Reviewed descriptions include a source locator. Automated references may occur in a syllabus or separate opinion and do not establish legal treatment."));
        for(const [title,edges] of [["Reviewed connections",reviewed],["Possible citations",auto]]){
            const section=block(title+" · "+edges.length);
            for(const [x,y,note,cite] of edges){
                const other=x===focus?y:x;
                if(!byId.has(other))continue;
                const coded=typeof note==="number";
                section.append(row((x===focus?"Earlier record · ":"Citing record · ")+label(byId.get(other)),trace(other),
                    coded?cite+" · PDF page "+note:note+" · "+cite),
                    tools(a("View case",cu(other)),a("Check citing document",reader(x,coded?note:1))));
            }
            if(edges.length)history.append(section);
        }
        if(!reviewed.length&&!auto.length)history.append(sub("No connections in this partial index."));
        root.append(history);
    }
    const input=n("input","","form-control");input.type="search";input.required=true;input.maxLength=150;
    input.value=query.get("q")||"";input.placeholder="Search the text of published opinions";
    input.setAttribute("aria-label","Opinion text");
    const submit=n("button","Search","v-btn"),form=full("form","l-search",input,submit);
    const results=n("div");results.setAttribute("aria-live","polite");
    const search=block("Search opinion text",sub("Search a word or exact phrase on one PDF page, ignoring capitalization. Scans may have broken words or recognition errors. Confirm quotations against the PDF."),form,results);
    root.append(search);
    if(!graph||ids.length!==graph.documents)search.append(sub("Only documents with indexed references can be searched here. Other case records and PDFs remain available in Cases."));
    const status=sub(fmt(ids.length)+" documents available in the citation index.");search.append(status);
    async function run(){
        const q=input.value.trim();
        if(!q||submit.disabled)return;
        const needle=q.toLowerCase();submit.disabled=true;input.disabled=true;
        const params=new URLSearchParams(location.search);params.set("q",q);history.replaceState(null,"","?"+params);
        results.replaceChildren(sub("Searching published pages…"));
        const matches=[],failed=[];
        for(let start=0;start<ids.length;start+=3){
            const entries=await Promise.all(ids.slice(start,start+3).map(async id=>{
                try{
                    const [doc,term]=await Promise.all([json("opinions/"+id),json(id.slice(0,4))]);
                    const record=readerDocument(term.cases[id]);
                    if(doc.case!==id||!record||doc.source!==record.pdf||!doc.pages.length)throw Error("Unlinked document");
                    return doc.pages.flatMap((page,i)=>{
                        const pos=page.toLowerCase().indexOf(needle);
                        if(pos<0)return [];
                        return [[id,i+1,page.slice(Math.max(0,pos-65),pos+q.length+95).trim()]];
                    });
                }catch{failed.push(id);return [];}
            }));
            matches.push(...entries.flat());
        }
        status.textContent=(ids.length-failed.length)+" of "+ids.length+" documents searched."+(failed.length?" Unavailable: "+failed.join(", "):"");
        results.replaceChildren(n("h3",fmt(matches.length)+" matching pages"));
        let shown=0;
        const more=btn("Show more pages",show);
        function show(){
            more.remove();
            for(const [id,page,snippet] of matches.slice(shown,shown+15)){
                const el=row(label(byId.get(id))+" · PDF page "+page,reader(id,page,q));
                const text=n("small"),pos=snippet.toLowerCase().indexOf(needle);
                if(pos<0)text.textContent=snippet;
                else text.append(snippet.slice(0,pos),n("mark",snippet.slice(pos,pos+q.length)),snippet.slice(pos+q.length));
                el.append(text);results.append(el);
            }
            shown+=15;if(shown<matches.length)results.append(more);
        }
        show();submit.disabled=false;input.disabled=false;
    }
    form.onsubmit=e=>{e.preventDefault();run();};
    if(input.value)await run();
    const docs=block("Published texts");
    for(const id of ids){
        const c=byId.get(id);
        docs.append(row(label(c),reader(id),[c.date,c.cites[0]].filter(Boolean).join(" · ")),a("Trace citations →",trace(id)));
    }
    const guide=block("Follow a line of cases",sub("Read each decision, then use the reviewed locators to see which parts of earlier cases the Court discussed."));
    for(const [title,path] of [["School segregation",["1895-271","1949-084","1953-069","1954-085"]],
        ["Privacy and technology",["1967-043","1975-081","1978-134","2013-065","2017-021"]],
        ["Liberty and marriage",["1966-119","1985-144","2002-083","2014-070"]]]){
        const group=full("details","v-fold",n("summary",title));
        for(const id of path){
            const c=byId.get(id);if(!c)continue;
            group.append(row(c.date+" · "+label(c),cu(id)),a("Explore connections",trace(id)));
        }
        guide.append(group);
    }
    root.append(pair(docs,guide));
}
