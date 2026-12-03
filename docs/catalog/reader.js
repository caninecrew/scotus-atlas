"use strict";
const get=id=>document.getElementById(id);
const params=new URLSearchParams(location.search), id=params.get("case");
const out=get("output");
function add(parent,tag,value,href) {
    const n=document.createElement(tag);
    n.textContent=value;
    if(href)n.href=href;
    parent.append(n);
    return n;
}
async function read(url) {
    const r=await fetch(url);
    if(!r.ok)throw new Error("Document unavailable");
    return r.json();
}
function textView(panel,payload) {
    const pages=payload.pages;
    let current=Math.max(1,Math.min(pages.length,parseInt(params.get("sheet"),10)||1));
    const tools=add(panel,"div","");tools.className="reader-tools";
    const prev=add(tools,"button","← Previous");
    const label=add(tools,"label","PDF page"),select=add(label,"select","");
    select.className="form-select";
    pages.forEach((_,i)=>select.add(new Option((i+1)+" of "+pages.length,i+1)));
    const next=add(tools,"button","Next →");
    const input=add(tools,"input","");
    input.type="search";input.className="form-control";input.placeholder="Find in document";input.setAttribute("aria-label",input.placeholder);
    input.value=params.get("find")||"";
    const jump=add(tools,"button","Next match");
    const status=add(panel,"p","");status.setAttribute("role","status");
    const body=add(panel,"article","");body.className="opinion-text";
    const highlights=()=>Atlas.read("marks-"+id,[]);
    const mark=Atlas.button("Highlight selection",()=>{
        const selection=window.getSelection();
        const quote=selection.toString().trim();
        if(!quote||!body.contains(selection.anchorNode)||!body.contains(selection.focusNode)){
            status.textContent="Select text in this opinion first.";return;
        }
        const currentMarks=highlights();
        if(!currentMarks.some(m=>m.sheet===current&&m.text===quote))currentMarks.push({sheet:current,text:quote});
        if(Atlas.write("marks-"+id,currentMarks)){render();Atlas.save("Opinion · "+payload.citation,undefined,quote);}
    });
    const clear=Atlas.button("Clear page highlights",()=>{
        Atlas.write("marks-"+id,highlights().filter(m=>m.sheet!==current));render();
    });
    mark.onmousedown=e=>e.preventDefault();
    tools.append(mark,clear);
    function render(step=0) {
        const q=input.value.trim().toLowerCase();
        const matches=pages.flatMap((p,i)=>q&&p.toLowerCase().includes(q)?[i+1]:[]);
        if(matches.length && step) current=matches.find(i=>i>current)||matches[0];
        jump.disabled=!matches.length;
        select.value=current;
        prev.disabled=current===1;next.disabled=current===pages.length;
        const page=pages[current-1];
        status.textContent="PDF page "+current+" of "+pages.length+(q?" · "+matches.length+" matching pages":"");
        body.replaceChildren();
        const terms=highlights().filter(m=>m.sheet===current).map(m=>m.text.toLowerCase());
        clear.hidden=!terms.length;
        if(q)terms.push(q);
        let offset=0;
        const lower=page.toLowerCase();
        while(offset<page.length){
            let pos=page.length,len=0;
            for(const term of terms){
                const hit=lower.indexOf(term,offset);
                if(term && hit>=0 && hit<pos){pos=hit;len=term.length;}
            }
            body.append(page.slice(offset,pos));
            if(len)add(body,"mark",page.slice(pos,pos+len));
            offset=pos+len;
        }
        if(payload.reviewed_pages?.includes(current)||payload.page_notes?.[current]) {
            const note=payload.page_notes?.[current]||"The transcription on this page was edited after comparison with the source.";
            const detail=add(body,"p",note+" ");
            add(detail,"a","View this page in the official PDF",payload.source+"#page="+current);
        } else if(page.trim().length<30) {
            const detail=add(body,"p",page.trim()?"Little text was extracted from this page. ":"This page has no extracted text. ");
            add(detail,"a","View this page in the official PDF",payload.source+"#page="+current);
        }
        params.set("sheet",current);
        if(input.value)params.set("find",input.value);else params.delete("find");
        history.replaceState(null,"","?"+params);
    }
    select.onchange=()=>{current=+select.value;render();};
    prev.onclick=()=>{current--;render();};next.onclick=()=>{current++;render();};
    input.oninput=()=>render();jump.onclick=()=>render(1);
    input.onkeydown=e=>{if(e.key==="Enter")render(1);};
    render();
}
async function start() {
    if(!/^\d{4}-\d+$/.test(id))throw new Error("Unknown case");
    const data=await read("catalog/data/"+id.slice(0,4)+".json?v=3"), c=data.cases[id];
    if(!c)throw new Error("Case unavailable");
    const back=new URLSearchParams(params);
    for(const key of ["sheet","find","pdf"])back.delete(key);
    add(get("views"),"a","Search opinions","learn.html?view=opinions");
    add(get("views"),"a","Trace citations","learn.html?view=opinions&case="+encodeURIComponent(id));
    add(get("views"),"a","← Case record","index.html?"+back);
    get("heading").textContent=c.citation||"Opinion reader";
    get("subtitle").textContent=(c.name||id)+" · "+c.date;
    document.title=(c.citation||id)+" · Opinion reader · SCOTUS Atlas";
    const doc=readerDocument(c);
    if(!doc) {
        add(out,"p","No official PDF matching the main citation is indexed. Other records may be available on the case page.");
        return;
    }
    get("heading").textContent=doc.cite;
    add(get("control"),"a","Open official PDF ↗",doc.pdf);
    if(doc.record)add(get("control"),"a","GovInfo record ↗",doc.record);
    out.append(Atlas.actions("Opinion · "+doc.cite));
    const panel=add(out,"section","");
    const graph=await readDocumentIndex().catch(()=>null);
    const held=graph?.held?.includes(id);
    const payload=graph&&!held?await read("catalog/data/"+readerTextPath(graph,id)+".json").catch(()=>null):null;
    const available=payload?.case===id && payload.source===doc.pdf && payload.pages?.length;
    function show(pdf) {
        panel.replaceChildren();
        if(available) {
            const change=add(panel,"button",pdf?"Read searchable text":"View original PDF");
            change.onclick=()=>{if(pdf)params.delete("pdf");else params.set("pdf","1");history.replaceState(null,"","?"+params);show(!pdf);};
        }
        if(!pdf && available) {
            add(panel,"p","Machine-extracted U.S. Reports document. A scan can include the syllabus, separate opinions, or material from an adjacent case. Verify quotations and printed page numbers against the official PDF.");
            textView(panel,payload);
        } else {
            const notice=held?"The extracted text is held for review. The PDF linked in the Atlas record is available below. ":
                available?"":"Searchable text is not yet indexed for this document. ";
            add(panel,"p",notice+"If the viewer is blocked, open the official PDF above.");
            const frame=add(panel,"iframe","");frame.title="Official U.S. Reports PDF";
            frame.src=doc.pdf+"#page="+Math.max(1,parseInt(params.get("sheet"),10)||1);
        }
    }
    show(!available||params.has("pdf"));
    await citationNetwork(out,id);
}
start().catch(()=>{out.textContent="Unable to load this case. ";add(out,"a","Browse cases","index.html");});
