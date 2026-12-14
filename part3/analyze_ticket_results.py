"""Build Task 3 result charts from the n8n classification export."""
from pathlib import Path
from datetime import datetime
from collections import Counter, defaultdict
import csv
import html

BASE = Path(__file__).resolve().parent
RESULTS = BASE / 'results'
SOURCE = RESULTS / 'classified_tickets_Madiai.csv'


def esc(value):
    return html.escape(str(value), quote=True)


def pct(part, total):
    return (part / total * 100) if total else 0


def parse_month(value):
    value = (value or '').strip()
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d', '%d/%m/%Y %H:%M',
                '%d/%m/%Y %H:%M:%S', '%d/%m/%Y'):
        try:
            return datetime.strptime(value, fmt).strftime('%Y-%m')
        except ValueError:
            pass
    return 'Missing'


def normalize_channel(value):
    clean = (value or '').strip().lower()
    return {
        'email': 'Email',
        'chat': 'Chat',
        'portal': 'Portal',
        'web_form': 'Web form',
        '': 'Missing'
    }.get(clean, (value or '').strip() or 'Missing')


def normalize_priority(value):
    clean = (value or '').strip().lower()
    return {
        '1': 'P1',
        'p1': 'P1',
        'urgent': 'P1',
        '2': 'P2',
        'p2': 'P2',
        'high': 'High',
        '3': 'P3',
        'p3': 'P3',
        'normal': 'Normal',
        'low': 'Low',
        '': 'Missing'
    }.get(clean, (value or '').strip() or 'Missing')


def svg_barh(title, rows, filename, color='#2563eb', review_counts=None):
    width = 980
    left = 280
    top = 62
    row_h = 30
    chart_w = 580
    height = top + len(rows) * row_h + 45
    max_value = max((value for _, value in rows), default=1)
    pieces = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="{esc(title)}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<g font-family="Segoe UI, Arial, sans-serif">',
        f'<text x="24" y="30" font-size="20" fill="#223247" font-weight="650">{esc(title)}</text>'
    ]
    for i, (label, value) in enumerate(rows):
        y = top + i * row_h
        bar_w = chart_w * value / max_value if max_value else 0
        pieces.append(f'<text x="{left - 14}" y="{y + 17}" font-size="13" fill="#223247" text-anchor="end">{esc(label)}</text>')
        pieces.append(f'<rect x="{left}" y="{y}" width="{chart_w}" height="18" rx="3" fill="#edf2f8"/>')
        pieces.append(f'<rect x="{left}" y="{y}" width="{bar_w:.1f}" height="18" rx="3" fill="{color}"/>')
        if review_counts:
            review = review_counts.get(label, 0)
            review_w = chart_w * review / max_value if max_value else 0
            pieces.append(f'<rect x="{left}" y="{y}" width="{review_w:.1f}" height="18" rx="3" fill="#d94841"/>')
        pieces.append(f'<text x="{left + chart_w + 14}" y="{y + 17}" font-size="13" fill="#223247">{value}</text>')
    if review_counts:
        pieces.append(f'<rect x="{left}" y="{height - 28}" width="14" height="14" fill="#d94841"/>')
        pieces.append(f'<text x="{left + 22}" y="{height - 16}" font-size="13" fill="#536277">Needs review</text>')
    pieces.append('</g></svg>')
    (RESULTS / filename).write_text(''.join(pieces), encoding='utf-8')


