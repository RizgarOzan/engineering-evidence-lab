"""Verify repository-local navigation and the identity of the nine public reports."""
from html.parser import HTMLParser
from pathlib import Path
import re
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
    for href in index.links:
        check_link(ROOT / "index.html", href, errors)
    for path in ROOT.rglob("*.md"):
        if any(part.startswith(".") for part in path.relative_to(ROOT).parts):
            continue
        for target in re.findall(r"\]\(([^\s)]+)\)", path.read_text(encoding="utf-8")):
            check_link(path, target, errors)
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Verified {len(REPORTS)} report identities, README links, local navigation and runtime asset origins.")


if __name__ == "__main__":
    main()
