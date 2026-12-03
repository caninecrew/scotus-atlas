"use strict";

function readerDocument(entry) {
    // Several recent SCDB records lack a citation. Only fall back to a single
    // linked GovInfo document, never an arbitrary item from a group.
    const docs = entry.official || [];
    const cite = entry.citation || (docs.length === 1 && docs[0].cite);
    return cite && docs.find(o => o.cite === cite && o.pdf);
}

// Source case, cited case, editorial description, locator within the source.
const reviewedLinks = [
    ["1953-069","1895-271","Rejects separate-but-equal in public education","347 U.S. 483, 494–495"],
    ["1953-069","1949-084","Draws on the discussion of intangible educational benefits","347 U.S. 483, 493–494"],
    ["1953-069","1949-085","Draws on the effects of segregation on learning","347 U.S. 483, 493–494"],
    ["1954-085","1953-069","Returns to the earlier decision to address relief","349 U.S. 294, 298–301"],
    ["2017-021","2013-065","Discusses the privacy implications of mobile phones","Carpenter, opinion of the Court, parts II and III"],
    ["2017-021","1978-134","Distinguishes information shared with a telephone company","Carpenter, opinion of the Court, part III–B"],
    ["2017-021","1975-081","Distinguishes financial records held by a bank","Carpenter, opinion of the Court, part III–B"],
    ["2017-021","1967-043","Discusses reasonable expectations of privacy","Carpenter, opinion of the Court, part II"],
    ["2002-083","1985-144","Expressly overrules the earlier decision","539 U.S. 558, 578"],
    ["2014-070","1966-119","Discusses marriage as a fundamental right","Obergefell, opinion of the Court, part III"],
    ["2014-070","2002-083","Discusses liberty in intimate relationships","Obergefell, opinion of the Court, parts II and III"]
];

async function citationNetwork(parent,id) {
    const box=document.createElement("section");
    box.className="network";
    const add=(where,tag,text,href)=>{
        const el=document.createElement(tag);el.textContent=text;
        if(href)el.href=href;
        where.append(el);
        return el;
    };
    add(box,"h2","Citation history");
    parent.append(box);
    const note=add(box,"p","Checking indexed references…");
    try {
        const read=async path=>{
            const response=await fetch("catalog/data/"+path+".json?v=3");
            if(!response.ok)throw new Error("Missing "+path);
            return response.json();
        };
        const [index,graph]=await Promise.all([read("index"),read("references").catch(()=>null)]);
        const cases=new Map(index.map(c=>[c[0],c]));
        const links=reviewedLinks.filter(([a,b])=>a===id||b===id);
        const seen=new Set(links.map(([a,b])=>a+"/"+b));
        for(const pair of graph?.neighbors?.[id]||[]) {
            const [a,b,page,cite]=pair;
            if((a===id||b===id)&&!seen.has(a+"/"+b))links.push([a,b,"Possible citation · automatic match",cite+" · PDF page "+page,page]);
        }
        note.textContent=(links.length?"":"No links in the current index. ")+
            "Coverage is partial. Editorial descriptions are reviewed individually. Automatic matches may occur in a syllabus or separate opinion and do not establish legal treatment."+
            (graph?" Searchable documents indexed: "+graph.documents.toLocaleString("en-US")+".":" The document index is unavailable.");
        for(const outgoing of [true,false]) {
            const rows=links.filter(([a,b])=>(outgoing?a:b)===id && cases.has(outgoing?b:a));
            if(!rows.length)continue;
            add(box,"h3",(outgoing?"Cites":"Cited by")+" · "+rows.length);
            const list=add(box,"ul","");
            for(const [a,b,description,locator,page] of rows) {
                const other=cases.get(outgoing?b:a), li=add(list,"li","");
                add(li,"a",(other[1]||other[0])+" · "+(other[4][0]||other[0]),"index.html?case="+other[0]);
                const small=add(li,"small",description+" · ");
                const url=page?"reader.html?case="+a+"&sheet="+page:
                    a==="2002-083"?"https://supreme.justia.com/cases/federal/us/539/558/":"reader.html?case="+a;
                add(small,"a",locator,url);
            }
        }
    } catch {note.textContent="The citation index could not be loaded.";}
}
