"""Optional local UI check. Requires Playwright and installed Chromium."""
import json
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright

demo = Path(__file__).resolve().parent / "demo"
result = json.loads((demo / "report.json").read_text(encoding="utf8"))
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=None if Path(pw.chromium.executable_path).exists() else shutil.which("chromium"), headless=True)
    for width in (375, 1280):
        page = browser.new_page(viewport={"width": width, "height": 864}, offline=True)
        page.goto((demo / "index.html").as_uri())
        assert page.locator("section:visible").count() == 1
        for i, item in enumerate(result["shift"]):
            page.locator(f'label[for="rate-{i}"]').click()
            assert page.locator(f"#panel-{i}").is_visible()
            assert page.locator("section:visible").count() == 1
            assert page.locator(f"#panel-{i} strong").inner_text() == f'{item["hold_among_allowed"]:.2%}'
        for control in page.locator("summary").all():
            control.click()
        assert page.locator("table:visible").count() == 4
        assert page.locator("body").evaluate("(node) => node.scrollWidth <= window.innerWidth")
        print(f"{width}px offline · all scenarios and details passed")
        page.close()
    browser.close()
