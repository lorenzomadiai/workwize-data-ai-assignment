# Workwize Data & AI Assignment

Shipment SLA analysis, operational recommendations, and support-ticket classification with GPT-4o and n8n. The assignment describes its input data as synthetic.

## Start here

- [Final report](part1/results/final_report_Madiai.html): download the repository and open this HTML file in a browser. It covers all three tasks.
- [Classified tickets](part3/results/classified_tickets_Madiai.csv): 640 tickets with categories, reasons, and review flags.
- [n8n workflow](part3/workflow/n8n_workflow_Madiai.json): import into n8n and configure your own OpenAI credential.

## Results

- 1,230 distinct shipments; 979 of 1,103 measurable deliveries arrived on time (88.8%). Cancelled, in-transit and unmeasurable deliveries are reported separately.
- Investigate Parcelo's Germany route and longer delays, and SwiftShip Express performance.
- All 640 tickets classified into 15 categories; 44 flagged for review. Review flags are not an accuracy estimate.
- Proposed automation priorities: delivery tracking updates, then structured return and retrieval requests. The implemented workflow classifies and exports; it does not send customer messages or book pickups.

## Structure

- `part1/`: cleaning, SLA calculations, data-quality log and shipment audit outputs.
- `part2/`: delivery charts, delay analysis and operations memo.
- `part3/`: category definitions, workflow source, importable workflow and classification results.
- Root CSV files: original synthetic inputs, preserved unchanged.

## Reproduce the report

Python 3 is required; the analysis scripts use the standard library. Run from the project root:

```sh
python part1/analyze_shipments.py
python part2/analyze_delivery_impact.py
python part3/analyze_ticket_results.py
python part1/analyze_shipments.py
```

This regenerates `part1/results/part1_report.html`. The named final report is retained as the submission snapshot.

## Run ticket classification

Import `part3/workflow/n8n_workflow_Madiai.json`, select your OpenAI credential in **Classify with GPT-4o**, and execute manually. The workflow embeds a copy of the input CSV, sends 32 requests of 20 tickets, validates responses, and produces downloadable CSV/JSON files. Execution incurs API usage charges. Changing the local CSV does not update an already imported workflow.

`python part3/build_n8n_workflow.py` builds a fresh importable `part3/workflow/workwize_ticket_classification.json` from the local source files. It does not execute API calls.

## Assumptions and limitations

SLA deadlines count Monday-Friday from the day after dispatch and expire at the end of the due date. No holiday calendar or timezone corrections are inferred. Reporting uses shipping month. June has 47 pending shipments, so completed-delivery rates do not describe all shipments. Classification coverage and structure were checked; independent human-labeled accuracy has not been established.

The original assignment PDF is excluded because it contains an API credential. Temporary files, screenshots and local credentials are excluded. This repository is private.
