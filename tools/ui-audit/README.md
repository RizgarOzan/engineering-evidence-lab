# UI release checks

Run from this directory with Node 22 or newer. The checks open the eleven local HTML files offline; they neither connect to a production service nor use credentials.

```sh
npm ci --ignore-scripts
npx playwright install chromium
npm run audit
npm run detect
```

For Linux CI or a restricted executor where the Playwright browser CDN is unavailable, use `npm run audit:bundled` instead of installing Chromium separately. It launches the version-pinned Chromium binary from the npm dependency (no browser CDN download).

The real-browser test checks 375px and 1280px widths, default/expanded states, key controls and downloaded synthetic review JSON. axe-core runs WCAG A/AA checks; its incomplete/manual-review cases are not automatically passed as accessible. Set `UI_AUDIT_OUTPUT` to save full machine-readable results. For a separately provisioned compatible Chromium, set `CHROMIUM_PATH` to its executable. `CHROMIUM_SINGLE_PROCESS=1` is an optional constrained-executor launch setting only.

Impeccable's detector performs a static anti-template review without project ignores; its findings require human judgment. Numeric time intervals, justified paper palettes and real product branding should not be changed merely to appease an unreliable pattern match. A successful result does not establish visual originality or full WCAG compliance.

Refresh actual report screenshots only after a visible change with `npm run capture` (or `npm run capture:bundled` on Linux). The gallery manifest and root artifact check ensure image and source bytes are tracked.

See the root [verification guide](../../QUALITY.md) and [design principles](../../DESIGN.md).
