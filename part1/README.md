# Workwize — Part 1

Open `results/part1_report.html` for the combined Parts 1 and 2 report: courier-by-month table, included and excluded shipment counts, calculation rules, plain-language data-quality decisions, charts, delay severity, operations memo, and expandable source code.

Run from the assignment folder with Python 3:

```sh
python part1/analyze_shipments.py
```

The analysis uses only the Python standard library. Inputs remain unchanged. Outputs are regenerated in `part1/results/`.

## Main deliverables

- `analyze_shipments.py`: reproducible cleaning, calculation, validation, and report generation.
- `results/part1_report.html`: readable Part 1 document; expandable complete code appendix.
- `results/courier_month_metrics.csv`: rates, numerators, denominators, exclusions, and deadline sensitivity. Percentage columns contain percentage points (88.8 means 88.8%), not fractions.
- `results/data_quality_log.csv`: issue counts, decisions, reasons, and affected shipment IDs. Issues can overlap.

## Supporting audit files

- `results/shipments_cleaned.csv`: one record per shipment, normalized dates and courier, eligibility, deadline, result, and source-record references. Blank results mean unavailable, not zero. `on_time` is 1 for on time and 0 for late among eligible deliveries only.
- `results/source_record_audit.csv`: disposition of every original data record. Record 1 is the first data record after the header.
- `results/data_quality_details.csv`: individual observations linked to source records.
- `results/courier_name_mapping.csv`: original labels, canonical names, and Levenshtein review suggestions for unmatched values. All current labels match approved aliases; no fuzzy corrections were needed.
- `results/summary.json`: reconciled totals and source SHA-256 hashes.

## Core interpretation

The headline is the on-time rate **among measurable delivered shipments**, grouped by shipping month, with Monday–Friday deadlines expiring at the end of the due date. Public holidays are not excluded because no calendar is supplied. In-transit, cancelled, and unmeasurable shipments are disclosed separately. No extraction date was provided, so the execution date is not used to label in-transit shipments overdue.

The report uses the agreed end-of-day deadline. Alternative deadline calculations remain available in the supporting CSV and JSON outputs, but are not presented in the report.

Validation includes deadline boundary fixtures, source-to-output reconciliation, and an independent NumPy business-calendar check performed on all 1,103 eligible shipments for the supplied inputs. Parts 2 and 3 are complete; the combined report includes delivery analysis and ticket classification results.

To rebuild both parts after changing data or calculation rules, run Part 1 first, then `python part2/analyze_delivery_impact.py`. Part 1 automatically includes the latest saved Part 2 report section. Rebuild Part 2 after any input change so its findings and charts are current.