def svg_stacked_months(rows, filename):
    months = ['2026-01', '2026-02', '2026-03', '2026-04', '2026-05', '2026-06', 'Missing']
    cat_counts = Counter(row['category_name'] for row in rows)
    top = [cat for cat, _ in cat_counts.most_common(6)]
    buckets = top + ['Other']
    colors = ['#2563eb', '#167d8d', '#b56808', '#8045b7', '#64748b', '#d94841', '#94a3b8']
    by_month = {month: Counter() for month in months}
    for row in rows:
        month = row['month']
        category = row['category_name'] if row['category_name'] in top else 'Other'
        by_month[month][category] += 1
    width, height = 980, 430
    left, top_y, chart_h, bar_w = 72, 70, 260, 80
    gap = 38
    max_total = max(sum(by_month[m].values()) for m in months)
    pieces = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="Tickets by month and category">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<g font-family="Segoe UI, Arial, sans-serif">',
        '<text x="24" y="30" font-size="20" fill="#223247" font-weight="650">Tickets by month and category</text>'
    ]
    for i, month in enumerate(months):
        x = left + i * (bar_w + gap)
        y_base = top_y + chart_h
        running = 0
        for bucket, color in zip(buckets, colors):
            value = by_month[month][bucket]
            h = chart_h * value / max_total if max_total else 0
            y = y_base - running - h
            if h:
                pieces.append(f'<rect x="{x}" y="{y:.1f}" width="{bar_w}" height="{h:.1f}" fill="{color}"><title>{esc(month)} {esc(bucket)}: {value}</title></rect>')
            running += h
        pieces.append(f'<text x="{x + bar_w / 2}" y="{y_base + 22}" font-size="12" fill="#223247" text-anchor="middle">{esc(month.replace("2026-", ""))}</text>')
        pieces.append(f'<text x="{x + bar_w / 2}" y="{y_base - running - 8:.1f}" font-size="12" fill="#223247" text-anchor="middle">{sum(by_month[month].values())}</text>')
    legend_x, legend_y = 72, 372
    for i, (bucket, color) in enumerate(zip(buckets, colors)):
        x = legend_x + (i % 4) * 220
        y = legend_y + (i // 4) * 24
        pieces.append(f'<rect x="{x}" y="{y}" width="13" height="13" fill="{color}"/>')
        pieces.append(f'<text x="{x + 20}" y="{y + 12}" font-size="12" fill="#43566e">{esc(bucket)}</text>')
    pieces.append('</g></svg>')
    (RESULTS / filename).write_text(''.join(pieces), encoding='utf-8')


def svg_small_distribution(title, counter, filename, order=None):
    rows = [(key, counter[key]) for key in (order or [k for k, _ in counter.most_common()])]
    svg_barh(title, rows, filename, color='#167d8d')


def table(headers, rows):
    body = ''.join('<tr>' + ''.join(f'<td>{esc(cell)}</td>' for cell in row) + '</tr>' for row in rows)
    head = ''.join(f'<th>{esc(h)}</th>' for h in headers)
    return f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def main():
    RESULTS.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(SOURCE.open(encoding='utf-8-sig')))
    if len(rows) != 640:
        raise SystemExit(f'Expected 640 rows, found {len(rows)}')
    if len({row['ticket_id'] for row in rows}) != len(rows):
        raise SystemExit('Duplicate ticket_id values in classification export')

    for row in rows:
        row['month'] = parse_month(row['created_at'])
        row['channel_clean'] = normalize_channel(row['channel'])
        row['priority_clean'] = normalize_priority(row['priority'])
        row['needs_review_bool'] = row['needs_review'].strip().lower() == 'true'

    category_counts = Counter(row['category_name'] for row in rows)
    review_counts = Counter(row['category_name'] for row in rows if row['needs_review_bool'])
    channel_counts = Counter(row['channel_clean'] for row in rows)
    priority_counts = Counter(row['priority_clean'] for row in rows)
    month_counts = Counter(row['month'] for row in rows)

    svg_barh('Ticket categories selected by GPT-4o', category_counts.most_common(), '01_ticket_category_distribution.svg')
    svg_barh('Tickets needing review', category_counts.most_common(), '02_ticket_review_flags.svg', color='#9fb6d8', review_counts=review_counts)
    svg_stacked_months(rows, '03_ticket_monthly_mix.svg')
    svg_small_distribution('Tickets by input channel', channel_counts, '04_ticket_channels.svg',
                           ['Email', 'Portal', 'Chat', 'Web form', 'Missing'])

    summary_rows = [[
        len(rows),
        len(rows) - sum(row['needs_review_bool'] for row in rows),
        sum(row['needs_review_bool'] for row in rows),
        f"{pct(sum(row['needs_review_bool'] for row in rows), len(rows)):.1f}%",
        month_counts['Missing'],
        channel_counts['Missing'],
        priority_counts['Missing']
    ]]
    fragment = [
        '<style>.p3-chart{margin:28px 0 34px;border:1px solid #dbe3ed;border-radius:8px;padding:20px}.p3-chart h3{margin:0 0 12px;font-size:20px}.p3-chart svg{display:block;width:100%;height:auto}.p3-chart figcaption{font-size:14px;color:#43566e;margin-top:10px}.p3-summary{border-left:4px solid #2876e8;background:#f5f8fd;padding:16px 22px;margin:28px 0}</style>',
        '<section id="part3-results"><p class="eyebrow">PART 3 / N8N CLASSIFICATION RESULTS</p><h2>Ticket-classification output</h2>',
        '<p>The n8n workflow classified all 640 tickets and preserved the original ticket IDs. The plots below use the exported CSV from the workflow.</p>',
        '<div class="p3-summary"><p><strong>Main result:</strong> 596 tickets were classified without review and 44 were flagged for review. Most review cases are the Insufficient information category.</p><p><strong>Automate first: Delivery delays and tracking.</strong> It is the largest category, with <strong>77 tickets (12.0% of all tickets)</strong>.</p><p><strong>Proposed next step:</strong> connect courier tracking data to send automatic shipment-status updates and delivery estimates when available. Escalate stalled shipments to a person for investigation. This could reduce routine tracking enquiries and let the operations team focus on delivery problems.</p><p><strong>Second priority: Return and retrieval requests.</strong> This category has <strong>76 tickets (11.9% of all tickets)</strong>, almost as many as delivery delays and tracking. Start by automating the collection of device details, pickup address and preferred collection date through a standard form, then send return instructions and booking confirmations once a pickup is confirmed. This could reduce back-and-forth messages. Send unusual requests and cases needing review to a person.</p><p class="note">These are proposed extensions; the current n8n workflow classifies tickets only. Unclear and review-flagged tickets should go to manual triage.</p></div>',
        '<figure class="p3-chart"><h3>1. Category distribution</h3>' + (RESULTS / '01_ticket_category_distribution.svg').read_text(encoding='utf-8') + '<figcaption>Delivery delays and retrieval requests are the two largest groups, followed by other correspondence and delivery-change requests.</figcaption></figure>',
        '<figure class="p3-chart"><h3>2. Review flags</h3>' + (RESULTS / '02_ticket_review_flags.svg').read_text(encoding='utf-8') + '<figcaption>The model flags 44 tickets for review; 40 are Insufficient information, which is the expected safety valve for unclear messages.</figcaption></figure>',
        '<figure class="p3-chart"><h3>3. Input channels</h3>' + (RESULTS / '04_ticket_channels.svg').read_text(encoding='utf-8') + '<figcaption>Email is the largest normalized channel. Missing channel values remain visible as a data-quality issue.</figcaption></figure>',
        '<p class="note">Channel and priority labels were normalized only for reporting. The exported classification file keeps the raw values, category, reason, review flag and model response ID for every ticket.</p>',
        '</section>'
    ]
    (RESULTS / 'ticket_results_fragment.html').write_text(''.join(fragment), encoding='utf-8')
    with (RESULTS / 'ticket_category_summary.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['category_name', 'tickets', 'share_of_total_pct', 'needs_review'])
        for name, count in category_counts.most_common():
            writer.writerow([name, count, f'{pct(count, len(rows)):.1f}', review_counts[name]])
    print(f'Created Task 3 result charts from {SOURCE}')


if __name__ == '__main__':
    main()
