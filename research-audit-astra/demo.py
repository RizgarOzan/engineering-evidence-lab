"""Exercise the actual CLI with deliberate faults and build a local audit page."""
import argparse
from copy import deepcopy
from html import escape
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from toy import measure

ROOT = Path(__file__).resolve().parent


def render(records, base):
    body = []
    for case, report in records.items():
        status = report["status"]
        if report.get("checks"):
            summary = " · ".join(f'{c["name"]} {c["baseline"]} → {c["candidate"]}'
                                 for c in report["checks"])
        else:
            summary = report.get("reason") or ", ".join(report["mismatches"])
        body.append(f'<tr><th>{escape(case)}</th><td><b class="{escape(status)}">'
                    f'{escape(status)}</b></td><td>{escape(summary)}</td></tr>')
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Research Audit · Replay report</title><style>
body{{margin:auto;padding:5vw 4vw;max-width:950px;background:#fcfbf7;color:#152f3c;font:16px/1.52 system-ui}}
h1{{font-size:clamp(2.2rem,6vw,4rem);letter-spacing:-.055em;line-height:1.04;margin:.4em 0}}
h2{{letter-spacing:-.035em}}small{{font-weight:700;color:#326256}}
table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}
td,th{{padding:.75rem .5rem;border-bottom:1px solid #c3d5d2;text-align:left}}
b{{background:#f8e7c6;color:#774b00;border-radius:6px;padding:3px 8px}}
.pass{{background:#d7eee3;color:#0d563c}}.invalid,.drift{{color:#9b232b;background:#ffe2da}}
div{{overflow-x:auto}}code{{display:block;overflow-wrap:anywhere;font-size:14px}}a{{color:#215377}}

body{{background:#fffdfa;color:#222b38}}
main{{border-top:5px solid #273d70;padding-top:20px}}
main>small{{font:600 13px/1.4 ui-monospace,monospace;color:#273d70}}
h1,h2{{font-family:Georgia,serif;font-weight:normal;color:#273d70}}
h1{{letter-spacing:-.045em}}thead{{background:#273d70;color:#ffffff}}
td,th{{border-color:#d1d7e0}}tbody tr:nth-child(even){{background:#f1f3f7}}
b{{border-radius:0;font-family:monospace}}code{{border:1px solid #d1d7e0;background:#f1f3f7;padding:12px}}
a{{color:#273d70}}a:focus-visible{{outline:2px solid #273d70;outline-offset:3px}}

.lab-home{{display:block;width:fit-content;margin:36px 0 0;border-top:1px solid currentColor;padding:11px 0 0;font:600 12px/1.5 ui-monospace,monospace;letter-spacing:.02em;text-decoration:none;color:inherit}}.lab-home:hover{{text-decoration:underline}}.lab-home:focus-visible{{outline:2px solid currentColor;outline-offset:4px}}
[tabindex="0"]:focus-visible{{outline:3px solid #273d70;outline-offset:3px}}
</style></head><body><main><small>RESEARCH AUDIT / LOCAL FIXTURE • SEED {base["seed"]}</small>
<h1>Can these results be compared?</h1>
<p>Eight calibration rows and eight held-out rows produce a deterministic sensor bias estimate.
The exact replay is a second measurement. All other candidates are deliberate fault injections.</p>
<div role="region" aria-label="Reproducibility scenarios" tabindex="0"><table><thead><tr><th>Scenario</th><th>Decision</th><th>Observed evidence</th></tr></thead>
<tbody>{''.join(body)}</tbody></table></div>
<h2>The boundary matters</h2><p>The baseline mean absolute error is 1.5 ticks. Its allowed
difference is 0.005 + 0.01 × 1.5 = 0.02 ticks, inclusive. The maximum error must match exactly.
A mismatched unit or missing metric prevents comparison even if the other numbers agree.</p>
<h2>Baseline provenance</h2><p>Source SHA-256</p><code>{escape(base["source_sha256"])}</code>
<p>A digest verifies bytes against a known address. It cannot establish who produced the data or
whether the supplied measurements are true. This demonstration contains no model evaluation.</p>
<p><a href="cases.json">Decisions</a> · <a href="cli.jsonl">Command results</a> ·
<a href="baseline.json">Input snapshot</a></p><a class="lab-home" href="https://rizgarozan.github.io/engineering-evidence-lab/">Rızgar Ozan <span aria-hidden="true">/</span> Engineering Evidence Lab</a>
</main></body></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT/"evidence")
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    logs, cases = [], {}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work/"policy.json").write_bytes((ROOT/"policy.json").read_bytes())

        def call(*args, expected=0):
            proc = subprocess.run([sys.executable, "-B", str(ROOT/"audit.py"), *args],
                                  capture_output=True, text=True, cwd=work, timeout=10)
            if proc.returncode != expected:
                raise RuntimeError((args,proc.returncode,proc.stdout,proc.stderr))
            result = json.loads(proc.stdout)
            logs.append({"argv":args,"exit":proc.returncode,"stdout":result})
            return result

        def save(name, obj, expected=0):
            (work/name).write_text(json.dumps(obj,indent=2)+"\n",encoding="utf-8")
            return call("record", name, expected=expected)

        base = measure()
        reference = save("baseline.json", base)["id"]
        (out/"baseline.json").write_bytes((work/"baseline.json").read_bytes())
        (work/"toy.py").write_bytes((ROOT/"toy.py").read_bytes())
        call("verify", reference, "--source", "toy.py")

        def check(name, value, expected):
            other = save(name+".json", value)["id"]
            cases[name] = call("compare", reference, other, "policy.json", expected=expected)

        check("Exact replay", measure(), 0)
        for name, value, code in [("At tolerance", "1.520", 0), ("Drift", "1.521", 1)]:
            candidate = deepcopy(base)
            candidate["metrics"][0]["value"] = value
            check(name, candidate, code)
        candidate = deepcopy(base)
        candidate["metrics"].pop()
        check("Missing metric", candidate, 2)
        candidate = deepcopy(base)
        candidate["metrics"][0]["unit"] = "seconds"
        check("Changed unit", candidate, 2)
        candidate = deepcopy(base)
        candidate["config"]["sensor"] = "different"
        check("Changed config", candidate, 2)
        candidate = deepcopy(base)
        candidate["metrics"].append(dict(candidate["metrics"][0]))
        cases["Duplicate metric"] = save("duplicate.json",candidate,3)
        candidate = deepcopy(base)
        candidate["data"][-1]["features"] = candidate["data"][0]["features"]
        cases["Split leakage"] = save("leak.json",candidate,3)
        # Only the throwaway copy in this temporary directory is altered.
        path = work/"runs"/(reference+".json")
        path.write_bytes(path.read_bytes()+b" ")
        cases["Tampered object"] = call("verify", reference, expected=3)

    (out/"cli.jsonl").write_text("".join(json.dumps(item,sort_keys=True)+"\n" for item in logs),
                                 encoding="utf-8")
    (out/"cases.json").write_text(json.dumps(cases,indent=2)+"\n",encoding="utf-8")
    (out/"report.html").write_text(render(cases,base),encoding="utf-8")
    for case, result in cases.items():
        print(f'{case:<20} {result["status"]}')


if __name__ == "__main__":
    main()
