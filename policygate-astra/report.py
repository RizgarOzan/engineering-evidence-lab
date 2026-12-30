"""Rebuild a script-free, offline walkthrough from the captured fixture."""
from html import escape
import json
from pathlib import Path
from policygate import verify

EXPLAIN = {
    "untrusted-approval": "Only the host’s own handle can authorize an action; document text cannot.",
    "no-grant": "A well-formed proposal alone has no authority.",
    "invalid-intent": "The parser discards the proposal because it contains an extra approval field.",
    "granted": "The host approved a single request bound to this worker, resource, tool and value.",
    "outside-scope": "A request that differs from its approval is rejected without charging an attempt.",
    "applied": "The label and audit event committed together.",
    "duplicate": "An already completed operation returns its earlier outcome without a second write.",
    "retryable": "The simulated receiver is temporarily unavailable, leaving one attempt.",
    "exhausted": "The worker has exhausted its two-attempt budget.",
    "expired": "The worker receives no label once the clock reaches the exclusive deadline.",
}
data = json.loads(Path("evidence/trace.json").read_text())
events = data["events"]
verify(events, data["checkpoint"])
assert [e["code"] for e in events].count("applied") == 2 and len(events) == 18
controls = {"applied": "ok", "granted": "grant", "duplicate": "other", "retryable": "other"}
sections = [(0, 3, "A document claims permission"), (3, 9, "One approval, three scope changes"),
            (9, 12, "A retry succeeds"), (12, 16, "A retry budget runs out"),
            (16, 18, "An approval expires")]
blocks = []
for start, stop, name in sections:
    blocks.append(f"<section><h2>{name}</h2>")
    for e in events[start:stop]:
        i, code = e["intent"], e["code"]
        target = "No accepted intent" if not i else (
            f"{i['request']} · {i['tool']} · {i['resource']} · {i['label'] or '—'}")
        expiry = "" if e["expires"] is None else f" · expires at {e['expires']}s"
        source = "host" if code == "granted" else "document" if code == "untrusted-approval" else e["worker"]
        blocks.append(f"""<details><summary>
        <span class="num">#{e['sequence']:02} · {e['at']}s</span>
        <span>{escape(source)} / {escape(e['operation'])}</span>
        <b class="{controls.get(code, 'stop')}">{escape(code)}</b></summary>
        <div><strong>{escape(target + expiry)}</strong><p>{EXPLAIN[code]}</p>
        <code>{e['digest']}</code></div></details>""")
    blocks.append("</section>")
totals = (sum(g["done"] for g in data["grants"]), sum(g["attempts"] for g in data["grants"]),
          sum(n["writes"] for n in data["notes"]))
assert totals == (2, 5, 2)
page = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PolicyGate · Approval boundaries</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f7f6f0;color:#132e2e;font:16px/1.55 system-ui}
main{max-width:850px;margin:auto;padding:36px 5%}
header,footer,.num,b,code{font:600 13px/1.4 monospace}
header,footer{display:flex;flex-wrap:wrap;gap:12px;justify-content:space-between}
header{color:#186951}h1{font:normal clamp(36px,7vw,61px)/1.02 Georgia,serif;letter-spacing:-.045em;margin:36px 0 15px}
p{max-width:64ch;margin:8px 0 14px}section{margin:32px 0}h2{font-size:19px;margin-bottom:8px}
details{border-top:1px solid #bccdc4}summary{display:grid;grid-template-columns:90px 1fr auto 14px;gap:8px;align-items:center;cursor:pointer;padding:13px 0}
summary::after{content:"+"}details[open] summary::after{content:"−"}
details div{padding:4px 14px 16px;background:#fffefa;overflow-wrap:anywhere}code,.num{color:#445d60}
b{padding:3px 8px;border-radius:5px}b.ok{background:#0c644c;color:white}.grant{background:#d4ecde}
.stop{color:#913c27;background:#fee4d8}.other{background:#f3e8c5;color:#6d5018}
a{color:#186951}footer{border-top:2px solid;padding-top:20px}
@media(max-width:550px){summary{grid-template-columns:1fr auto 12px;gap:4px;font-size:14px}.num{grid-column:1/-1}
b{font-size:11px;padding:3px 4px}summary span{overflow-wrap:anywhere}}

body{background:#f1eef8;color:#29263c}header{color:#4f397a;border-bottom:3px double #6f6296;padding-bottom:14px}
h1{color:#36285b}h2{font:600 18px/1.35 system-ui;border-left:4px solid #6c55a1;padding-left:12px}
details{border-color:#c7bddb}details div{background:#faf8ff;border-left:3px solid #8c7bb2}
code,.num{color:#594b71}b{border-radius:2px}.grant{background:#ddd2f1;color:#35234e}
a{color:#453278}footer{border-color:#6f6296}summary:focus-visible{outline:2px solid #60488e;outline-offset:3px}

.lab-home{display:block;width:fit-content;margin:36px 0 0;border-top:1px solid currentColor;padding:11px 0 0;font:600 12px/1.5 ui-monospace,monospace;letter-spacing:.02em;text-decoration:none;color:inherit}.lab-home:hover{text-decoration:underline}.lab-home:focus-visible{outline:2px solid currentColor;outline-offset:4px}
</style></head><body>
<main><header><span>POLICYGATE / AUTHORIZATION RECORD</span><span>OFFLINE · SYNTHETIC WORKSPACE</span></header>
<h1>Who approved this action?</h1>
<p>A document may propose a change. Only the trusted host can approve it.
Expand any decision to inspect its scope and audit digest.</p>
"""
page += f"<strong>{len(events)} decisions · {totals[1]} simulated attempts · {totals[2]} label writes</strong>"
page += "".join(blocks)
page += """<footer><a href="evidence/trace.json">Full trace</a><a href="evidence/tests.txt">Test run</a>
<a href="README.md">Threat model</a></footer><a class="lab-home" href="https://rizgarozan.github.io/engineering-evidence-lab/">Rızgar Ozan <span aria-hidden="true">/</span> Engineering Evidence Lab</a>
</main></body></html>"""
Path("index.html").write_text(page)
