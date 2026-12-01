// Offline regression for the actual inline receipt validator.
// Run from repository root: node tests/screenshot-receipt-contract.cjs
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const root = path.resolve(__dirname, "..");
const verifier = fs.readFileSync(path.join(root,"screenshot-receipt-verifier.html"),"utf8");
const producer = fs.readFileSync(path.join(root,"screenshot-redaction-desk.html"),"utf8");
const start = verifier.indexOf("function checkReceipt(");
const end = verifier.indexOf('button.addEventListener("click",async function',start);
assert.ok(start>=0 && end>start,"Validator extraction boundary");
const requireCheck = (value,message)=>{if(!value)throw Error(message);};
const check = new Function("requireCheck",verifier.slice(start,end)+"\nreturn checkReceipt;")(requireCheck);
const warning = producer.match(/warning:"([^"]+)"/)[1];
const valid = {schema:"servicenow-portfolio-redacted-image-receipt/v1",
 exported_file:"workbench-redacted-review.png",sha256:"a".repeat(64),
 dimensions_px:{width:2,height:3},redaction_area_count:1,
 generated_utc:"2026-12-01T11:20:00.000Z",evidence_class:"SOURCE-ONLY TOOL OUTPUT",
 publication_status:"HOLD",publication_approved:false,service_now_dev_verified:false,
 service_now_production_verified:false,independent_export_review:"REQUIRED",warning};
const cases = [
 ["generated contract",()=>{},true],
 ["extra root",x=>x.secret="synthetic",false],
 ["extra dimension",x=>x.dimensions_px.note="synthetic",false],
 ["missing warning",x=>delete x.warning,false],
 ["wrong warning",x=>x.warning="approved",false],
 ["impossible date",x=>x.generated_utc="2026-02-31T00:00:00.000Z",false],
 ["noncanonical date",x=>x.generated_utc="2026-12-01",false],
 ["publication approval",x=>x.publication_approved=true,false],
 ["runtime claim",x=>x.service_now_dev_verified=true,false],
 ["dimension mismatch",x=>x.dimensions_px.width=4,false],
 ["missing field",x=>delete x.independent_export_review,false],
 ["invalid digest",x=>x.sha256="fake",false]
];
for (const [name,mutate,expected] of cases){
 const fixture=JSON.parse(JSON.stringify(valid));mutate(fixture);
 if(expected)assert.doesNotThrow(()=>check(fixture,{width:2,height:3}),name);
 else assert.throws(()=>check(fixture,{width:2,height:3}),undefined,name);
}
assert.ok(verifier.includes('checkReceipt(r,dim);\n  $("expected-digest").textContent=r.sha256;'),
 "Digest is displayed only after contract validation");
console.log("12 receipt fixtures and 1 display-order assertion passed; MOCK-ONLY. No screenshot or runtime approval.");
