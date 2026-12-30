"""Render the actual deterministic demo evidence as a self-contained offline timeline."""
from pathlib import Path
from html import escape
import json

ROOT = Path(__file__).resolve().parent
data = json.loads((ROOT / "evidence/demo.json").read_text())
job = data["job"]
notes = {
    ("approved", 0): ("Redrive approved", "The original source ID is reserved. A repeated approval returns false."),
    ("claimed", 1): ("First worker claims the job", "Only the current generation may update the queue."),
    ("transient", 1): ("A temporary failure", "A two-second delay lets the job become claimable at t+4."),
    ("claimed", 2): ("Receipt committed, worker lost", f"The mock provider commits to its own database. The child then exits with code {data['worker_exit']} before acknowledging the job."),
    ("lease_expired", 2): ("The lease runs out", "The queue still has no acknowledgement. A new claim observes the expired grant."),
    ("claimed", 3): ("Same key, fresh lease", "The mock provider sees the existing receipt. The queue rejects generation 2’s late write."),
    ("success", 3): ("Acknowledgement committed", "Generation 3 finishes the job. Repeating an approval cannot reset its state.")
}
assert data["stale_fenced"] and not data["duplicate_approved"] and not data["replay_created_new_effect"]
assert data["simulated_receipts"] == 1 and job["state"] == "succeeded"
items = []
for event in job["events"]:
    gen = event["generation"]
    title, note = notes[(event["event"], gen)]
    items.append(f"""<details open><summary><time>+{int(event["at"]):02d}s</time>
      <strong>{escape(title)}</strong><small>G{int(gen)}</small></summary>
      <p>{escape(note)}</p></details>""")
page = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>QueueFoundry | Crash replay</title>
<style>
*{box-sizing:border-box}body{background:#f1f1eb;color:#132c31;margin:0;font:17px/1.45 system-ui}
main{max-width:760px;margin:auto;padding:42px 5%}header,footer,small,time{font:600 13px/1.55 monospace}
header{display:flex;justify-content:space-between;color:#116654;flex-wrap:wrap;gap:6px}
h1{font-size:clamp(34px,7vw,58px);line-height:1.05;letter-spacing:-.055em;margin:32px 0 15px}
section{margin:28px 0;border-top:2px solid #183832}details{border-bottom:1px solid #9db6af}
summary{cursor:pointer;display:grid;grid-template-columns:50px 1fr auto 16px;gap:6px;align-items:center;padding:16px 0}
summary:after{content:'+'}details[open] summary:after{content:'−'}
details p{margin:0 28px 18px 56px;font-size:15px;color:#39585a}small{padding:1px 7px;border-radius:4px;background:#d4e6dd}
time{color:#116654}details:nth-child(4) small{background:#f6d8b2}a{color:#116654}

body{background:#161b22;color:#f0efe8}main{max-width:880px}
header{border-top:4px solid #f2b96a;padding-top:16px;color:#f2b96a}
h1{font-weight:750;letter-spacing:-.05em}section{border-top:1px solid #4b515b;position:relative;padding-top:9px}
details{border-bottom:1px solid #4b515b}
summary{grid-template-columns:62px 1fr auto 18px;position:relative;gap:14px}
time{color:#f2b96a;border-left:2px solid #f2b96a;padding-left:9px}
small{background:#f1d7ac;color:#2e281d;border-radius:2px}details:nth-child(4) small{background:#f08d71}
details p{color:#bdc5d0;margin-left:78px;max-width:64ch}
details[open] summary strong{color:#fff}summary:focus-visible{outline:2px solid #f2b96a;outline-offset:3px}
footer{color:#b7c1cc}a{color:#f2b96a}
@media(max-width:500px){summary{grid-template-columns:50px 1fr auto 12px;gap:7px}details p{margin-left:57px}main{padding-top:24px}}

.lab-home{display:block;width:fit-content;margin:36px 0 0;border-top:1px solid currentColor;padding:11px 0 0;font:600 12px/1.5 ui-monospace,monospace;letter-spacing:.02em;text-decoration:none;color:inherit}.lab-home:hover{text-decoration:underline}.lab-home:focus-visible{outline:2px solid currentColor;outline-offset:4px}
</style></head><body><main><header><span>QUEUEFOUNDRY / CRASH REPLAY</span><span>OFFLINE REPLAY · SIMULATED DELIVERY</span></header>
"""
page += f"""<h1>{job['generation']} attempts.<br>{data['simulated_receipts']} provider receipt.</h1>
What happens if a worker dies between a successful delivery and its acknowledgement?
<section>{''.join(items)}</section>
<footer>Logical seconds · G = lease generation · <a href="evidence/demo.json">View raw trace</a></footer><a class="lab-home" href="https://rizgarozan.github.io/engineering-evidence-lab/">Rızgar Ozan <span aria-hidden="true">/</span> Engineering Evidence Lab</a>
</main></body></html>"""
(ROOT / "index.html").write_text(page, encoding="utf-8")
