"""Build a single-file review workbench with embedded synthetic scans.

Full reports load the exact scan files from a benchmark run. The compact public
report can be rebuilt from recorded results by rendering one synthetic original.
"""
import argparse
import base64
from io import BytesIO
import json
from pathlib import Path
import re


def public_images(data):
    from fixtures import originals, receipt, variants
    for i, (split, group, truth) in enumerate(originals(data["seed"])):
        if group == "heldout-00" and split == "heldout":
            images = {}
            for condition, image in variants(receipt(split, truth), data["seed"] + i):
                stream = BytesIO()
                image.save(stream, format="PNG")
                images[f"{group}-{condition}"] = (truth, stream.getvalue())
            return images
    raise ValueError("Public sample group is absent from generated fixtures")


def build(source, *, sample=False, output=None):
    data = json.loads(source.read_text(encoding="utf-8"))
    rows = []
    regenerated = public_images(data) if sample else None
    seen = set()
    for r in data["records"]:
        if r["split"] != "heldout":
            continue
        case = r["case"]
        if not re.fullmatch(r"heldout-[0-9]{2}-(clean|skew|sideways|faded)", case) or case in seen:
            raise ValueError("Unexpected or duplicate sample ID")
        seen.add(case)
        if sample:
            if case not in regenerated:
                continue
            truth, image = regenerated[case]
            if truth != r["truth"]:
                raise ValueError("Public sample truth does not match the generator")
        else:
            image = (source.parent/"scans"/(case+".png")).read_bytes()
        rows.append(dict(case=case, image=base64.b64encode(image).decode(), **r["prepared"]))
    if len(rows) != (4 if sample else 48):
        raise ValueError("Missing held-out sample rows")
    rows.sort(key=lambda r: (not bool(r["review"]), r["case"]))
    payload = json.dumps(dict(scores=data["scores"]["heldout"], rows=rows)).replace("<", "\\u003c")
    template = Path(__file__).with_name("dashboard.html").read_text(encoding="utf-8")
    if sample:
        template = template.replace(
            "12 unseen originals, four variants each.",
            "Full recorded aggregate: 12 unseen originals, four variants each. "
            "The public review selector shows four variants of one original; "
            "regenerate all 48 with the documented command.")
        template = template.replace("Select a scan · flagged first", "Select one of 4 example scans · flagged first")
    dest = output or source.with_suffix(".html")
    dest.write_text(template.replace("/*RECORDS*/", payload).replace("/*INITIAL_SCAN*/", rows[0]["image"]), encoding="utf-8")
    return dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, nargs="?", default=Path("evidence/report.json"))
    parser.add_argument("--public-sample", action="store_true", help="rebuild the compact public report from synthetic fixtures")
    parser.add_argument("--out", type=Path, help="write HTML to a different path")
    args = parser.parse_args()
    print(build(args.report, sample=args.public_sample, output=args.out))
