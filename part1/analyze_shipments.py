"""Workwize Part 1. Standard-library only; run: python part1/analyze_shipments.py.

Inputs are read without modification. Outputs are rebuilt in part1/results.
See the generated report for the assumptions and data-quality decisions.
"""
from pathlib import Path
from datetime import datetime, timedelta
from collections import Counter, defaultdict
import csv
import hashlib
import html
import json

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent / 'results'
COURIERS = ['NordPost', 'Parcelo', 'RoyalLink', 'SwiftShip']
ALIASES = {'nordpost': 'NordPost', 'parcelo': 'Parcelo',
           'parcelo b.v.': 'Parcelo', 'royallink': 'RoyalLink',
           'royal link': 'RoyalLink', 'swiftship': 'SwiftShip'}
DATE_FIELDS = ['created_at', 'shipped_at', 'delivered_at']
FORMATS = ['%Y-%m-%d %H:%M:%S', '%d/%m/%Y %H:%M']


def normalize(text):
    return ' '.join(text.split()).lower()


def levenshtein(a, b):
    """Minimum insertions, deletions and substitutions, each costing one."""
    previous = list(range(len(b) + 1))
    for i, left in enumerate(a, 1):
        current = [i]
        for j, right in enumerate(b, 1):
            current.append(min(current[-1] + 1, previous[j] + 1,
                               previous[j - 1] + (left != right)))
        previous = current
    return previous[-1]


def resolve_courier(raw):
    name = normalize(raw)
    if name in ALIASES:
        return ALIASES[name], 'approved alias', '', ''
    distances = {c: levenshtein(name, normalize(c)) for c in COURIERS}
    best = min(distances.values())
    suggestions = [c for c, distance in distances.items() if distance == best]
    # Never automatically merge an unfamiliar company based on similarity.
    suggestion = '; '.join(suggestions) if name and best <= 2 else ''
    return '', 'unresolved; manual review', suggestion, best


def parse_date(value):
    if not value.strip():
        return None, 'missing'
    for fmt in FORMATS:
        try:
            return datetime.strptime(value.strip(), fmt), fmt
        except ValueError:
            pass
    return None, 'invalid'


def deadline(shipped, days):
    """Exclude dispatch day; count Mon-Fri; preserve time for sensitivity."""
    result = shipped
    remaining = days
    while remaining:
        result += timedelta(days=1)
        if result.weekday() < 5:
            remaining -= 1
    return result


def is_on_time(shipped, delivered, days):
    # Exclusive next-midnight boundary includes the entire due date.
    due = deadline(shipped, days)
    boundary = datetime.combine(due.date() + timedelta(days=1), datetime.min.time())
    return delivered < boundary


def write_csv(name, rows, fields=None):
    fields = fields or list(rows[0])
    with (OUT / name).open('w', newline='', encoding='utf-8-sig') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def self_checks():
    friday = datetime(2026, 1, 9, 10)
    assert deadline(friday, 2) == datetime(2026, 1, 13, 10)
    assert is_on_time(friday, datetime(2026, 1, 13, 23, 59, 59), 2)
    assert not is_on_time(friday, datetime(2026, 1, 14), 2)
    assert deadline(datetime(2026, 1, 30, 12), 2).date().isoformat() == '2026-02-03'
    assert deadline(datetime(2026, 1, 10, 12), 2).date().isoformat() == '2026-01-13'
    assert parse_date('04/05/2026 10:30')[0].month == 5
    assert parse_date('2026-02-30 10:00:00')[1] == 'invalid'
    assert parse_date('')[1] == 'missing'
    assert levenshtein('swftship', 'swiftship') == 1
    assert resolve_courier(' SWIFTSHIP ')[0] == 'SwiftShip'
    assert resolve_courier('SwftShip')[0] == ''
    assert resolve_courier('SwftShip')[2] == 'SwiftShip'


