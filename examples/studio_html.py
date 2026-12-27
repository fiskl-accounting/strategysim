"""Self-contained browser report. Only numeric ledgers and validated names enter JS."""
from html import escape
import json


def render(profile, experiment, summary, rows):
    baseline = experiment["baseline"]
    names = [s for s in experiment["strategies"] if s != baseline]
    keys = ("value_score", "contribution", "mrr")
    data = {name: [[row[name]["seed"], *(row[name][k]-row[baseline][k] for k in keys)]
                   for row in rows] for name in names}
    selected = " selected" if summary.get("metric") == "cash" else ""
    options = "".join(f"<option>{escape(n)}</option>" for n in names)
    table = ""
    for name, r in summary["outcomes"].items():
        table += (f"<tr><th>{escape(name)}{' • baseline' if name == baseline else ''}</th>"
                  f"<td>${r['value_score']:,.0f}</td><td>${r['contribution']:,.0f}</td>"
                  f"<td>${r['mrr']:,.0f}</td><td>{r['waiting']:,.0f}</td><td>{r['insolvent']}</td></tr>")
    inputs = escape(json.dumps(dict(profile=profile, experiment=experiment), indent=2))
    context = extra = ""
    caveat = "Current acquisition terms are known each quarter. Booked staffing uses the opening queue as a proxy for authorisation."
    if summary.get("model") == "portfolio":
        context = f'<p>Leading mean {summary["metric"]} · {escape(summary["winner"])} · Rival response {experiment["response"]:g}</p>'
        extra = '<details open><summary>Mean results by country and customer segment</summary><div class="scroll"><table><tr><th>Plan</th><th>Country</th><th>Segment</th><th>Acquisition</th><th>Active</th><th>Waiting</th><th>MRR</th></tr>'
        for row in summary["breakdown"]:
            extra += (f'<tr><th>{escape(row["strategy"])}</th><td>{escape(row["region"])}</td>'
                      f'<td>{escape(row["segment"])}</td><td>${row["acquisition"]:,.0f}</td>'
                      f'<td>{row["active"]:,.1f}</td><td>{row["waiting"]:,.1f}</td><td>${row["mrr"]:,.0f}</td></tr>')
        extra += '</table></div></details>'
        caveat = "Segment economics and rival behaviour are illustrative. Onboarding buys fractional capacity each month."
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(experiment['title'])} · StrategySim</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f2f6fa;color:#152f47;font:16px/1.55 system-ui}}
main{{max-width:1060px;margin:auto;padding:32px 4%}}header,.row{{display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap}}
header{{font-weight:700;color:#075fbe;border-bottom:1px solid #cbdcea;padding-bottom:16px}}
h1{{font-size:clamp(26px,4vw,39px);line-height:1.2;letter-spacing:-.04em;margin:30px 0 8px}}
h2{{font-size:18px;margin:0}}p,small,label,footer{{color:#465f76}}p{{margin:6px 0 20px}}
section,details{{background:white;border:1px solid #d6e1eb;border-radius:15px;margin:18px 0;padding:22px}}
select,button{{font:inherit;padding:6px 10px;border:1px solid #b5ccdf;background:white;color:#134776;border-radius:8px;max-width:100%}}
button,summary,select{{cursor:pointer}}strong{{display:block;font-size:clamp(18px,3vw,27px);letter-spacing:-.03em}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:12px;margin:20px 0;background:#eef6ff;padding:15px;border-radius:10px}}
svg{{width:100%;display:block}}#detail{{font-variant-numeric:tabular-nums}}input{{width:100%;accent-color:#075fbe}}
.scroll{{overflow:auto}}table{{width:100%;border-collapse:collapse;white-space:nowrap;font-size:14px}}
td,th{{text-align:right;padding:10px;border-bottom:1px solid #e1ebf3}}th:first-child{{text-align:left}}
summary{{font-weight:bold}}footer{{font-size:13px}}pre{{white-space:pre-wrap;overflow-wrap:anywhere}}
@media print{{body{{background:white;font-size:12px}}main{{padding:0}}button,input{{display:none}}section{{break-inside:avoid}}}}
</style><main><header>StrategySim &nbsp; / &nbsp; {escape(profile['business'])}
<button onclick="window.print()">Print / Save PDF</button></header>
<h1>{escape(experiment['title'])}</h1>{context}
<p>{len(rows):,} matched markets · 36 months · USD · Simulation with assumed inputs</p>
<section><div class="row"><label>Compare <select id="choice">{options}</select> with <b>{baseline}</b></label>
<select aria-label="Metric" id="metric"><option>Business score</option><option{selected}>Cash contribution</option>
<option>Final monthly revenue</option></select></div>
<div id="stats" class="stats"></div>
<h2>Change from baseline across markets</h2>
<small>Sorted from worst to best. Orange indicates a loss and teal a gain. Move the slider to inspect a market.</small>
<svg id="plot" viewBox="0 0 900 175" role="img" aria-label="Paired changes sorted by outcome"></svg>
<input id="rank" aria-label="Market rank" type="range" min="0" max="{len(rows)-1}" value="{len(rows)//2}">
<div id="detail" aria-live="polite"></div><p id="cash"></p></section>
<section><h2>Average results by strategy</h2><div class="scroll"><table><thead><tr><th>Strategy</th>
<th>Score</th><th>Contribution</th><th>Final MRR</th><th>Waiting</th><th>Insolvent runs</th>
</tr></thead><tbody>{table}</tbody></table></div>
<small>MRR is monthly recurring revenue. Insolvencies retain their early-stop results.</small></section>
{extra}<details><summary>Business profile and experiment settings</summary><pre>{inputs}</pre></details>
<footer>StrategySim {summary['version']} · Seeds {rows[0][baseline]['seed']}–{rows[-1][baseline]['seed']}.
Score adds 12 months of discounted runoff to net cash contribution. {caveat} Results depend on
simulated demand and costs. Confirm these assumptions before committing funds.</footer>
<noscript>Enable JavaScript to inspect individual markets. The averages are shown above.</noscript>
</main><script>const data={json.dumps(data, allow_nan=False)};""" + SCRIPT


SCRIPT = """
const el=id=>document.getElementById(id), usd=v=>v.toLocaleString('en-US',
 {style:'currency',currency:'USD',maximumFractionDigits:0,signDisplay:'exceptZero'});
let points=[];
function inspect(){
 const i=+el('rank').value, p=points[i];
 el('detail').textContent='Market seed '+p[0]+'  ·  '+usd(p[1])+'  ·  Rank '+(i+1)+' of '+points.length;
 const x=900*(i+.5)/points.length;
 el('cursor').setAttribute('x1',x);el('cursor').setAttribute('x2',x);
}
function draw(){
 const raw=data[el('choice').value], k=el('metric').selectedIndex+1,n=raw.length;
 const avg=j=>raw.reduce((s,p)=>s+p[j],0)/n;
 points=raw.map(p=>[p[0],p[k]]).sort((a,b)=>a[1]-b[1]);
 const v=points.map(p=>p[1]), wins=v.filter(x=>x>=.005).length,loss=v.filter(x=>x<=-.005).length;
 const median=(v[Math.floor(n/2)]+v[Math.floor((n-1)/2)])/2;
 el('stats').innerHTML=[['Mean change',usd(avg(k))],['Median change',usd(median)],
 ['Wins',wins+' / '+n],['Losses',loss],['Ties',n-wins-loss]].map(([a,b])=>'<div><small>'+a+'</small><strong>'+b+'</strong></div>').join('');
 const max=Math.max(0,...v),min=Math.min(0,...v),scale=156/(max-min||1),zero=10+max*scale;
 const bars=v.map((x,i)=>'<rect x="'+(900*i/n)+'" y="'+(zero-Math.max(0,x)*scale)+'" width="'+(900/n+.1)+'" height="'+Math.abs(x)*scale+'" fill="'+(x<0?'#bc541f':'#00846b')+'"/>');
 el('plot').innerHTML=bars.join('')+'<path stroke="#8ba2b6" d="M0 '+zero+'H900"/><line id="cursor" y1="0" y2="175" stroke="#143a68" stroke-width="2"/>';
 el('cash').textContent='Average score change of '+usd(avg(1))+' includes '+usd(avg(2))+' in cash contribution and '+usd(avg(1)-avg(2))+' in discounted future income.';
 inspect();
}
el('choice').onchange=el('metric').onchange=draw;
el('rank').oninput=inspect;
el('plot').onclick=e=>{const b=el('plot').getBoundingClientRect();el('rank').value=Math.floor(points.length*(e.clientX-b.left)/b.width);inspect();};
draw();
</script></html>"""
