# Rızgar Ozan / Evidence Lab

A portfolio is a collection of inspectable ideas, not a gallery of dashboard templates. The parent identity is editorial and technical: a Rızgar Ozan wordmark, a direct link between a case study and its evidence, intentional type hierarchy, precise language and a quiet signature that returns to the index. It is not an assertion of independent authorship.

## Product-specific art direction

| Case | Visual metaphor | Palette (canvas / ink / accent) |
|---|---|---|
| DocLab | Document review desk, real receipt scan, editable fields | `#E9EDF1` / `#172739` / `#244F89` |
| QueueFoundry | Industrial crash timeline and generation rail | `#161B22` / `#F0EFE8` / `#F2B96A` |
| FrameCheck | Engine replay and tick inspector | `#0E151C` / `#EDEEE6` / `#99EBC2`, divergent states `#FF9E73` |
| DataForge | Reconciliation ledger with dense rows and SQL plans | `#E5E9D2` / `#29291F` / `#9B7938` |
| SignalLens | Timeline and log comparison terminal | `#10171A` / `#E1EEE9` / `#67DBBD` |
| Safety Eval | Editorial risk review and decision table | `#F3DCE3` / `#342923` / `#813B28` |
| PolicyGate | Authorization dossier and audit record | `#F1EEF8` / `#29263C` / `#6C55A1` |
| Research Audit | Typeset reproducibility protocol | `#FFFDFA` / `#222B38` / `#273D70` |
| EdgeBench | Monospace instrument readout, pixel inspection and class score comparison | `#18212A` / `#E4EDF4` / `#9BCCFC` |

Each case uses its own problem-specific hierarchy. Color supports meaning; the UI must not depend on color alone. Keep the shared identity limited to attribution/navigation rather than applying the same hero, card, widget or typography to every report. Use real screenshots and trace data in place of decorative placeholders. The portfolio gallery uses an editorial lead feature, two supporting cases and a compact list rather than a grid of identical cards. Every thumbnail is a real browser capture with a source manifest. All visuals render offline, with no third-party assets.

## Release checks

- Read the README as a first-time reviewer, then execute it from a clean checkout. Label assumptions, synthetic inputs, failed measurements and unreproduced environments.
- Review the working UI at desktop and mobile widths; verify keyboard focus, semantics, overflow and contrast. Exercise its primary action, loading/empty/error states where applicable, and inspect the result.
- Remove generic filler, decorative pills/icons, stock KPI blocks, nested cards, gratuitous gradients and motion. Do not confuse flat styling with good usability.
- Compare with earlier projects. Shared brand is intentional, shared layout by default is not. Retain project-specific charts, logs, controls and real data. Do not create generic dashboards or clones merely to increase the project count.
- Store source, fixtures, test scripts and evidence, not just a screenshot; ensure generators recreate the published artifact. Treat automated checks as signals, not an aesthetic certificate.

See [QUALITY.md](QUALITY.md) for the actual checks and limitations.