def main():
    self_checks()
    OUT.mkdir(parents=True, exist_ok=True)
    with (ROOT / 'shipments.csv').open(encoding='utf-8-sig', newline='') as stream:
        raw = list(csv.DictReader(stream))
    with (ROOT / 'sla_reference.csv').open(encoding='utf-8-sig', newline='') as stream:
        sla_rows = list(csv.DictReader(stream))
    sla = {r['service_level']: int(r['sla_business_days']) for r in sla_rows}
    assert len(sla) == len(sla_rows), 'Duplicate SLA lookup keys'
    assert all(n > 0 for n in sla.values()), 'Invalid SLA allowance'
    assert all(r['shipment_id'].strip() for r in raw), 'Missing shipment ID needs review'
    assert set(raw[0]) == {'shipment_id', 'order_id', 'courier', 'service_level',
                            'warehouse', 'destination_country', *DATE_FIELDS, 'status'}

    issues = defaultdict(set)
    details = []

    def flag(issue, row, detail):
        issues[issue].add(row['_source'])
        details.append({'issue': issue, 'source_record': row['_source'],
                        'shipment_id': row['shipment_id'], 'detail': detail})

    parsed = []
    mappings = []
    for name, count in sorted(Counter(r['courier'] for r in raw).items()):
        canonical, method, suggestion, distance = resolve_courier(name)
        mappings.append({'original': name, 'normalized': normalize(name),
                         'canonical': canonical, 'raw_rows': count, 'method': method,
                         'levenshtein_suggestion': suggestion, 'distance_if_unmatched': distance})
    for index, record in enumerate(raw, 1):
        row = dict(record, _source=index)
        row['_courier'] = resolve_courier(row['courier'])[0]
        if not row['_courier']:
            flag('Unknown courier', row, repr(row['courier']))
        elif row['courier'] != row['_courier']:
            flag('Courier alias', row, repr(row['courier']) + ' -> ' + row['_courier'])
        for field in DATE_FIELDS:
            value, fmt = parse_date(row[field])
            row['_' + field] = value
            row['_format_' + field] = fmt
            if fmt in ('missing', 'invalid'):
                flag(fmt.title() + ' ' + field, row, repr(row[field]))
            elif fmt == FORMATS[1]:
                flag('Mixed date formats', row, field + ' parsed explicitly as day/month/year')
        if row['_shipped_at'] and row['_delivered_at'] and row['_delivered_at'] < row['_shipped_at']:
            flag('Delivery before shipping', row, 'Negative elapsed transit time; no timezone information')
        if row['_shipped_at'] and row['_created_at'] and row['_shipped_at'] < row['_created_at']:
            flag('Shipping before creation', row, 'Contradictory sequence')
        if row['status'] == 'delivered' and not row['_delivered_at']:
            flag('Delivered without delivery timestamp', row, 'Cannot determine delivery outcome against SLA')
        if row['status'] == 'cancelled' and row['_shipped_at']:
            flag('Cancelled with shipping timestamp', row, 'Shipping recorded before/alongside cancellation; exclude cancellation')
        if row['status'] not in ('delivered', 'in_transit', 'cancelled'):
            flag('Unknown status', row, row['status'])
        if row['status'] != 'delivered' and row['_delivered_at']:
            flag('Status contradicts delivery timestamp', row, row['status'])
        if row['service_level'] not in sla:
            flag('Unknown service level', row, row['service_level'])
        if row['_delivered_at'] and row['_delivered_at'].weekday() >= 5:
            flag('Weekend delivery', row, 'Retain actual event; compare to business-day deadline')
        if row['_shipped_at'] and row['_delivered_at'] and row['_shipped_at'].strftime('%Y-%m') != row['_delivered_at'].strftime('%Y-%m'):
            flag('Delivery in a later month', row, 'Retain under shipping month')
        parsed.append(row)

    groups = defaultdict(list)
    for row in parsed:
        groups[row['shipment_id']].append(row)
    dispositions = {}
    cleaned = []
    for shipment_id, group in sorted(groups.items()):
        unique = []
        seen = {}
        for row in group:
            signature = tuple(row[k] for k in raw[0])
            if signature in seen:
                flag('Exact duplicate copy', row, 'Same raw fields as source record ' + str(seen[signature]))
                dispositions[row['_source']] = 'exact duplicate copy removed'
            else:
                seen[signature] = row['_source']
                unique.append(row)
        selected = unique[0]
        conflict = False
        if len(unique) > 1:
            stable = ['order_id', '_courier', 'service_level', 'warehouse',
                      'destination_country', '_created_at', '_shipped_at']
            agree = all(len({r[k] for r in unique}) == 1 for k in stable)
            delivered = [r for r in unique if r['status'] == 'delivered' and r['_delivered_at']
                         and r['_shipped_at'] and r['_delivered_at'] >= r['_shipped_at']]
            transit = [r for r in unique if r['status'] == 'in_transit' and not r['delivered_at'].strip()]
            if agree and len(delivered) == 1 and len(delivered) + len(transit) == len(unique):
                selected = delivered[0]
                for row in unique:
                    flag('Consistent status progression', row, 'Use valid delivered record ' + str(selected['_source']) + '; update timestamp unavailable')
                    if row is not selected:
                        dispositions[row['_source']] = 'superseded in-transit record'
            else:
                conflict = True
                for row in unique:
                    flag('Unresolved duplicate conflict', row, 'No defensible single delivered record')
                    dispositions[row['_source']] = 'unresolved duplicate conflict'
        shipped, delivered = selected['_shipped_at'], selected['_delivered_at']
        reasons = []
        if conflict:
            reasons.append('unresolved_duplicate_conflict')
        if not selected['_courier']:
            reasons.append('unknown_courier')
        if selected['service_level'] not in sla:
            reasons.append('unknown_service_level')
        if not shipped:
            reasons.append('missing_or_invalid_shipped_at')
        if not delivered:
            reasons.append('missing_or_invalid_delivered_at')
        if shipped and delivered and delivered < shipped:
            reasons.append('delivery_before_shipping')
        if shipped and selected['_created_at'] and shipped < selected['_created_at']:
            reasons.append('shipping_before_creation')
        status = selected['status']
        if conflict:
            eligibility = 'unresolved'
        elif status == 'cancelled':
            eligibility = 'cancelled'
        elif status == 'in_transit' and not delivered:
            eligibility = 'in_transit'
        elif status != 'delivered':
            eligibility = 'unresolved'
            reasons.append('status_inconsistent_or_unknown')
        elif reasons:
            eligibility = 'unmeasurable_delivered'
        else:
            eligibility = 'eligible_delivered'
        allowed = sla.get(selected['service_level'])
        due = deadline(shipped, allowed) if shipped and allowed else None
        eligible = eligibility == 'eligible_delivered'
        cleaned.append({'shipment_id': shipment_id,
            'order_id': selected['order_id'] if not conflict else '',
            'courier_original': selected['courier'] if not conflict else '',
            'courier': selected['_courier'] if len({r['_courier'] for r in unique}) == 1 else '',
            'service_level': selected['service_level'] if not conflict else '',
            'warehouse': selected['warehouse'] if not conflict else '',
            'destination_country': selected['destination_country'] if not conflict else '',
            'created_at': selected['_created_at'].isoformat(' ') if selected['_created_at'] and not conflict else '',
            'shipped_at': shipped.isoformat(' ') if shipped and not conflict else '',
            'delivered_at': delivered.isoformat(' ') if delivered and not conflict else '',
            'shipping_month': shipped.strftime('%Y-%m') if shipped and len({r['_shipped_at'] for r in unique}) == 1 else '',
            'status': status if not conflict else 'unresolved',
            'sla_business_days': allowed if allowed and not conflict else '',
            'due_date': due.date().isoformat() if due and not conflict else '',
            'eligibility': eligibility,
            'exclusion_reasons': '; '.join(reasons) if not eligible else '',
            'on_time': int(is_on_time(shipped, delivered, allowed)) if eligible else '',
            'on_time_same_time_deadline': int(delivered <= due) if eligible else '',
            'selected_source_record': selected['_source'] if not conflict else '',
            'all_source_records': '; '.join(str(r['_source']) for r in group)})
        if not conflict:
            dispositions[selected['_source']] = 'selected; ' + eligibility

    buckets = defaultdict(list)
    for row in cleaned:
        buckets[(row['courier'], row['shipping_month'])].append(row)
    metric = []
    for (courier, month), rows in sorted(buckets.items()):
        eligible = [r for r in rows if r['eligibility'] == 'eligible_delivered']
        n = len(eligible)
        success = sum(r['on_time'] for r in eligible)
        strict = sum(r['on_time_same_time_deadline'] for r in eligible)
        counts = Counter(r['eligibility'] for r in rows)
        metric.append({'courier': courier, 'shipping_month': month or 'UNASSIGNED',
                       'unique_shipments': len(rows), 'eligible_delivered': n,
                       'on_time': success, 'late': n - success,
                       'on_time_rate_pct': round(100 * success / n, 4) if n else '',
                       'in_transit': counts['in_transit'], 'cancelled': counts['cancelled'],
                       'unmeasurable_delivered': counts['unmeasurable_delivered'],
                       'unresolved': counts['unresolved'],
                       'same_time_deadline_rate_pct': round(100 * strict / n, 4) if n else '',
                       'deadline_sensitive_shipments': success - strict})

    decisions = {
        'Courier alias': 'Map approved case, whitespace and company-name variants to canonical courier; preserve original.',
        'Missing shipped_at': 'Do not infer from creation; exclude from rate and retain in unassigned-month reconciliation.',
        'Missing delivered_at': 'Do not invent delivery; distinguish cancelled, in-transit and unmeasurable delivered records.',
        'Mixed date formats': 'Parse ISO timestamps and DD/MM/YYYY HH:MM explicitly; preserve source precision.',
        'Delivery before shipping': 'Exclude from main rate; no evidence supports correcting timezones or swapping dates.',
        'Delivered without delivery timestamp': 'Exclude from eligible denominator; report as unmeasurable delivered.',
        'Cancelled with shipping timestamp': 'Retain cancellation; exclude from delivery rate regardless of dispatch timestamp.',
        'Exact duplicate copy': 'Remove only the redundant copy; count the shipment once.',
        'Consistent status progression': 'Stable shipment fields agree. Select valid delivered record over in-transit snapshot; this is an assumption, not verified update order.',
        'Weekend delivery': 'Retain observed delivery date. A weekend delivery after Friday deadline is late; do not roll the actual event to Monday.',
        'Delivery in a later month': 'Attribute to shipping month; retain July deliveries of June shipments.',
    }
    source_by_index = {r['_source']: r for r in parsed}
    quality = []
    for issue, indexes in sorted(issues.items()):
        ids = {source_by_index[i]['shipment_id'] for i in indexes}
        quality.append({'issue': issue, 'affected_raw_rows': len(indexes),
                        'affected_unique_shipments': len(ids),
                        'decision_and_reason': decisions.get(issue, 'Flag for review; do not impute unsupported values.'),
                        'shipment_ids': '; '.join(sorted(ids))})
    ledger = [{'source_record': r['_source'], 'shipment_id': r['shipment_id'],
               'disposition': dispositions[r['_source']]} for r in parsed]
    n = sum(r['eligibility'] == 'eligible_delivered' for r in cleaned)
    success = sum(r['on_time'] for r in cleaned if r['on_time'] != '')
    strict = sum(r['on_time_same_time_deadline'] for r in cleaned if r['on_time_same_time_deadline'] != '')
    summary = {'raw_rows': len(raw), 'unique_shipments': len(cleaned),
               'exact_duplicate_copies_removed': sum(v == 'exact duplicate copy removed' for v in dispositions.values()),
               'superseded_in_transit_records': sum(v == 'superseded in-transit record' for v in dispositions.values()),
               'eligibility_counts': dict(Counter(r['eligibility'] for r in cleaned)),
               'on_time': success, 'late': n-success, 'eligible_delivered': n,
               'on_time_rate_pct': 100 * success/n,
               'same_time_deadline_on_time': strict,
               'same_time_deadline_rate_pct': 100 * strict/n,
               'deadline_sensitive_shipments': success-strict,
               'in_transit_by_shipping_month': dict(Counter(r['shipping_month'] or 'UNASSIGNED' for r in cleaned if r['eligibility'] == 'in_transit')),
               'source_sha256': {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                                 for name in ['shipments.csv', 'sla_reference.csv']}}

    # Reconcile original rows, unique shipments, eligibility and result counts.
    assert len(dispositions) == len(raw)
    assert len(raw) == len(cleaned) + summary['exact_duplicate_copies_removed'] + summary['superseded_in_transit_records'], 'Unresolved duplicates require separate reconciliation'
    assert len({r['shipment_id'] for r in cleaned}) == len(cleaned)
    assert sum(r['unique_shipments'] for r in metric) == len(cleaned)
    assert sum(r['eligible_delivered'] for r in metric) == n
    assert sum(r['on_time'] for r in metric) == success
    for row in metric:
        assert row['on_time'] + row['late'] == row['eligible_delivered']
        assert sum(row[k] for k in ['eligible_delivered', 'in_transit', 'cancelled', 'unmeasurable_delivered', 'unresolved']) == row['unique_shipments']
    write_csv('courier_month_metrics.csv', metric)
    write_csv('shipments_cleaned.csv', cleaned)
    write_csv('data_quality_log.csv', quality)
    write_csv('data_quality_details.csv', details)
    write_csv('source_record_audit.csv', ledger)
    write_csv('courier_name_mapping.csv', mappings)
    (OUT / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    make_report(summary, metric, quality, mappings, sla)
    print(json.dumps(summary, indent=2))
    print('Checks passed. Results: ' + str(OUT))


def make_report(summary, metrics, quality, mappings, sla):
    esc = lambda value: html.escape(str(value))

    def table(headers, rows):
        return '<div class="table-wrap"><table><thead><tr>' + ''.join('<th>' + esc(h) + '</th>' for h in headers) + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join('<td>' + esc(v) + '</td>' for v in row) + '</tr>' for row in rows) + '</tbody></table></div>'

    months = sorted({r['shipping_month'] for r in metrics if r['shipping_month'] != 'UNASSIGNED'})
    lookup = {(r['courier'], r['shipping_month']): r for r in metrics}
    matrix = []
    for courier in COURIERS:
        values = [courier]
        for month in months:
            r = lookup.get((courier, month))
            values.append(f"{r['on_time_rate_pct']:.1f}% ({r['on_time']}/{r['eligible_delivered']})" if r and r['eligible_delivered'] else 'N/A')
        matrix.append(values)
    counts = summary['eligibility_counts']
    make_clear_report(summary, metrics, quality, mappings, matrix, months, table, esc)

