// csvText is injected by the builder from the original tickets.csv, unchanged.
// Embedded CSV avoids public hosting or a local-file path unavailable on Cloud.
function parseCsv(text) {
  text = text.replace(/^\uFEFF/, '');
  const rows = []; let row = [], cell = '', quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') { cell += '"'; i++; }
      else if (c === '"') quoted = false;
      else cell += c;
    } else if (c === '"' && cell === '') quoted = true;
    else if (c === ',') { row.push(cell); cell = ''; }
    else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i++;
      row.push(cell); rows.push(row); row = []; cell = '';
    } else cell += c;
  }
  if (quoted) throw new Error('CSV has an unclosed quoted field.');
  if (row.length || cell.length) { row.push(cell); rows.push(row); }
  const header = rows.shift();
  const required = ['ticket_id','created_at','channel','requester_email','priority','subject','body'];
  if (!header || required.some(k => !header.includes(k)) || new Set(header).size !== header.length)
    throw new Error('Unexpected or duplicate CSV headers.');
  const ids = new Set();
  return rows.filter(r => r.some(v => v !== '')).map((r, index) => {
    if (r.length !== header.length) throw new Error(`Wrong field count at data record ${index + 1}.`);
    const record = Object.fromEntries(header.map((k, j) => [k, r[j]]));
    if (!record.ticket_id || ids.has(record.ticket_id)) throw new Error('Missing or duplicate ticket ID.');
    ids.add(record.ticket_id);
    return { json: record };
  });
}
const records = parseCsv(csvText);
if (records.length !== 640) throw new Error(`Expected 640 tickets, found ${records.length}.`);
return records;
