"""Build Part 2 charts and memo from Part 1's cleaned data. Standard library only.

Run after Part 1: python part2/analyze_delivery_impact.py
Writes standalone SVG charts, supporting CSVs and the report section, then
regenerates the existing HTML report with Parts 1 and 2 together.
"""
from pathlib import Path
from datetime import date, timedelta
from collections import defaultdict, Counter
from statistics import mean, median
import csv
import html
import json
import hashlib
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'part2' / 'results'
PART1 = ROOT / 'part1' / 'results'
COURIERS = ['NordPost', 'Parcelo', 'RoyalLink', 'SwiftShip']
COLORS = {'NordPost': '#167d8d', 'Parcelo': '#2563eb', 'RoyalLink': '#b56808', 'SwiftShip': '#8045b7'}
MONTHS = [f'2026-{m:02d}' for m in range(1, 7)]
LABELS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun']
esc = lambda x: html.escape(str(x))


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def write_csv(name, rows):
    with (OUT / name).open('w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def late_days(due_date, delivered_date):
    """Date-based lateness after SLA due date, clipped at zero.

    Count weekdays strictly after due date through delivery date, inclusive.
    Calendar days are also retained: a Saturday delivery after Friday's due
    date is late, with 0 business days and 1 calendar day after the due date.
    This measures lateness, not transit time, financial loss or employee downtime.
    """
    due, arrived = date.fromisoformat(due_date), date.fromisoformat(delivered_date)
    calendar = max(0, (arrived - due).days)
    business = sum((due + timedelta(days=i)).weekday() < 5 for i in range(1, calendar + 1))
    return business, calendar


def table(headers, rows):
    return '<div class="table-wrap"><table><thead><tr>' + ''.join(f'<th>{esc(h)}</th>' for h in headers) + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join(f'<td>{esc(v)}</td>' for v in row) + '</tr>' for row in rows) + '</tbody></table></div>'


def text(x, y, value, size=14, color='#223247', anchor='start', weight=400):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{anchor}" font-weight="{weight}">{esc(value)}</text>'


def line(x1, y1, x2, y2, color='#dce3ed', width=1, dash=''):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{width}"' + (f' stroke-dasharray="{dash}"' if dash else '') + '/>'


def svg(title, description, content, height=400):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 {height}" role="img" aria-label="{esc(title)}"><title>{esc(title)}</title><desc>{esc(description)}</desc><rect width="960" height="{height}" fill="white"/><g font-family="Segoe UI, Arial, sans-serif">{content}</g></svg>'


def trend_chart(series, colors, title):
    content = text(70, 25, 'On-time deliveries (%)', size=13, color='#536277')
    x0, x1, top, bottom = 70, 900, 90, 345
    xs = [x0 + i * (x1 - x0) / 5 for i in range(6)]
    for i, name in enumerate(series):
        lx = 70 + i * 210
        content += line(lx, 53, lx+23, 53, colors[name], 3) + text(lx+30, 58, name, 13)
    for value in range(0, 101, 20):
        y = bottom - (bottom - top) * value / 100
        content += line(x0, y, x1, y) + text(x0-14, y+5, value, 13, anchor='end')
    content += line(xs[-1], top, xs[-1], bottom, '#b8c3d3', 1, '4 4')
    for x, label in zip(xs, LABELS):
        content += text(x, bottom+27, label, 14, anchor='middle')
    for name, points in series.items():
        ys = [bottom - (bottom-top)*p['rate']/100 for p in points]
        content += '<polyline fill="none" stroke="' + colors[name] + '" stroke-width="3" points="' + ' '.join(f'{x},{y}' for x,y in zip(xs,ys)) + '"/>'
        for x, y, point, label in zip(xs, ys, points, LABELS):
            tip = f"{name}, {label}: {point['rate']:.1f}% ({point['on']}/{point['n']})"
            content += f'<circle cx="{x}" cy="{y}" r="5" fill="{colors[name]}" stroke="white" stroke-width="1.5"><title>{esc(tip)}</title></circle>'
    content += text(900, 393, 'June: unfinished shipments excluded', 12, color='#6c5a35', anchor='end')
    return svg(title, 'Monthly percentages, from 0 to 100. Hover points for counts. June excludes in-transit shipments.', content, 410)


