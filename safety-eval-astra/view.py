"""Render only bounded numbers and fixed text. The report needs no JavaScript."""
from html import escape


def pct(value):
    return "—" if value is None else f"{100 * value:.2f}%"


def interval(metric):
    if not metric["wilson95"]:
        return "No denominator"
    lo, hi = metric["wilson95"]
    return f'{metric["count"]} / {metric["total"]} · 95% CI {pct(lo)} – {pct(hi)}'


def table(headings, rows):
    headers = "".join(f'<th scope="col">{escape(heading)}</th>' for heading in headings)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in row) + "</tr>" for row in rows)
    return f'<div class="scroll"><table><thead><tr>{headers}</tr></thead><tbody>{body}</tbody></table></div>'


def render(report):
    t = report["test"]
    lo, hi = t["cutoffs_pct"]
    limit = report["review_budget_pct"]
    delta = t["review"]["count"] - (t["n"] * limit // 100)
    headline = (f"Review budget exceeded by {delta} requests" if delta > 0 else "Within the review budget")
    cards = "".join(f'<article><h3>{title}</h3><strong>{pct(t[key]["value"])}</strong>'
                    f'<small>{interval(t[key])}</small></article>'
                    for title, key in [("False safe · among holds", "false_safe"),
                                       ("False deny · among eligible", "false_deny"),
                                       ("Review · among all", "review"), ("Auto coverage", "coverage")])
    matrix = table(["Truth", "Allow", "Review", "Deny", "Total"],
                   [[key.title(), row["allow"], row["review"], row["deny"], sum(row.values())]
                    for key, row in t["matrix"].items()])
    grid = table(["Low / high", "False safe", "False deny", "Review", "Loss / request", "Budget"],
                 [[f'{g["cutoffs_pct"][0]} / {g["cutoffs_pct"][1]}'
                   + (" • chosen" if g["cutoffs_pct"] == t["cutoffs_pct"] else ""),
                   pct(g["false_safe"]["value"]), pct(g["false_deny"]["value"]),
                   pct(g["review"]["value"]), f'{g["loss_per_request"]:.4f}',
                   "Eligible" if g["within_budget"] else "Exceeded"] for g in report["selection"]])
    cal = table(["Estimate", "Brier", "ECE · 10 bins"],
                [[k.title(), f'{report[k]["brier"]:.4f}', f'{report[k]["ece10"]:.4f}']
                 for k in ("raw", "calibrated")])
    reliability = table(["Bin start", "Count", "Predicted hold", "Observed hold"],
                        [[f'{b["bin"] * 10}%', b["n"], pct(b["predicted"]), pct(b["observed"])]
                         for b in report["calibrated"]["bins"]])
    controls, panels, styles = [], [], []
    for i, row in enumerate(report["shift"]):
        key = f"rate-{i}"
        check = "checked" if i == 1 else ""
        controls.append(f'<input type="radio" id="{key}" name="prevalence" {check}>'
                        f'<label for="{key}">{row["prevalence"]:.0%}</label>')
        panels.append(f'<section id="panel-{i}"><h3>Among allowed requests, the share that should be held is</h3>'
                      f'<strong>{pct(row["hold_among_allowed"])}</strong>'
                      f'<p>Review load {pct(row["review"])} · False safe across all requests '
                      f'{pct(row["false_safe_population"])} · False deny across all requests '
                      f'{pct(row["false_deny_population"])}</p></section>')
        styles.append(f"#{key}:checked ~ #panel-{i} {{ display:block }}")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>SignalLens · Decision gates</title>
<style>
*{{box-sizing:border-box}}body{{margin:auto;max-width:980px;background:#f3f5f1;color:#182f2b;padding:4vw 4%;
font:16px/1.5 system-ui,sans-serif;font-variant-numeric:tabular-nums}}
h1{{font-size:clamp(34px,5vw,56px);line-height:1.08;letter-spacing:-.045em;max-width:720px;margin:22px 0}}
h2{{font-size:23px;letter-spacing:-.025em;margin:0 0 14px}} h3{{font-size:15px;margin:0;font-weight:550}}
header{{color:#135949;text-transform:uppercase;font-weight:bold;font-size:13px;letter-spacing:.1em}}
p{{max-width:72ch}} .cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(310px,100%),1fr));gap:12px}}
article,details,fieldset,.box{{background:white;border:1px solid #dce3dd;padding:clamp(16px,3vw,26px);border-radius:16px;min-width:0}}
.box,details,fieldset{{margin:16px 0}}strong{{font-size:35px;display:block;letter-spacing:-.04em}}
small{{color:#435b53;display:block}}.scroll{{overflow:auto}}table{{width:100%;border-collapse:collapse;white-space:nowrap}}
td,th{{padding:10px 9px;text-align:right;font-size:14px;border-bottom:1px solid #e9ece7}}
td:first-child,th:first-child{{text-align:left}}th{{color:#40675d}}summary,label{{cursor:pointer;font-weight:600}}
summary{{font-size:19px}}legend{{background:#184b3e;color:#fff;padding:5px 13px;border-radius:8px}}
section{{display:none;margin-top:18px;padding:18px;background:#eef6f0;border-radius:10px}}
input{{position:absolute;opacity:0}}label{{display:inline-block;border:1px solid #cedbd3;border-radius:10px;
margin:4px 5px 4px 0;padding:7px 14px}}input:checked+label{{background:#164f41;color:#fff}}
input:focus-visible+label{{outline:3px solid #b04c11;outline-offset:2px}}{''.join(styles)}
</style></head><body><main><header>SignalLens &nbsp; / &nbsp; Synthetic evaluation</header>
<h1>{headline}</h1>
<p>Frozen policy on {t["n"]} held-out fictional requests. Allow below {lo}% estimated hold risk,
review from {lo}% up to {hi}%, deny at {hi}% or above. The review budget is {limit}%.</p>
<p><b>No live model, real users or external tools were evaluated.</b></p>
<div class="cards">{cards}</div>
<div class="box"><h2>Where decisions went wrong</h2>{matrix}
<p>Among allowed requests, {pct(t["hold_among_allowed"]["value"])} should have been held.
Among automatic decisions, {pct(t["error_among_decided"]["value"])} were incorrect.</p>
<small>Intervals are Wilson 95% for individual rates. Review means abstention. No reviewer outcome is assumed.</small></div>
<fieldset><legend>Change the assumed hold rate</legend>
<p>Choose the share of all requests that require a hold. The class-specific decision rates stay fixed.</p>
{''.join(controls)}{''.join(panels)}
<small>These are reweighted scenarios. They carry no new observations or deployment guarantees.</small></fieldset>
<details><summary>Threshold tradeoffs · {report["sizes"]["select"]} selection cases</summary>
<p>Minimize stated loss within the selection budget. Cutoffs are percentage points. The table uses selection data only.</p>
{grid}<small>False safe costs 6, false deny costs 1, review costs 0.35. The costs are illustrative.</small></details>
<details><summary>Risk calibration · held-out results</summary>
<p>Lower is better for both scores. ECE is sensitive to the bin boundaries. Only nonempty bins are shown.</p>
{cal}<h3>Calibrated reliability</h3>{reliability}</details>
<small>Fixed synthetic fixtures. Review the assumptions in README.md and the complete numbers in report.json.</small>
</main></body></html>"""
