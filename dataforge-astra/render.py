"""Generate a static, offline experiment report from demo.py's JSON output."""
from html import escape
import json
from pathlib import Path
import sys


def render(data):
    report = data["reconciliation"]
    query = data["experiment"]
    metrics = [("Input rows",data["rows"]), ("Current records",report["canonical_records"]),
               ("Quarantined",report["quarantined"]), ("Exact replays",data["replay"]["counts"]["replay"])]
    numbers = "".join(f"<div><small>{label}</small><strong>{n:,}</strong></div>" for label,n in metrics)
    rows = "".join("<tr><th>"+escape(s["source"])+"</th>"+
                   "".join(f"<td>{s[k]:,}</td>" for k in ("deliveries","accepted","duplicates",
                                                          "conflicts","invalid","checkpoint","gaps"))+
                   "</tr>" for s in report["streams"])
    details = "".join(f"<li>{escape(k)} <b>{v:,}</b></li>" for k,v in report["reasons"].items())
    plans = "".join(f"""<article><small>{name} · median of nine warm reads</small>
              <strong>{query[k]['median_ns']/1e6:.3f} ms</strong>
              <code>{escape(' | '.join(query[k]['plan']))}</code></article>"""
              for k,name in (("baseline","Baseline"),("indexed","With covering index")))
    environment = " · ".join(escape(f"{k} {v}") for k,v in data["environment"].items())
    count,total = query["indexed"]["result"]
    return f"""<!doctype html><html lang="en"><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>DataForge | Ingestion audit</title>
<style>
*{{box-sizing:border-box}}body{{font:16px/1.5 system-ui,sans-serif;color:#142f37;background:#f4f6f1;margin:0}}
main{{margin:3rem auto;width:min(92%,1040px)}}h1{{font-size:clamp(2.2rem,6vw,4.5rem);letter-spacing:-.06em;line-height:1;margin:.3em 0}}
h2{{margin-top:2rem;letter-spacing:-.04em}}small{{color:#156052;font-weight:650}}
section{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px}}
section>*{{padding:20px;background:white;border:1px solid #d7e0dc;border-radius:12px;min-width:0}}
strong{{display:block;font-size:2rem;font-variant-numeric:tabular-nums;letter-spacing:-.05em}}
table{{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}}
td,th{{padding:.75rem;text-align:right;border-bottom:1px solid #c9d8d3}}
th:first-child{{text-align:left}}.scroll{{overflow:auto}}
code{{overflow-wrap:anywhere;font:14px/1.4 monospace;display:block;margin:1em 0;color:#354749}}
footer{{border-top:1px solid #c9d8d3;margin-top:2rem;padding-top:1rem}}
</style><main><small>DATAFORGE / OFFLINE EXPERIMENT · SEED {data["seed"]}</small>
<h1>Ingestion audit</h1>
<p>Two synthetic sources, shuffled groups and {data["batch_size"]:,} rows per transaction.
First pass {data["first"]["elapsed_ns"]/1e9:.3f} s · Replay {data["replay"]["elapsed_ns"]/1e9:.3f} s.</p>
<section>{numbers}</section>
<h2>What reached the database?</h2>
<div class="scroll"><table><thead><tr><th>Source</th><th>Rows</th><th>Accepted versions</th>
<th>Duplicates</th><th>Conflicts</th><th>Invalid</th><th>Cursor</th><th>Gaps</th></tr></thead>
<tbody>{rows}</tbody></table></div>
<p>Only the latest accepted version per key becomes a current record.
The independent SQL check found <b>{report["canonical_row_diff"]} row differences</b> and
<b>{report["checkpoint_errors"]} cursor errors</b>.</p>
<h2>Reasons for quarantine</h2><ul>{details}</ul>
<h2>How expensive is the 503 lookup?</h2><code>{escape(query["query"])}<br>
{escape(str(query["params"]))}<br>{escape(query["index"])}</code>
<section>{plans}</section>
<p>Both plans returned {count:,} rows in the aggregate, totaling {total or 0:,} bytes.
Sequential local reads exclude index build time, write cost and cold starts.</p>
<footer>{environment}<br>Local synthetic experiment. No production traffic. See run.json for all samples.</footer>
</main></html>"""


if __name__ == "__main__":
    source = Path(sys.argv[1]) if len(sys.argv)>1 else Path("evidence/run.json")
    source.with_suffix(".html").write_text(render(json.loads(source.read_text(encoding="utf-8"))),encoding="utf-8")
