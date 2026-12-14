# Workwize — Part 2

Four charts and a short operations memo are included in the existing report at `../part1/results/part1_report.html`. Click the link at the top of that report to jump to Part 2. The outcomes chart and expanded delay tables are omitted from the report; their underlying data remains in the supporting files.

## Rebuild

From the assignment folder:

```sh
python part1/analyze_shipments.py
python part2/analyze_delivery_impact.py
```

Both scripts use the Python standard library. The Part 2 script regenerates the combined HTML after producing its outputs. Findings in the memo describe the supplied dataset; review the written interpretation when replacing the source data.

## Delay definition

For a late delivered shipment, count Monday–Friday dates strictly after its SLA due date through its delivery date. Mean delay is the mean among **late deliveries only**. On-time shipments are not included in this mean. A courier with no late deliveries has an unavailable mean (N/A), not a mean of zero.

Calendar-day differences are also reported. These are date-based differences, not elapsed 24-hour periods. Friday due date to Monday arrival is 1 business day late and 3 calendar days late. Holidays are not excluded. An arrival on Saturday after a Friday deadline remains late, with 0 additional business days but 1 calendar day. The supplied measurable deliveries contain no weekend arrivals.

Cancelled, in-transit and unmeasurable delivered shipments have no calculated delay duration. Accumulated days late sum delays across shipments and do not measure distinct days of disruption, financial cost or employee downtime.

## Outputs

- `results/01_monthly_on_time.svg`: courier trends.
- `results/02_late_deliveries.svg`: late counts with measured volumes and failure rates.
- `results/03_delay_severity.svg`: mean business days late among late deliveries.
- `results/04_outcome_coverage.svg`: all shipment outcomes, including exclusions.
- `results/05_parcelo_destinations.svg`: destination breakdown of Parcelo's decline.
- `results/courier_delay_summary.csv`: severity, counts, rates and exclusions.
- `results/measured_shipment_delays.csv`: per-shipment delay calculations.
- `results/service_destination_month.csv`: detailed diagnostic groups and sample sizes.
- `results/operations_memo.html`: standalone memo, also included in the combined report.

The report embeds all SVGs, so no internet connection or separate chart files are needed to view it. Hover over line-chart points to see exact values and counts. Data tables provide supporting values.

## Validation

Built-in checks cover day-count boundaries and totals. An independent NumPy calculation matched all 1,103 measured shipment delays: 124 late shipments and 157 accumulated business days late. All five SVGs were rendered and visually inspected for legibility. Original CSV inputs are unchanged.