def make_clear_report(summary, metrics, quality, mappings, matrix, months, table, esc):
    """Present the agreed metric directly; keep supporting detail expandable."""
    counts = summary['eligibility_counts']
    body = '<header><p class="eyebrow">WORKWIZE / DATA &amp; AI INTERN / PART 1</p><h1>On-time delivery results</h1><p>Shipments dispatched from January to June 2026.</p></header>'
    body += '<section class="result"><div><span class="label">Overall on-time rate</span><strong>' + f"{summary['on_time_rate_pct']:.1f}%" + '</strong></div><div><h2>' + f"{summary['on_time']:,} of {summary['eligible_delivered']:,} measurable deliveries arrived on time." + '</h2><p>' + f"The other {summary['late']:,} arrived late. Cancelled, in-transit and delivered shipments with unusable timestamps are excluded from this percentage." + '</p></div></section>'
    body += '<h2>1. Results by courier and month</h2><p><strong>On-time rate = on-time deliveries ÷ measurable deliveries × 100.</strong><br>Each cell shows the percentage, followed by on-time deliveries / measurable deliveries.</p>'
    body += table(['Courier'] + [datetime.strptime(m, '%Y-%m').strftime('%b 2026') for m in months], matrix)
    body += '<p class="note">Example: 96.6% (56/58) means 56 of 58 measurable deliveries were on time. Each shipment belongs to the month it was shipped, even if it arrived the following month.</p>'
    body += '<div class="notice"><strong>June is incomplete.</strong> All 47 shipments still recorded as in transit were shipped in June. They are outside the rate. A 100% result means every measurable completed delivery was on time; it does not establish that every shipment arrived on time. Excluding unfinished deliveries may make performance look better.</div>'
    body += '<h2>2. Which shipments we counted</h2>'
    body += '<p><strong>1,250 original rows − 12 exact copies − 8 replaced in-transit records = 1,230 distinct shipments.</strong><br>A row is a record in the file. A distinct shipment is one unique shipment ID. Multiple rows can describe the same shipment.</p>'
    body += table(['Final group', 'Shipments', 'Included in the rate?', 'Explanation'], [
        ['Delivered with usable timestamps', counts.get('eligible_delivered', 0), 'Yes', f"{summary['on_time']} on time + {summary['late']} late."],
        ['Delivered with unusable timestamps', counts.get('unmeasurable_delivered', 0), 'No', '15 missing delivery dates + 6 missing shipping dates + 10 deliveries recorded before shipping.'],
        ['Still in transit', counts.get('in_transit', 0), 'No', 'No delivery recorded. The file has no confirmed status observation date, so overdue status cannot be established without an assumption.'],
        ['Cancelled', counts.get('cancelled', 0), 'No', 'Excluded under the chosen metric definition.'],
        ['Total distinct shipments', summary['unique_shipments'], '', '1,103 included + 127 excluded. All 1,230 remain in the cleaned dataset.']])
    body += '<h2>3. Rules used in the calculation</h2>'
    body += table(['Rule', 'Our choice'], [
        ['Delivery promise', 'Express: 2 business days. Standard: 5. Economy: 7. Values come from sla_reference.csv.'],
        ['Start of the clock', 'Use shipped_at. Do not use the date the shipment record was created.'],
        ['Business days', 'Count Monday–Friday, starting the day after shipping. Public holidays are not excluded because no holiday calendar was provided.'],
        ['On-time boundary', 'Delivery by the end of the final allowed business day counts as on time. This is our stated interpretation of the SLA.'],
        ['Reporting month', 'Use the shipping month. A June dispatch delivered in July belongs to June.'],
        ['Timestamps', 'Assume timestamps use a common reporting basis because timezones are not supplied. Do not invent timezone corrections.'],
        ['Missing information', 'Do not invent dates or label unknown delivery outcomes as late. Show excluded shipments separately.']])
    body += '<h2>4. Data-quality log: what we found and decided</h2><p><strong>Rows</strong> counts flagged records in the original file. <strong>Shipments</strong> counts different shipment IDs among those records. A shipment may appear in several entries below, so these counts must not be added together.</p>'
    explanations = {
        'Exact duplicate copy': ('Identical records repeated', 'An extra row repeats every field of another record.', 'Remove the extra copy and keep one record for that shipment. This prevents double-counting. The row count here includes only extra copies.'),
        'Consistent status progression': ('Two statuses for the same shipment', 'Eight shipments each have an in-transit record and a valid delivered record. The other shipment details agree.', 'Keep the delivered record; remove the eight in-transit versions. The 16 rows count both versions after exact copies are removed. We assume delivery replaces the earlier state; no update timestamp proves the order.'),
        'Courier alias': ('Different spellings of courier names', 'Names differ in capitalization, spaces or company suffix, for example SWIFTSHIP and SwiftShip.', 'Map approved variations to one courier name and preserve the original. Levenshtein distance suggests matches for unknown names; it never changes them automatically. All observed names matched approved aliases.'),
        'Mixed date formats': ('Delivery dates use two formats', '40 delivery timestamps use day/month/year; the rest use year-month-day.', 'Read both formats explicitly. For example, 04/05/2026 means 4 May. Keep the record if the resulting dates are valid.'),
        'Delivered without delivery timestamp': ('Delivered, but delivery date is missing', 'The status says delivered, but there is no timestamp telling us when it arrived.', 'Exclude these 15 shipments from the rate because we cannot compare arrival with the promised deadline. Keep them in the cleaned data.'),
        'Delivery before shipping': ('Delivery is recorded before dispatch', 'The delivery timestamp is earlier than the shipping timestamp.', 'Exclude these 10 shipments from the rate. There is no evidence to justify swapping dates or changing timezones.'),
        'Missing shipped_at': ('Shipping date is missing', '30 shipments have no dispatch timestamp: 24 cancelled and 6 marked delivered.', 'Exclude them from the rate. Do not substitute the creation date. Keep them under UNASSIGNED in the monthly counts because their shipping month is unknown.'),
        'Missing delivered_at': ('Delivery date is missing across statuses', '121 original rows have no delivery date: 50 cancelled, 56 in transit and 15 delivered. These counts are before duplicate handling.', 'Treat each status separately: cancellations are excluded, in-transit outcomes remain pending, and delivered records without a date cannot be measured. The 15 delivered records are also listed above.'),
        'Cancelled with shipping timestamp': ('Cancelled, but a shipping date exists', '25 distinct shipments are marked cancelled even though dispatch was recorded. This is not necessarily an error.', 'Keep the cancellation status and exclude these shipments from the rate. A shipping timestamp alone does not establish a completed delivery.'),
        'Delivery in a later month': ('Delivery happened in a later month', 'The shipping and delivery months differ. This is a normal event, not an error.', 'Keep the shipment in its shipping month, including June shipments delivered in July. Crossing a month boundary does not itself mean the shipment was late.')
    }
    log = {r['issue']: r for r in quality}
    rows = []
    for issue, (label, finding, action) in explanations.items():
        if issue in log:
            q = log[issue]
            rows.append([label, f"{q['affected_raw_rows']} rows / {q['affected_unique_shipments']} shipments", finding, action])
    for issue, q in log.items():
        if issue not in explanations:
            rows.append([issue, f"{q['affected_raw_rows']} rows / {q['affected_unique_shipments']} shipments", issue, q['decision_and_reason']])
    body += table(['Issue or observation', 'Affected', 'What we found', 'What we did and why'], rows)
    body += '<p class="note">Exact copies and replaced status records are removed only from the analysis. Original source files remain unchanged. Excluded shipments stay in the cleaned dataset.</p>'
    part2_fragment = ROOT / 'part2' / 'results' / 'report_fragment.html'
    if part2_fragment.exists():
        body = body.replace('WORKWIZE / DATA &amp; AI INTERN / PART 1', 'WORKWIZE / DATA &amp; AI INTERN / PARTS 1 &amp; 2')
        body = body.replace('</header>', '<p><a href="#part2">Go to Part 2: charts and operations memo</a></p></header>', 1)
        body += part2_fragment.read_text(encoding='utf-8')
    taxonomy_path = ROOT / 'part3' / 'review' / 'taxonomy_draft.json'
    if taxonomy_path.exists():
        taxonomy = json.loads(taxonomy_path.read_text(encoding='utf-8'))
        body = body.replace('WORKWIZE / DATA &amp; AI INTERN / PARTS 1 &amp; 2', 'WORKWIZE / DATA &amp; AI INTERN / ASSIGNMENT REPORT')
        body = body.replace('<h1>On-time delivery results</h1>', '<h1>Delivery and support analysis</h1>')
        body = body.replace('</header>', '<p><a href="#part3">Go to Part 3: ticket categories</a></p></header>', 1)
        body += '<section id="part3"><hr><p class="eyebrow">PART 3 / TICKET CLASSIFICATION</p><h2>Categories and classification rules</h2><p>Each of the 640 tickets will receive <strong>one category based on the customer’s main request</strong>. The original ticket ID is preserved; quoted emails remain part of the same ticket.</p>'
        body += table(['Category', 'What it covers'], [[c['name'], c['definition']] for c in taxonomy['categories']])
        body += '<p><strong>When topics overlap:</strong> prioritize the action requested. A refund for a late shipment is billing; collecting a broken device after offboarding is a retrieval request. Flag ambiguous cases for review and use Insufficient information when the request cannot be identified.</p>'
        body += '<p><strong>Other correspondence does not mean discard:</strong> supplier invoices and unsubscribe requests may still need action.</p>'
        workflow_path = ROOT / 'part3' / 'workflow' / 'workwize_ticket_classification.json'
        if workflow_path.exists():
            ticket_results = ROOT / 'part3' / 'results' / 'ticket_results_fragment.html'
            status_text = 'Classification completed for all 640 tickets. The exported CSV/JSON is saved in part3/results.' if ticket_results.exists() else 'Configured for all 640 tickets in one run (32 API requests). Input and preparation passed in n8n; validation and export passed offline checks. GPT-4o classification and findings await API credits.'
            body += '<p><strong>Workflow:</strong> read tickets → prepare text → classify with GPT-4o → validate IDs and categories → export CSV/JSON. The workflow includes explanatory Sticky Notes and preserves original ticket text.</p><p class="note">' + status_text + '</p>'
            if ticket_results.exists():
                body += ticket_results.read_text(encoding='utf-8')
        else:
            body += '<p class="note">Categories defined. Workflow validation and classification results are still to be completed.</p>'
        body += '</section>'
    body += '<h2>Supporting details and code</h2><p>The main totals reconcile to the source records. The script checks business-day boundaries, date parsing, courier matching and shipment counts. Courier rates reflect different service and destination mixes; they do not by themselves prove that one courier is better.</p>'
    body += '<details><summary>Monthly counts, including excluded shipments</summary>'
    body += table(['Courier', 'Shipping month', 'Total', 'Measured', 'On time', 'Late', 'In transit', 'Cancelled', 'Unusable dates'], [[r[k] for k in ['courier', 'shipping_month', 'unique_shipments', 'eligible_delivered', 'on_time', 'late', 'in_transit', 'cancelled', 'unmeasurable_delivered']] for r in metrics]) + '</details>'
    body += '<details><summary>Courier-name mapping</summary>' + table(['Original name (quoted to show spaces)', 'Standard name', 'Original rows'], [[repr(r['original']), r['canonical'], r['raw_rows']] for r in mappings]) + '</details>'
    body += '<details><summary>Audit files and how to rerun</summary><p>Inputs: shipments.csv and sla_reference.csv. Run <code>python part1/analyze_shipments.py</code> from the assignment folder. Python 3 is required; the analysis uses only its standard library.</p><ul><li><a href="data_quality_log.csv">Data-quality log</a>: decisions and affected shipment IDs.</li><li><a href="data_quality_details.csv">Issue details</a>: individual observations linked to source records.</li><li><a href="source_record_audit.csv">Source-record audit</a>: what happened to every original record.</li><li><a href="shipments_cleaned.csv">Cleaned shipments</a>: one record per shipment, with its calculation and eligibility.</li></ul><p>Source record 1 means the first data record after the CSV header.</p>' + table(['Input file', 'SHA-256 fingerprint'], summary['source_sha256'].items()) + '</details>'
    body += '<details><summary>Full Python source code</summary><p>Also saved as <a href="../analyze_shipments.py">analyze_shipments.py</a>.</p><pre>' + esc(Path(__file__).read_text(encoding='utf-8')) + '</pre></details>'
    style = '''*{box-sizing:border-box}body{font:16px/1.6 "Segoe UI",Arial,sans-serif;color:#223247;max-width:1250px;margin:40px auto;padding:0 28px 50px;background:#fff}h1{font-size:36px;line-height:1.2;margin:8px 0}h2{font-size:23px;line-height:1.3;margin:34px 0 12px}.eyebrow{font-size:12px;font-weight:700;letter-spacing:1.2px;color:#396cae}.result{display:grid;grid-template-columns:200px 1fr;gap:30px;background:#edf4ff;border-left:5px solid #2876e8;border-radius:6px;padding:26px;margin:28px 0}.result strong{display:block;font-size:52px;line-height:1.2}.result h2{margin:0 0 8px;font-size:23px}.result p{margin:0}.label{font-size:14px}.table-wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px;margin:12px 0 18px}th,td{text-align:left;padding:13px 12px;border-bottom:1px solid #dbe3ed;vertical-align:top}th{background:#edf2f8;font-weight:650}td{overflow-wrap:break-word}tr:nth-child(even){background:#fafbfd}.notice{background:#fff7e7;border-left:4px solid #d39c31;padding:16px 20px;margin:20px 0}.note{font-size:14px;color:#536277}.workflow-shot{margin:22px 0 18px;border:1px solid #dbe3ed;border-radius:8px;padding:14px;background:#fafbfd}.workflow-shot img{display:block;width:100%;height:auto;border:1px solid #dbe3ed;border-radius:6px;background:white}.workflow-shot figcaption{font-size:14px;color:#43566e;margin-top:10px}details{border:1px solid #dbe3ed;border-radius:6px;margin:12px 0;padding:14px 18px}summary{cursor:pointer;font-weight:600}a{color:#145ab3}pre{font:12px/1.5 Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere;background:#f5f7fa;padding:16px}code{overflow-wrap:anywhere}details td{overflow-wrap:anywhere}@media(max-width:700px){body{padding:0 16px;margin-top:24px}.result{grid-template-columns:1fr;gap:12px}h1{font-size:29px}table{min-width:660px}}@media print{body{margin:0;font-size:10pt;max-width:none;padding:0}h2{break-after:avoid}tr{break-inside:avoid}table{font-size:8pt}.table-wrap{overflow:visible}.result{padding:16px}pre{font-size:7pt}.workflow-shot{break-inside:avoid}}'''
    report_title = 'Workwize | Parts 1 and 2' if part2_fragment.exists() else 'Workwize | Part 1 results'
    if taxonomy_path.exists():
        report_title = 'Workwize | Assignment report'
    (OUT / 'part1_report.html').write_text('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' + report_title + '</title><style>' + style + '</style></head><body>' + body + '</body></html>', encoding='utf-8')


if __name__ == '__main__':
    main()
