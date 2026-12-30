"""Optional local Chromium smoke test. Pass a local axe.min.js for WCAG scans."""
import os, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"), args=["--no-zygote","--single-process"])
    for width in (375, 1280):
        page = browser.new_page(viewport={"width": width, "height": 940}, offline=True)
        errors = []
        page.on("pageerror", lambda error: errors.append(error))
        page.goto(Path(__file__).with_name("index.html").resolve().as_uri())
        def check():
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors, errors
            if len(sys.argv) == 2:
                result = page.evaluate("""async () => {
                   const {violations, incomplete} = await axe.run({runOnly:{
                     type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}});
                   return [violations.map(v=>v.id), incomplete.map(v=>v.id)]
                }""")
                print(width, "violations, incomplete", result)
                assert not result[0], result
        if len(sys.argv) == 2:
            page.evaluate(Path(sys.argv[1]).read_text())
        check()
        if os.getenv("SCREENSHOTS"): page.screenshot(path=f"view-{width}.png")
        assert page.inner_text("#readout") == "Label 8 → predicted 1"
        assert page.inner_text(".winner span:last-child") == "88.45%"
        page.focus("#sample")
        page.keyboard.press("Home")
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement.id") == "mask"
        assert page.inner_text("#readout") == "Label 0 → predicted 0"
        page.keyboard.press("End")
        assert page.locator(".covered").count() == 64
        assert page.inner_text(".winner span:last-child") != "99.67%"
        page.keyboard.press("Tab")
        page.keyboard.press("Enter")
        assert page.locator(".covered").count() == 0
        assert page.inner_text(".winner span:last-child") == "99.67%"
        page.press("summary", "Enter")
        assert page.locator("td").count() == 100
        assert sum(map(int, page.locator("td.error").all_inner_texts())) == 12
        check()
        # Keep contexts alive until single-process Chromium exits.
    browser.close()
