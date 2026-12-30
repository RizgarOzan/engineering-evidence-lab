# Actual report screenshots

These nine images are real report viewports rendered by Chromium, not mockups or edited compositions. The [manifest](manifest.json) records path, source and image SHA-256, viewport, and browser version. DocLab is scrolled to the active receipt review. The screenshot for EdgeBench shows the trained digits classifier, not the CPU compression report. Dataset samples retain their [third-party attribution](../NOTICE.md).

Recreate images after an intentional UI change from `tools/ui-audit` after installing its pinned dependencies:

```sh
npm run capture
# Linux, bundled Chromium fallback
npm run capture:bundled
```

Inspect the actual result. Current screenshot bytes can vary by font rendering and device; the manifest records actual captured bytes, not an assertion of cross-platform pixel equality. Do not overwrite images for unchanged UIs just to generate activity.
