const requests = $('Prepare requests').all().map(x => x.json);
const expected = requests.flatMap(r => r.source_records);
const expectedIds = new Set(expected.map(r => r.ticket_id));
const prepared = new Map(requests.flatMap(r => r.prepared_tickets).map(r => [r.ticket_id,r]));
const responses = $input.all();
if (responses.length !== requests.length) throw new Error('Response count does not match request count.');
const validCategories = new Map(taxonomy.categories.map(c => [c.id, c.name]));
const predictions = new Map();
for (const response of responses) {
  const data = response.json;
  if (data.error) throw new Error('OpenAI request returned an error; no completed export created.');
  const choice = data.choices?.[0];
  if (!choice || choice.finish_reason !== 'stop') throw new Error('Missing or truncated model output. Retry a smaller batch.');
  if (choice.message?.refusal) throw new Error('Model refusal: no completed export created.');
  let parsed;
  try { parsed = JSON.parse(choice.message.content); }
  catch { throw new Error('Invalid JSON response. No records silently discarded.'); }
  if (!Array.isArray(parsed.tickets)) throw new Error('Missing tickets array.');
  for (const p of parsed.tickets) {
    if (!expectedIds.has(p.ticket_id)) throw new Error('Unexpected ticket ID from model.');
    if (predictions.has(p.ticket_id)) throw new Error('Duplicate ticket ID from model.');
    if (!validCategories.has(p.category)) throw new Error('Unknown model category.');
    if (typeof p.needs_review !== 'boolean' || typeof p.reason !== 'string' || !p.reason.trim())
      throw new Error('Missing or invalid classification fields.');
    predictions.set(p.ticket_id, {...p,model:data.model,response_id:data.id});
  }
}
if (predictions.size !== expectedIds.size) throw new Error('Missing ticket classifications. No partial success exported.');
return expected.map(source => {
  const p = predictions.get(source.ticket_id);
  const cleaned = prepared.get(source.ticket_id);
  return {json:{...source,category:p.category,category_name:validCategories.get(p.category),
    reason:p.reason.trim(),needs_review:p.needs_review || p.category === 'insufficient_information' || cleaned.text_shortened,
    review_note:cleaned.text_shortened ? 'Long input shortened; review original before finalizing.' : '',
    text_shortened:cleaned.text_shortened,repeated_lines_removed:cleaned.repeated_lines_removed,
    model:p.model,response_id:p.response_id,taxonomy_version:requests[0].taxonomy_version,
    run_mode:requests[0].run_mode,batch_index:requests[0].batch_index}};
});