def main():
    assert late_days('2026-01-09', '2026-01-12') == (1, 3)
    assert late_days('2026-01-09', '2026-01-10') == (0, 1)
    assert late_days('2026-01-09', '2026-01-09') == (0, 0)
    assert late_days('2026-01-09', '2026-01-08') == (0, 0)
    OUT.mkdir(parents=True, exist_ok=True)
    original_summary = json.loads((PART1 / 'summary.json').read_text())
    for name, fingerprint in original_summary['source_sha256'].items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == fingerprint, 'Sources changed: rerun Part 1 first.'
    shipments = read_csv(PART1 / 'shipments_cleaned.csv')
    measured = []
    for r in shipments:
        if r['eligibility'] != 'eligible_delivered':
            continue
        business, calendar = late_days(r['due_date'], r['delivered_at'][:10])
        measured.append(dict(r, late=int(r['on_time']) == 0,
                             business_days_late=business, calendar_days_late=calendar))
    late = [r for r in measured if r['late']]
    assert len(measured) == original_summary['eligible_delivered']
    assert len(late) == original_summary['late']
    assert all((r['calendar_days_late'] > 0) == r['late'] for r in measured)
    assert all(r['business_days_late'] == 0 for r in measured if not r['late'])
    rows = []
    for courier in COURIERS:
        all_rows = [r for r in shipments if r['courier'] == courier]
        eligible = [r for r in measured if r['courier'] == courier]
        delays = [r for r in eligible if r['late']]
        n, failures = len(eligible), len(delays)
        status = Counter(r['eligibility'] for r in all_rows)
        values = [r['business_days_late'] for r in delays]
        rows.append({'courier': courier, 'total_shipments': len(all_rows),
                     'measurable_deliveries': n, 'on_time': n-failures, 'late': failures,
                     'late_rate_pct': 100*failures/n, 'in_transit': status['in_transit'],
                     'cancelled': status['cancelled'], 'unusable_dates': status['unmeasurable_delivered'],
                     'mean_business_days_late_among_late': mean(values) if values else '',
                     'median_business_days_late_among_late': median(values) if values else '',
                     'max_business_days_late': max(values) if values else '',
                     'mean_calendar_days_late_among_late': mean(r['calendar_days_late'] for r in delays) if delays else '',
                     'total_business_days_late': sum(values),
                     'business_days_late_per_measurable_delivery': sum(values)/n})
    assert sum(r['late'] for r in rows) == len(late)
    assert sum(r['total_shipments'] for r in rows) == len(shipments)
    assert sum(r['total_business_days_late'] for r in rows) == sum(r['business_days_late'] for r in late)
    write_csv('courier_delay_summary.csv', rows)
    write_csv('measured_shipment_delays.csv', [{k:r[k] for k in ['shipment_id','courier','service_level','destination_country','shipping_month','due_date','delivered_at','late','business_days_late','calendar_days_late']} for r in measured])

    # Save the diagnostic groups, including counts, so memo claims are traceable.
    groups = defaultdict(list)
    for r in measured:
        groups[(r['courier'],r['destination_country'],r['service_level'],r['shipping_month'])].append(r)
    diagnostics = []
    for (courier,country,service,month), group in sorted(groups.items()):
        on = sum(not r['late'] for r in group)
        diagnostics.append({'courier':courier,'destination_country':country,'service_level':service,
                            'shipping_month':month,'measurable_deliveries':len(group),'on_time':on,
                            'late':len(group)-on,'on_time_rate_pct':100*on/len(group)})
    write_csv('service_destination_month.csv', diagnostics)

    def point(group):
        on = sum(not r['late'] for r in group)
        return {'on':on, 'n':len(group), 'rate':100*on/len(group)}

    series = {c:[point([r for r in measured if r['courier']==c and r['shipping_month']==m]) for m in MONTHS] for c in COURIERS}
    charts = {'01_monthly_on_time': trend_chart(series,COLORS,'Monthly on-time delivery rate by courier')}

    # Late count chart: same courier order and colors across visuals.
    content = text(165,28,'Late delivered shipments (count)',13,color='#536277') + text(715,28,'Late / measured',13,color='#536277')
    for tick in range(0,61,10):
        x=165+tick*8
        content += line(x,48,x,285) + text(x,312,tick,13,anchor='middle')
    for i,r in enumerate(rows):
        y=65+i*60
        content += text(145,y+24,r['courier'],15,anchor='end')
        content += f'<rect x="165" y="{y}" width="{r["late"]*8}" height="32" fill="{COLORS[r["courier"]]}" rx="3"/>'
        content += text(174+r['late']*8,y+23,r['late'],15,weight=600)
        content += text(715,y+23,f"{r['late']} / {r['measurable_deliveries']} ({r['late_rate_pct']:.1f}%)",15)
    charts['02_late_deliveries'] = svg('Late delivery counts and rates','Late deliveries among measurable completed shipments. Counts and denominators are printed alongside each courier.',content,335)

    content = text(165,28,'Mean business days after the SLA due date',13,color='#536277') + text(680,28,'Late shipments',13,color='#536277')
    for tick in [0,0.5,1,1.5,2]:
        x=165+tick*215
        content += line(x,48,x,285) + text(x,312,f'{tick:g}',13,anchor='middle')
    for i,r in enumerate(rows):
        y=65+i*60
        content += text(145,y+24,r['courier'],15,anchor='end')
        if r['late']:
            value=r['mean_business_days_late_among_late']
            content += f'<rect x="165" y="{y}" width="{value*215}" height="32" fill="{COLORS[r["courier"]]}" rx="3"/>'
            content += text(177+value*215,y+23,f'{value:.2f}',15,weight=600)
        else:
            content += text(177,y+23,'N/A — no late deliveries',15,color='#536277')
        content += text(710,y+23,r['late'],15,anchor='middle')
    charts['03_delay_severity'] = svg('Average delay among late deliveries','Mean business days late conditional on a delivery being late. NordPost has no late deliveries, so its mean is not applicable.',content,335)

    statuses=[('on_time','On time','#2479a4'),('late','Late','#b95740'),('in_transit','In transit','#e4b552'),('cancelled','Cancelled','#8894a4'),('unusable_dates','Unusable dates','#cab9db')]
    content=''
    for i,(_,label,color) in enumerate(statuses):
        x=40+i*180
        content+=f'<rect x="{x}" y="15" width="13" height="13" fill="{color}"/>'+text(x+21,27,label,13)
    for i,r in enumerate(rows):
        y=65+i*58
        content+=text(145,y+23,r['courier'],15,anchor='end')
        x=165
        for key,label,color in statuses:
            count=r[key]
            w=count/r['total_shipments']*635
            content+=f'<rect x="{x}" y="{y}" width="{w}" height="31" fill="{color}"><title>{esc(r["courier"])}: {label}, {count} / {r["total_shipments"]}</title></rect>'
            x+=w
        content+=text(820,y+23,f"n = {r['total_shipments']}",14)
    for tick in [0,25,50,75,100]:
        content+=text(165+tick*6.35,315,f'{tick}%',13,anchor='middle')
    charts['04_outcome_coverage']=svg('Outcomes across all distinct shipments','Each bar contains every distinct shipment for that courier, including excluded records. Exact counts are in the table below.',content,335)

    country_series={country:[point([r for r in measured if r['courier']=='Parcelo' and r['destination_country']==code and r['shipping_month']==m]) for m in MONTHS] for country,code in [('Germany','DE'),('Belgium','BE'),('France','FR'),('Netherlands','NL')]}
    charts['05_parcelo_destinations']=trend_chart(country_series,{'Germany':'#2563eb','Belgium':'#64748b','France':'#167d8d','Netherlands':'#b56808'},'Parcelo on-time performance by destination')
    for name,chart in charts.items():
        (OUT/(name+'.svg')).write_text(chart,encoding='utf-8')

    def figure(name,title,caption):
        return f'<figure class="p2-chart"><h3>{esc(title)}</h3>{charts[name]}<figcaption>{caption}</figcaption></figure>'

    fragments = ['<section id="part2"><hr><p class="eyebrow">PART 2 / VISUALS AND OPERATIONS MEMO</p><h2>Delivery reliability and the size of delays</h2><p>All charts use the Part 1 cleaning rules and shipping-month cohorts. Delay calculations use the agreed end-of-day deadline. No public holidays are excluded.</p>']
    fragments.append(figure('01_monthly_on_time','1. How on-time delivery changed','Parcelo’s on-time rate falls from <strong>96.6% in January to 74.0% in June</strong>, excluding unfinished shipments.'))
    fragments.append(figure('02_late_deliveries','2. Where late deliveries occurred','SwiftShip has the most late deliveries: <strong>56 (17.3%)</strong>, followed by Parcelo with <strong>54 (12.9%)</strong>.'))
    fragments.append(figure('03_delay_severity','3. How long late deliveries were delayed','Among late deliveries, <strong>Parcelo has the longest average delay: 1.52 business days</strong>, versus 1.09 for SwiftShip and 1.00 for RoyalLink.'))
    fragments.append(figure('05_parcelo_destinations','4. Parcelo: the decline is concentrated in Germany','Parcelo’s Germany on-time rate drops from <strong>97.9% in January–March to 48.3% in April–June</strong>; its other destinations stay above 90% in April–June.'))
    country_table=[]
    for name,points in country_series.items():
        country_table.append([name]+[f"{p['rate']:.1f}% ({p['on']}/{p['n']})" for p in points])
    fragments.append('<details><summary>Destination chart values and service-level checks</summary>'+table(['Parcelo destination']+LABELS,country_table))
    fragments.append('<p>The Germany decline is also present within service levels, so it cannot be explained solely by a shift between Express, Standard and Economy. Samples are small and route details beyond country are unavailable.</p>')
    service_check=[]
    for service in ['Express','Standard','Economy']:
        result=[service]
        for end in [False,True]:
            g=[r for r in measured if r['courier']=='Parcelo' and r['destination_country']=='DE' and r['service_level']==service and (r['shipping_month']>='2026-04')==end]
            p=point(g)
            result.append(f"{p['rate']:.1f}% ({p['on']}/{p['n']})")
        service_check.append(result)
    fragments.append(table(['Parcelo to Germany','Jan–Mar on time','Apr–Jun on time'],service_check))
    swift=[]
    for service in ['Express','Standard','Economy']:
        g=[r for r in measured if r['courier']=='SwiftShip' and r['service_level']==service]
        p=point(g)
        swift.append([service,p['n'],p['n']-p['on'],f"{100-p['rate']:.1f}%"])
    fragments.append(table(['SwiftShip service','Measured deliveries','Late','Late rate'],swift)+'</details>')

    memo = '''<article class="p2-memo"><h2>Operations memo</h2>
<p><strong>88.8% of measurable deliveries arrived on time.</strong> Three priorities:</p>
<ul><li><strong>Parcelo to Germany:</strong> on-time performance fell from 97.9% in January–March to 48.3% in April–June. Review courier exceptions on this route and agree corrective actions.</li>
<li><strong>Parcelo’s longer delays:</strong> late deliveries average 1.52 business days late, compared with 1.09 for SwiftShip and 1.00 for RoyalLink. Investigate prolonged delays and track their duration alongside the on-time rate.</li>
<li><strong>SwiftShip Express:</strong> 37 of 89 deliveries were late (41.6%). Check dispatch cutoffs and service execution against the two-business-day promise.</li></ul>
<p>Track weekly on-time rates and average days late for these groups. Refresh the 47 pending June shipments and resolve the 31 delivered shipments with unusable dates before drawing final conclusions about June.</p></article>'''
    fragments.append(memo)
    fragments.append('<details><summary>Part 2 calculations and source code</summary><p>Run <code>python part2/analyze_delivery_impact.py</code> after Part 1. The script uses the cleaned shipment records, exports the chart data and SVG files to part2/results, and updates this report. Supporting data: courier_delay_summary.csv, measured_shipment_delays.csv and service_destination_month.csv. Delay tests cover deadline equality, early delivery and weekends. Counts reconcile to Part 1.</p><pre>'+esc(Path(__file__).read_text(encoding='utf-8'))+'</pre></details></section>')
    style='<style>.p2-chart{margin:28px 0 34px;border:1px solid #dbe3ed;border-radius:8px;padding:20px}.p2-chart h3{margin:0 0 12px;font-size:20px}.p2-chart svg{display:block;width:100%;height:auto}.p2-chart figcaption{font-size:14px;color:#43566e;margin-top:10px}.p2-memo{border-left:4px solid #2876e8;background:#f5f8fd;padding:6px 24px 20px;margin:32px 0}#part2 hr{border:0;border-top:2px solid #cdd9e8;margin:44px 0 30px}@media print{.p2-chart{break-inside:avoid}.p2-chart h3{break-after:avoid}}</style>'
    (OUT/'report_fragment.html').write_text(style+''.join(fragments),encoding='utf-8')
    (OUT/'operations_memo.html').write_text('<!doctype html><html lang="en"><meta charset="utf-8"><title>Workwize operations memo</title><style>body{font:16px/1.55 Arial,sans-serif;max-width:850px;margin:40px auto;padding:20px}h2{font-size:26px}</style>'+memo+'</html>',encoding='utf-8')
    # Rebuild Part 1 report to include this section, retaining the established URL.
    subprocess.run([sys.executable,str(ROOT/'part1'/'analyze_shipments.py')],check=True,capture_output=True)
    print(json.dumps(rows,indent=2))
    print('Part 2 completed; four charts and memo added to the existing report.')


if __name__ == '__main__':
    main()
