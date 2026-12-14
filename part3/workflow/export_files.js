const rows = $input.all().map(item => item.json);
if (!rows.length) throw new Error('No validated rows to export.');
const fields = Object.keys(rows[0]);
function quote(value) { return '"' + String(value ?? '').replace(/"/g, '""') + '"'; }
const csv = '\uFEFF' + [fields.map(quote).join(','), ...rows.map(r => fields.map(k => quote(r[k])).join(','))].join('\r\n');
const name = `classified_${rows[0].run_mode}_${String(rows[0].batch_index).padStart(2,'0')}`;
const counts = {};
for (const row of rows) counts[row.category] = (counts[row.category] || 0) + 1;
return [{json:{run_mode:rows[0].run_mode,batch_index:rows[0].batch_index,
  classified_count:rows.length,review_count:rows.filter(r=>r.needs_review).length,
  category_counts:counts,results:rows},binary:{
    csv:{data:Buffer.from(csv,'utf8').toString('base64'),mimeType:'text/csv',fileName:name+'.csv',fileExtension:'csv'},
    json:{data:Buffer.from(JSON.stringify(rows,null,2),'utf8').toString('base64'),mimeType:'application/json',fileName:name+'.json',fileExtension:'json'}
}}];
