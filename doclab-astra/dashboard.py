"""Build a single-file review workbench with embedded synthetic scans."""
import base64
import json
from pathlib import Path
import sys


def build(source):
    data = json.loads(source.read_text(encoding="utf-8"))
    rows = []
    for r in data["records"]:
        if r["split"] != "heldout":
            continue
        # Only read local fixture assets with generator-assigned case IDs.
        import re
        if not re.fullmatch(r"heldout-[0-9]{2}-(clean|skew|sideways|faded)", r["case"]):
            raise ValueError("Unexpected sample ID")
        image = (source.parent/"scans"/(r["case"]+".png")).read_bytes()
        rows.append(dict(case=r["case"], image=base64.b64encode(image).decode(), **r["prepared"]))
    rows.sort(key=lambda r:(not bool(r["review"]), r["case"]))
    payload = json.dumps(dict(scores=data["scores"]["heldout"], rows=rows)).replace("<","\\u003c")
    template = Path(__file__).with_name("dashboard.html").read_text(encoding="utf-8")
    source.with_suffix(".html").write_text(template.replace("/*RECORDS*/", payload), encoding="utf-8")


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv)>1 else Path("evidence/report.json"))
