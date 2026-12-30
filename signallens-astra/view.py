"""Render the local, asset-free trace viewer from evaluator output."""
from html import escape


def render(report):
    def e(value):
        return escape(str(value), quote=True)

    def lane(title, trace, max_time):
        bars, labels = [], []
        for span in trace["spans"]:
            left = span["start_ms"] * 100 / max_time
            width = (span["end_ms"] - span["start_ms"]) * 100 / max_time
            label = f"{span['outcome']} · {span['start_ms']}–{span['end_ms']} ms"
            bars.append(f'<i style="left:{left:.2f}%;width:{width:.2f}%" title="{e(label)}"></i>')
            labels.append(e(label))
        return f"""<div class="lane"><b>{e(title)}</b><div class="timeline">{''.join(bars)}</div>
        <span>{e(trace['elapsed_ms'])} ms</span></div>
        <div class="path">{' &nbsp;→&nbsp; '.join(labels)} · {e(trace['retries'])} retries</div>"""

    rows = []
    for pair in sorted(report["pairs"], key=lambda item: not item["violations"]):
        base, trial = pair["baseline"], pair["candidate"]
        failed = bool(pair["violations"])
        duration = max(base["elapsed_ms"], trial["elapsed_ms"], 1)
        rows.append(f"""<details class="{'fail' if failed else 'pass'}" {'open' if failed else ''}>
        <summary><strong>{e(pair['case'])}</strong><span>{e(trial['tool'])}</span>
        <em>{'Regression' if failed else 'Pass'}</em></summary><section>
        <p>Expected <b>{e(pair['terminal'])}</b> · Observed <b>{e(trial['status'])}</b></p>
        {lane("Baseline", base, duration)}{lane("Candidate", trial, duration)}
        <code>{e(trial['correlation_id'])} / {e(trial['root_span_id'])}</code>
        <p>Replay with <code>python3 signallens.py --profile {e(report['profile'])} --case {e(pair['case'])}</code></p>
        </section></details>""")
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>SignalLens · Tool-call replay</title>
<style>
*{box-sizing:border-box}body{background:#f3f5f7;color:#152437;font:16px/1.5 system-ui,sans-serif;margin:0}
main{max-width:940px;margin:0 auto;padding:36px 20px 72px}header{display:flex;align-items:center;gap:12px}
header b{font-size:21px;letter-spacing:-.8px}header span{color:#50617a}h1{font-size:clamp(29px,5vw,46px);letter-spacing:-.045em;line-height:1.12;margin:34px 0 12px}
p{margin:10px 0}h1+p{color:#50617a;max-width:75ch}label{display:inline-block;margin:20px 0;cursor:pointer}input{accent-color:#16436c}
#only:checked~details.pass{display:none}details{margin-bottom:10px;background:white;border:1px solid #dce2e9;border-radius:12px;overflow:hidden}
summary{display:grid;grid-template-columns:1.5fr 1fr auto;gap:14px;align-items:center;padding:17px 20px;cursor:pointer}
summary strong:before{content:"＋";padding-right:9px;color:#526a84}details[open] summary strong:before{content:"−"}
summary span,.path{color:#50617a;font-size:14px}em{font:600 13px/1.6 system-ui;color:#15634c;background:#e2f5eb;border-radius:5px;padding:2px 8px}
.fail em{color:#922c22;background:#ffe9e4}section{padding:8px 22px 16px;border-top:1px solid #e2e6ef;font-size:14px}
.lane{display:grid;gap:14px;grid-template-columns:84px 1fr 55px;align-items:center;margin:17px 0 3px;font-variant-numeric:tabular-nums}
.timeline{position:relative;height:14px;border-radius:3px;background:#eef2f6}i{position:absolute;min-width:2px;border-radius:3px;background:#356ac3;height:100%}
.fail .lane:nth-of-type(3) i{background:#bc4635}.path{margin-bottom:13px}code{overflow-wrap:anywhere;color:#314767;font:13px/1.5 monospace}
@media(max-width:560px){summary{grid-template-columns:1fr auto;gap:5px;padding:12px}summary span{grid-row:2}section{padding:8px 14px}header{flex-wrap:wrap}}

body{background:#10171a;color:#e1eee9}
header{border-bottom:1px solid #374d4b;padding:0 0 18px}
header b{color:#a4f5dc;font-family:monospace;font-size:24px;letter-spacing:-.06em}
header span,h1+p,summary span,.path{color:#adcbc5}
h1{max-width:700px}label{color:#a4f5dc}input{accent-color:#5bd8b8}
details{margin:0;background:#172225;border:0;border-bottom:1px solid #38514e;border-radius:0}
details[open]{background:#1d302f}summary strong:before{color:#81e2ca}
em{border-radius:0;color:#143229;background:#a4ebd4}.fail em{background:#ffb58c;color:#4b2516}
section{border-color:#38514e}.lane{font-family:monospace}.timeline{border-radius:0;background:#30413f}
i{background:#67dbbd;border-radius:0}.fail .lane:nth-of-type(3) i{background:#ffad7c}
code{color:#d3e7d8}.fail{border-left:3px solid #ffad7c}
summary:focus-visible,input:focus-visible{outline:2px solid #a4f5dc;outline-offset:-2px}

.lab-home{display:block;width:fit-content;margin:36px 0 0;border-top:1px solid currentColor;padding:11px 0 0;font:600 12px/1.5 ui-monospace,monospace;letter-spacing:.02em;text-decoration:none;color:inherit}.lab-home:hover{text-decoration:underline}.lab-home:focus-visible{outline:2px solid currentColor;outline-offset:4px}
</style></head><body><main><header><b>SignalLens</b><span>Tool-call replay</span></header>""" + f"""
<h1>{report['regressions']} regressions across {report['cases']} cases</h1>
<p>Comparing the stable policy with <b>{e(report['profile'])}</b> on synthetic tool responses.
Each pair shares a simulated clock. Gaps between attempts show backoff. Expand a case to inspect the trace.</p>
<input type="checkbox" id="only"><label for="only">&nbsp; Show regressions only</label>
{''.join(rows)}<a class="lab-home" href="https://rizgarozan.github.io/engineering-evidence-lab/">Rızgar Ozan <span aria-hidden="true">/</span> Engineering Evidence Lab</a>
</main></body></html>
"""
