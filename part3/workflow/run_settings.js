// Default: classify all 640 tickets. Use calibration mode for the 40-ticket test.
// Requests contain 20 tickets each; all results are combined into one export.
return [{ json: {
  mode: 'full',
  batch_index: 0,
  rows_per_run: 640,
  tickets_per_request: 20,
  model: 'gpt-4o',
  taxonomy_version: '0.1-draft'
} }];
