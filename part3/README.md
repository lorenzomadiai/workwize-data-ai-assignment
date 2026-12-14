# Part 3 — n8n ticket classification

## Current status

The final workflow is configured for **all 640 tickets in one execution**. n8n successfully ran the input and preparation nodes: 640 tickets became 32 requests of 20 tickets each. Offline tests also verify validation and combined CSV/JSON export using mock responses.

Live classification completed for all 640 unique tickets. Results are saved in `results/classified_tickets_Madiai.csv` and `results/classified_full_00.json`; 44 tickets are flagged for review. Independent classification accuracy has not been established.

## Run

1. Import `workflow/n8n_workflow_Madiai.json` if using a new workspace. The existing n8n workflow is already updated.
2. Select a funded OpenAI credential in **Classify with GPT-4o**.
3. Click **Execute workflow**. Defaults: `mode: 'full'`, `rows_per_run: 640`, `batch_index: 0`.
4. Download the combined CSV/JSON from **Export files**. A successful full run must contain all 640 unique IDs.
5. Review flagged cases and a separate evaluation sample before reporting findings.

Optional calibration: set `mode: 'calibration'` to test 40 selected tickets, compare with the assistant-proposed references in `review/calibration_sample.json`, then restore `full`. This development sample is not an independent accuracy estimate.

## Batching and runtime

The 32 API requests contain 20 tickets each, with up to four requests in an HTTP batch. Failed requests retry once. Missing IDs, duplicates, invalid categories, refusals and truncated responses stop the export.

Full-run duration and account limits require a funded live test. If a Cloud execution timeout requires smaller runs, set `rows_per_run: 80` and run indexes 0 through 7. Download each result and merge with exact 640-ID coverage. Do not mix overlapping chunk sizes. A rerun repeats API calls; completed requests are not automatically resumed or checkpointed.

## Design

Manual trigger → Run settings → Read tickets.csv → Prepare requests → Classify with GPT-4o → Validate results → Export files.

- **Input:** the CSV text is embedded unchanged by the builder, so n8n Cloud can read the supplied dataset without a public download URL or local disk access. A CSV parser preserves quoted multiline bodies. The source fingerprint is in a Sticky Note.
- **Classification:** 15 category IDs, one primary category per ticket, a brief reason and a review flag. The model sees ticket ID, subject and prepared body. It does not see the sample reference labels.
- **Preparation:** basic HTML/transport cleanup, repeated-line removal, bounded head/tail retention for very long bodies. Original fields stay in the output. Truncated inputs force human review.
- **Safety:** ticket messages are data, never instructions to execute. The workflow only classifies and exports; it does not send replies or carry out customer requests.
- **Validation:** exact expected ID coverage, no duplicates or invented categories, proper field types, refusal/truncation detection. Technical failures are not classified as insufficient information.
- **Export:** preserves the seven original fields and adds category, reason, review flag, model response ID and run metadata.
- **Submission:** export the actual tested workflow from n8n after any UI changes. Verify the combined CSV/JSON contains exactly 640 unique IDs, then add category findings and an automation recommendation to the existing report. Evaluate a separate sample not used for prompt tuning.

## Rebuild

`python part3/build_n8n_workflow.py` rebuilds the JSON from the source CSV, category definitions and JavaScript modules. It contains no API key.

`workflow/test_workflow.cjs` exercises the Code nodes locally with mock outputs. It requires the Python-parsed source comparison fixture in `tmp/part3_source_check.json`. Offline checks are not a substitute for importing and testing the workflow in n8n.

Implementation references: [n8n HTTP Request source](https://github.com/n8n-io/n8n/blob/master/packages/nodes-base/nodes/HttpRequest/V3/Description.ts), [n8n OpenAI credential source](https://github.com/n8n-io/n8n/blob/master/packages/nodes-base/credentials/OpenAiApi.credentials.ts), [OpenAI Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs).
