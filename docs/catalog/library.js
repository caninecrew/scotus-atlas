"use strict";
async function OpinionLibrary({cases}){
    const {root,query,url,label}=Learn;
    const {full,block,sub,tools,row,unique,pair}=Explore;
    const {node:n,link:a,button:btn,json,caseURL:cu,fmt}=Atlas;
    const byId=new Map(cases.map(c=>[c.id,c]));
    const graph=await readDocumentIndex().catch(()=>null);
    const listed=graph?.ids||unique(Object.values(graph?.neighbors||{}).flat().map(edge=>edge[0]));
    const ids=listed.filter(id=>byId.has(id)).sort().reverse();
    const reader=(id,page=1,q="")=>"reader.html?"+new URLSearchParams({case:id,sheet:page,find:q});
    const trace=id=>url("opinions",{case:id});
    const focus=query.get("case");
    if(focus&&byId.has(focus)){
        const reviewed=reviewedLinks.filter(([x,y])=>x===focus||y===focus);
        const known=new Set(reviewed.map(([x,y])=>x+"/"+y));
        const auto=(await documentReferences(graph,focus,json)).filter(([x,y])=>!known.has(x+"/"+y));
        const history=block(label(byId.get(focus)),tools(a("Case record",cu(focus)),a("All indexed documents",url("opinions"))),
            sub(graph?.version===2?"Reported references identify citations on a specific PDF page. A reference can appear in a syllabus, a separate opinion, or other material.":"Reviewed descriptions include a source locator. Automated references may occur in a syllabus or separate opinion and do not establish legal treatment."));
        for(const [title,edges] of [["Reviewed connections",reviewed],[graph?.version===2?"References in reported documents":"Possible citations",auto]]){
            const section=block(title+" · "+edges.length);
            for(const [x,y,note,cite,method,witness,from,to] of edges){
                const other=x===focus?y:x;
                if(!byId.has(other))continue;
                const coded=typeof note==="number";
                const details=coded?cite+" · PDF page "+note+(graph?.version===2?
                    (method==="cap"?" · Corroborated by Harvard’s Caselaw Access Project":" · Name and citation in the report"):""):note+" · "+cite;
                const sources=tools(a("View case",cu(other)),a("Check citing document",reader(x,coded?note:1)));
                if(witness)sources.append(a("Harvard record "+from+" → "+to,witness));
                section.append(row((x===focus?"Earlier record · ":"Citing record · ")+label(byId.get(other)),trace(other),details),sources);
            }
            if(edges.length)history.append(section);
        }
        if(!reviewed.length&&!auto.length)history.append(sub("No connections in this partial index."));
        root.append(history);
    }
    const input=n("input","","form-control");input.type="search";input.required=true;input.maxLength=150;
    input.value=query.get("q")||"";input.placeholder="Search the text of published opinions";
    input.setAttribute("aria-label","Opinion text");
    const submit=n("button","Search","v-btn");
    const term=n("select","","form-select");
    const terms=unique(ids.map(id=>id.slice(0,4)));
    for(const t of ["",...terms])term.add(new Option(t||"All terms",t));
    if(terms.includes(query.get("term")))term.value=query.get("term");
    const termLabel=full("label","","Court term",term);
    const form=full("form","l-search",input,termLabel,submit);
    const results=n("div");results.setAttribute("aria-live","polite");
    const search=block("Search opinion text",sub("Search for a word or exact phrase on one PDF page. Select a Court term to narrow the search. Confirm quotations against the official PDF."),form,results);
    const status=sub(fmt(ids.length)+" searchable documents.");
    search.append(status);root.append(search);

    function selectedIds(){return ids.filter(id=>!term.value||id.startsWith(term.value+"-"));}
    let searchIds=[],cursor=0,shown=0,failed=0,needle="",matches=[];
    const more=btn("Show more matching pages",renderMatches);
    const nextBatch=btn("Search next documents",()=>searchBatch(false));
    const searchAll=btn("Search all remaining documents",()=>searchBatch(true));
    let pauseRequested=false;
    const pause=btn("Pause search",()=>{pauseRequested=true;});
    function renderMatches(){
        more.remove();nextBatch.remove();searchAll.remove();pause.remove();
        for(const [id,page,snippet] of matches.slice(shown,shown+25)){
            const el=row(label(byId.get(id))+" · PDF page "+page,reader(id,page,input.value));
            const text=n("small"),pos=snippet.toLowerCase().indexOf(needle);
            if(pos<0)text.textContent=snippet;
            else text.append(snippet.slice(0,pos),n("mark",snippet.slice(pos,pos+needle.length)),snippet.slice(pos+needle.length));
            el.append(text);results.append(el);
        }
        shown=Math.min(shown+25,matches.length);
        if(shown<matches.length)results.append(more);
        if(cursor<searchIds.length)results.append(nextBatch);
        if(cursor+48<searchIds.length)results.append(searchAll);
    }
    async function searchBatch(all=false){
        if(submit.disabled)return;
        input.disabled=term.disabled=submit.disabled=nextBatch.disabled=true;
        const end=all?searchIds.length:Math.min(searchIds.length,cursor+48);
        more.remove();nextBatch.remove();searchAll.remove();pauseRequested=false;
        if(all)results.append(pause);
        try{
            for(;cursor<end&&!pauseRequested;){
                const batch=searchIds.slice(cursor,Math.min(cursor+3,end));
                const found=await Promise.all(batch.map(async id=>{
                    try{
                        const [response,record]=await Promise.all([fetch("catalog/data/"+readerTextPath(graph,id)+".json"),json(id.slice(0,4))]);
                        if(!response.ok)throw Error("Unavailable document");
                        const doc=await response.json();
                        const ref=readerDocument(record.cases[id]);
                        if(doc.case!==id||!ref||doc.source!==ref.pdf||!Array.isArray(doc.pages))throw Error("Document mismatch");
                        return doc.pages.flatMap((page,i)=>{
                            const pos=page.toLowerCase().indexOf(needle);
                            return pos<0?[]:[[id,i+1,page.slice(Math.max(0,pos-65),pos+needle.length+95).trim()]];
                        });
                    }catch{failed++;return [];}
                }));
                cursor+=batch.length;matches.push(...found.flat());
                status.textContent=fmt(cursor-failed)+" of "+fmt(searchIds.length)+" documents searched · "+fmt(matches.length)+" matching pages"+(failed?" · "+failed+" unavailable":"")+".";
            }
            renderMatches();
        }finally{input.disabled=term.disabled=submit.disabled=nextBatch.disabled=false;}
    }
    async function run(){
        const q=input.value.trim();if(!q||submit.disabled)return;
        needle=q.toLowerCase();matches=[];shown=cursor=failed=0;
        searchIds=selectedIds();
        const params=new URLSearchParams(location.search);params.set("q",q);
        if(term.value)params.set("term",term.value);else params.delete("term");
        history.replaceState(null,"","?"+params);
        results.replaceChildren();status.textContent=fmt(searchIds.length)+" documents to search.";
        await searchBatch();
    }
    form.onsubmit=e=>{e.preventDefault();run();};
    const docs=block("Published texts");
    let browseIds=[],browseCursor=0;
    const moreDocs=btn("Show more documents",browse);
    function browse(){
        moreDocs.remove();
        for(const id of browseIds.slice(browseCursor,browseCursor+50)){
            const c=byId.get(id);
            docs.append(row(label(c),reader(id),[c.date,c.cites[0]].filter(Boolean).join(" · ")),a("Trace citations →",trace(id)));
        }
        browseCursor+=50;if(browseCursor<browseIds.length)docs.append(moreDocs);
    }
    function resetBrowse(){
        browseIds=selectedIds();browseCursor=0;
        while(docs.children.length>1)docs.lastChild.remove();
        browse();
    }
    function resetSearch(){
        results.replaceChildren();status.textContent=fmt(selectedIds().length)+" searchable documents.";
    }
    term.onchange=()=>{resetBrowse();resetSearch();};
    input.oninput=resetSearch;
    resetBrowse();
    if(input.value)await run();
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
    const cap=graph?.independent_cap;
    if(cap?.pairs){
        const download=a("Download "+fmt(cap.pairs)+" case pairs (CSV)",cap.file);
        download.download="cap-pairs-without-confirmed-page.csv";
        root.append(block("Harvard case citations",sub("These pairs are linked in Harvard’s Caselaw Access Project. Their locations in the GovInfo PDFs still need confirmation. Each row links to the Harvard source records."),download));
    }
}
