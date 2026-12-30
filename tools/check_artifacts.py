"""Verify repository-local navigation and the identity of the public reports and captured screenshot integrity."""
from html.parser import HTMLParser
from pathlib import Path
import re
import hashlib
import json
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://rizgarozan.github.io/engineering-evidence-lab/"
REPORTS = {
    "dataforge-astra": "evidence/run.html",
    "doclab-astra": "evidence/report.html",
    "edgebench-astra": "calibration/index.html",
    "framecheck-astra": "index.html",
    "policygate-astra": "index.html",
    "queuefoundry-astra": "index.html",
    "research-audit-astra": "evidence/report.html",
    "safety-eval-astra": "demo/index.html",
    "signallens-astra": "demo.html",
}


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.links = []
        self.assets = []
        self.title = []
        self.in_title = False
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and "href" in attrs:
            self.links.append(attrs["href"])
        if tag in ("script", "img", "iframe") and "src" in attrs:
            self.assets.append(attrs["src"])
        if tag == "link" and "href" in attrs:
            self.assets.append(attrs["href"])
        if tag == "title":
            self.in_title = True

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False


def check_link(source, raw, errors):
    value = urlsplit(raw)
    if value.scheme or value.netloc or not value.path:
        return
    target = (source.parent / unquote(value.path)).resolve()
    if not target.is_relative_to(ROOT) or not target.exists():
        errors.append(f"{source.relative_to(ROOT)}: missing target {raw}")


def main():
    errors = []
    index = Page(ROOT / "index.html")
    titles = set()
    for project, relative in REPORTS.items():
        name = f"{project}/{relative}"
        folder = ROOT / project
        readme = folder / "README.md"
        path = ROOT / name
        if not readme.is_file() or not path.is_file():
            errors.append(f"Missing project or report: {name}")
            continue
        if name not in index.links or BASE + name not in readme.read_text():
            errors.append(f"Missing index or README link: {name}")
        page = Page(path)
        title = "".join(page.title)
        if not title or title in titles or BASE not in page.links:
            errors.append(f"Missing or duplicate report identity: {name}")
        titles.add(title)
        for asset in page.assets:
            if urlsplit(asset).scheme not in ("", "data") or urlsplit(asset).netloc:
                errors.append(f"{name}: remote runtime asset {asset}")
            check_link(path, asset, errors)
        for href in page.links:
            check_link(path, href, errors)
    # EdgeBench has two independently linked report views.
    digits = "edgebench-astra/digits/index.html"
    page = Page(ROOT / digits)
    if digits not in index.links or BASE not in page.links or BASE + digits not in (ROOT / "edgebench-astra/README.md").read_text():
        errors.append("Missing EdgeBench digits navigation")
    for asset in page.assets:
        if urlsplit(asset).scheme not in ("", "data") or urlsplit(asset).netloc:
            errors.append(f"{digits}: remote runtime asset {asset}")
        check_link(ROOT / digits, asset, errors)
    for href in page.links:
        check_link(ROOT / digits, href, errors)
    manifest = json.loads((ROOT / "gallery/manifest.json").read_text())
    expected_sources = {f"{project}/{relative}" for project, relative in REPORTS.items()} - {"edgebench-astra/calibration/index.html"} | {digits}
    if {entry["source"] for entry in manifest["captures"]} != expected_sources or len(manifest["captures"]) != len(expected_sources):
        errors.append("Screenshot capture inventory does not match the featured cases")
    for entry in manifest["captures"]:
        source = ROOT / entry["source"]
        image = ROOT / "gallery" / entry["image"]
        for filepath, key in [(source, "sourceSha256"), (image, "imageSha256")]:
            if not filepath.is_file() or hashlib.sha256(filepath.read_bytes()).hexdigest() != entry[key]:
                errors.append(f"Gallery capture checksum mismatch for {filepath.relative_to(ROOT)}")
        for asset, expected in entry.get("runtimeAssets", {}).items():
            asset_path = ROOT / asset
            if not asset_path.is_file() or hashlib.sha256(asset_path.read_bytes()).hexdigest() != expected:
                errors.append(f"Gallery runtime asset checksum mismatch for {asset}")
        if "gallery/" + entry["image"] not in index.assets:
            errors.append(f"Screenshot not used in index: {entry['image']}")
    for href in index.links:
        check_link(ROOT / "index.html", href, errors)
    for path in ROOT.rglob("*.md"):
        if any(part.startswith(".") for part in path.relative_to(ROOT).parts):
            continue
        for target in re.findall(r"\]\(([^\s)]+)\)", path.read_text(encoding="utf-8")):
            check_link(path, target, errors)
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Verified {len(REPORTS) + 1} report identities, README links, local navigation, runtime assets and nine gallery capture checksums.")


if __name__ == "__main__":
    main()
