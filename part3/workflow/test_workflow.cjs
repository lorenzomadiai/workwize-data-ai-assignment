// Offline contract tests. Mock outputs verify plumbing, not model accuracy.
const fs = require('fs');
const path = require('path');
const assert = require('assert/strict');
const root = path.resolve(__dirname, '../..');
const workflow = JSON.parse(fs.readFileSync(path.join(__dirname,'workwize_ticket_classification.json'),'utf8'));
const nodes = new Map(workflow.nodes.map(n => [n.name,n]));
const reference = JSON.parse(fs.readFileSync(path.join(root,'part3/review/calibration_sample.json'),'utf8'));
const expectedSource = JSON.parse(fs.readFileSync(path.join(root,'tmp/part3_source_check.json'),'utf8'));
const execute = (name,input,context={}) => new Function('$input','$','Buffer',nodes.get(name).parameters.jsCode)(
  {all:()=>input}, selector=>({first:()=>context[selector][0],all:()=>context[selector]}), Buffer);
const raw = execute('Read tickets.csv',[]);
assert.deepEqual(raw.map(x=>x.json),expectedSource);
const settings = execute('Run settings',[]);
const fullRequests = execute('Prepare requests',raw,{'Run settings':settings});
assert.equal(settings[0].json.mode,'full');
assert.equal(fullRequests.length,32);
const fullIds=fullRequests.flatMap(b=>b.json.source_records.map(r=>r.ticket_id));
assert.equal(fullIds.length,640);
assert.equal(new Set(fullIds).size,640);
assert.deepEqual([...fullIds].sort(),raw.map(r=>r.json.ticket_id).sort());
const requests = execute('Prepare requests',raw,{'Run settings':[{json:{...settings[0].json,mode:'calibration'}}]});
assert.equal(requests.length,2);
assert.equal(requests.flatMap(x=>x.json.source_records).length,40);
for (const batch of requests) {
  const request = batch.json.request_body;
  assert.equal(request.model,'gpt-4o');
  const prompt = JSON.parse(request.messages[1].content);
  assert.ok(prompt.tickets.every(t=>!('expected_category' in t)));
  assert.ok(!request.messages[0].content.includes('TKT-'));
}
const longThread = requests.flatMap(r=>r.json.prepared_tickets).find(r=>r.ticket_id==='TKT-40639');
assert.ok(longThread.repeated_lines_removed>0);
assert.ok(longThread.body.includes('three weeks late'));
const logs = requests.flatMap(r=>r.json.prepared_tickets).find(r=>r.ticket_id==='TKT-40640');
assert.ok(logs.text_shortened);
assert.ok(logs.body.includes('warranty replacement'));
const allIds=[];
for(let batch_index=0;batch_index<8;batch_index++) {
  const run=[{json:{...settings[0].json,mode:'full',rows_per_run:80,batch_index}}];
  const batches=execute('Prepare requests',raw,{'Run settings':run});
  assert.equal(batches.length,4);
  allIds.push(...batches.flatMap(b=>b.json.source_records.map(r=>r.ticket_id)));
}
assert.equal(allIds.length,640); assert.equal(new Set(allIds).size,640);
const byId=new Map(reference.map(r=>[r.ticket_id,r]));
const fakeResponses=requests.map((batch,i)=>({json:{model:'TEST-FIXTURE-NOT-A-MODEL-RUN',id:'mock-'+i,
  choices:[{finish_reason:'stop',message:{content:JSON.stringify({tickets:batch.json.source_records.map(r=>{
    const ref=byId.get(r.ticket_id); return {ticket_id:r.ticket_id,category:ref.expected_category,
      reason:ref.expected_reason,needs_review:ref.expected_needs_review};
  })})}}]}}));
const context={'Prepare requests':requests};
const validated=execute('Validate results',fakeResponses,context);
assert.equal(validated.length,40);
assert.equal(validated.find(r=>r.json.ticket_id==='TKT-40640').json.needs_review,true);
const fullMock=fullRequests.map((b,i)=>({json:{model:'TEST-FIXTURE-NOT-A-MODEL-RUN',id:'full-mock-'+i,choices:[{finish_reason:'stop',message:{content:JSON.stringify({tickets:b.json.source_records.map(r=>({ticket_id:r.ticket_id,category:'other_correspondence',reason:'Offline test fixture only.',needs_review:true}))})}}]}}));
const fullValidated=execute('Validate results',fullMock,{'Prepare requests':fullRequests});
assert.equal(fullValidated.length,640);
const fullExport=execute('Export files',fullValidated)[0];
assert.equal(fullExport.json.classified_count,640);
assert.equal(JSON.parse(Buffer.from(fullExport.binary.json.data,'base64').toString('utf8')).length,640);
const clone=x=>JSON.parse(JSON.stringify(x));
function modifyFirst(transform) {
  const bad=clone(fakeResponses); const parsed=JSON.parse(bad[0].json.choices[0].message.content);
  transform(parsed); bad[0].json.choices[0].message.content=JSON.stringify(parsed); return bad;
}
assert.throws(()=>execute('Validate results',modifyFirst(p=>p.tickets.push(p.tickets[0])),context),/Duplicate/);
assert.throws(()=>execute('Validate results',modifyFirst(p=>p.tickets.pop()),context),/Missing ticket/);
assert.throws(()=>execute('Validate results',modifyFirst(p=>p.tickets[0].category='invented'),context),/Unknown model category/);
assert.throws(()=>execute('Validate results',modifyFirst(p=>p.tickets[0].ticket_id='invented'),context),/Unexpected ticket/);
const truncated=clone(fakeResponses);truncated[0].json.choices[0].finish_reason='length';
assert.throws(()=>execute('Validate results',truncated,context),/truncated/);
const refused=clone(fakeResponses);refused[0].json.choices[0].message.refusal='test refusal';
assert.throws(()=>execute('Validate results',refused,context),/refusal/);
const output=execute('Export files',validated)[0];
assert.equal(output.json.classified_count,40);
assert.deepEqual(JSON.parse(Buffer.from(output.binary.json.data,'base64').toString('utf8')),validated.map(x=>x.json));
assert.ok(Buffer.from(output.binary.csv.data,'base64').toString('utf8').includes('"ticket_id"'));
assert.equal(workflow.active,false);
assert.equal(nodes.get('Classify with GPT-4o').parameters.nodeCredentialType,'openAiApi');
assert.ok(!JSON.stringify(workflow).includes('sk-proj-'));
const result={status:'passed',scope:'Offline plumbing with mock responses only; no GPT-4o/n8n execution',
  checks:['CSV round-trip preserves 640 original rows and multiline bodies','40 calibration IDs; no reference-label leakage',
    'Default full run covers all 640 IDs once in 32 requests; optional 80-ticket chunks also cover all IDs','Long-body head/tail preservation and forced review',
    'Reject duplicate, missing, unknown IDs/categories, refusals and truncated responses','Binary CSV/JSON export','No embedded credential']};
fs.writeFileSync(path.join(__dirname,'offline_test_results.json'),JSON.stringify(result,null,2));
console.log(JSON.stringify(result,null,2));
