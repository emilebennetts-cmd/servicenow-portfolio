"use strict";
const {test}=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const page=fs.readFileSync(path.join(__dirname,"..","workbench-source-dev-gap-board.html"),"utf8");
function harness(){
  const captured={blob:null,clicked:false,revoked:false};
  const buttons=["All","Delivery","Diagnostic","Cross-workbench"].map(filter=>({
    dataset:{filter},attributes:{},setAttribute(k,v){this.attributes[k]=v;},
    addEventListener(k,fn){assert.equal(k,"click");this.click=fn;}
  }));
  const cards=[...page.matchAll(/<article class="gate" data-group="([^"]+)"/g)].map(x=>({dataset:{group:x[1]},hidden:false}));
  const nodes={results:{textContent:""},download:{disabled:true,addEventListener(k,fn){assert.equal(k,"click");this.click=fn;}}, "export-status":{textContent:""},"lineage-status":{textContent:""},"lineage-download":{disabled:true,addEventListener(k,fn){assert.equal(k,"click");this.click=fn;}}};
  const document={
    querySelectorAll(sel){if(sel==="[data-filter]")return buttons;if(sel===".gate")return cards;throw Error(sel);},
    getElementById(id){if(!nodes[id])throw Error(id);return nodes[id];},
    createElement(tag){assert.equal(tag,"a");return {click(){captured.clicked=true;},remove(){}};},
    body:{appendChild(){}}
  };
  class BlobStub {constructor(parts,options){captured.blob=parts.join("");captured.mime=options.type;}}
  const URLStub={createObjectURL(){return "blob:synthetic";},revokeObjectURL(url){assert.equal(url,"blob:synthetic");captured.revoked=true;}};
  const script=page.match(/<script>([\s\S]*?)<\/script>/);
  assert.ok(script,"inline offline script exists");
  vm.runInNewContext(script[1],{document,Blob:BlobStub,URL:URLStub});
  return {buttons,cards,nodes,captured};
}
test("12 unique controls, expected split, review remains NOT RUN",()=>{
  const matches=[...page.matchAll(/<article class="gate" data-group="([^"]+)" aria-labelledby="gate-([^"]+)"/g)];
  assert.equal(matches.length,12);
  assert.equal(new Set(matches.map(x=>x[2])).size,12);
  assert.deepEqual(["Delivery","Diagnostic","Cross-workbench"].map(x=>matches.filter(g=>g[1]===x).length),[5,4,3]);
  assert.equal((page.match(/NOT RUN · HOLD<\/span>/g)||[]).length,12);
});
test("filtering is accessible, complete and does not promote verification",()=>{
  const h=harness();
  assert.equal(h.nodes.download.disabled,false);
  for(const [filter,expected] of [["Delivery",5],["Diagnostic",4],["Cross-workbench",3],["All",12]]){
    const button=h.buttons.find(x=>x.dataset.filter===filter);
    button.click();
    assert.equal(h.cards.filter(x=>!x.hidden).length,expected);
    assert.equal(button.attributes["aria-pressed"],"true");
    assert.match(h.nodes.results.textContent,new RegExp("^"+expected+" of 12"));
  }
});
test("CSV exports every gate, no approvals, with blank private receipts",()=>{
  const h=harness();h.nodes.download.click();
  const lines=h.captured.blob.trim().split("\r\n");
  assert.equal(lines.length,13);
  assert.ok(lines[0].includes("independent_reviewer"));
  assert.ok(lines.slice(1).every(x=>x.includes('"NOT RUN","HOLD","SOURCE-ONLY"')));
  assert.ok(lines.slice(1).every(x=>x.endsWith(',"","","","","",""')));
  assert.doesNotMatch(h.captured.blob,/DEV-VERIFIED|PRODUCTION-VERIFIED|"PASSED"|"APPROVED"/);
  assert.ok(h.captured.clicked && h.captured.revoked);
  assert.equal(h.captured.mime,"text/csv;charset=utf-8");
});
test("page is offline, accessibly labelled and never renders a real screenshot",()=>{
  for(const fragment of ['id="main"','role="group"','aria-live="polite"','prefers-reduced-motion',"connect-src 'none'","img-src 'none'","form-action 'none'","no ServiceNow subscription","DEV-REPORTED","SOURCE-ONLY"]){
    assert.ok(page.includes(fragment),fragment);
  }
  assert.doesNotMatch(page,/<(?:img|iframe|picture)\b/i);
  assert.doesNotMatch(page,/\blocalStorage\b|\bsessionStorage\b|\bfetch\s*\(|XMLHttpRequest/);
});

test("three CSS-only interface storyboards are individually labelled and map to held native gates",()=>{
  assert.equal((page.match(/data-storyboard="/g)||[]).length,3);
  for(const role of ["Delivery","Diagnostic","Cross-workbench"]){
    assert.ok(page.includes('data-storyboard="'+role+'"'),role);
  }
  assert.equal((page.match(/class="story-screen" role="img"/g)||[]).length,3);
  for(const code of ["DEL-04","DEL-05","DIA-02","DIA-03","XWB-01","XWB-02"]){
    assert.ok(page.includes('href="#gate-'+code+'"'),code);
  }
  assert.ok(page.includes('MOCK-ONLY diagrams'));
  assert.ok(page.includes('Native screenshots published: 0'));
  assert.doesNotMatch(page,/<(?:img|picture|iframe)\\b/i);
  assert.doesNotMatch(page,/<script[^>]+src=/i);
});

test("eight-row release reconciliation distinguishes metadata observations from native acceptance",()=>{
  const h=harness();
  assert.equal(h.nodes["lineage-download"].disabled,false);
  h.nodes["lineage-download"].click();
  const rows=h.captured.blob.trim().split("\r\n");
  assert.equal(rows.length,9);
  assert.equal(rows[0],"observation_id,record_date,application,documented_version,evidence_classification,document_type,conflict_note,native_result,release_decision,target_scope,target_version,executor_role,execution_utc,independent_reviewer");
  // Parse quoted fields, including commas and escaped quotes in observation notes.
  const parse=row=>{
    const matches=[...row.matchAll(/(?:^|,)"((?:[^"]|"")*)"/g)];
    assert.equal(matches.map(m=>m[0]).join(""),row);
    return matches.map(m=>m[1].replace(/""/g,'"'));
  };
  const data=rows.slice(1).map(parse);
  assert.ok(data.every(row=>row.length===14));
  assert.deepEqual(data.map(row=>row[0]),["OBS-SEP30","OBS-OCT05","OBS-OCT06-DEL","OBS-OCT06-DIA","OBS-OCT19","OBS-NOV25-DEL","OBS-NOV25-DIA","OBS-NOV25-CMDB"]);
  assert.ok(data.every(row=>row[8]==="HOLD"&&row.slice(9).every(field=>field==="")));
  assert.deepEqual(data.slice(0,5).map(row=>[row[0],row[3],row[4],row[7]]),[
    ["OBS-SEP30","4.5.1","DEV-REPORTED","NOT RUN"],
    ["OBS-OCT05","4.20.0","DEV-REPORTED","NOT RUN"],
    ["OBS-OCT06-DEL","4.22.2","DEV-REPORTED","NOT RUN"],
    ["OBS-OCT06-DIA","0.4.2","DEV-REPORTED","NOT RUN"],
    ["OBS-OCT19","4.22.2","SOURCE-ONLY","NOT RUN"]
  ]);
  assert.match(data[2][6],/contradicts/);
  assert.deepEqual(data.slice(5).map(row=>[row[0],row[1],row[2],row[3],row[4],row[7]]),[
    ["OBS-NOV25-DEL","2026-11-25","Delivery","4.22.2","DEV-VERIFIED","METADATA OBSERVED ONLY"],
    ["OBS-NOV25-DIA","2026-11-25","Diagnostic","0.0.1","DEV-VERIFIED","METADATA OBSERVED ONLY"],
    ["OBS-NOV25-CMDB","2026-11-25","CMDB Diagnostics","1.2.2","DEV-VERIFIED","METADATA OBSERVED ONLY"]
  ]);
  assert.match(data[5][6],/package equality unproven/);
  assert.match(data[7][6],/effective ACL outcome untested/);
  assert.doesNotMatch(h.captured.blob,/PRODUCTION-VERIFIED|"APPROVED"|"PASSED"/);
  assert.ok(h.captured.clicked&&h.captured.revoked);
  assert.match(h.nodes["lineage-status"].textContent,/Eight observations exported; dated metadata is not native acceptance/);
});
