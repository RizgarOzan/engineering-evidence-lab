# Verification and claim boundaries

The evidence reports are case-study artifacts rather than product demos backed by production services. Fixtures are synthetic except for the attributed public digits dataset samples in EdgeBench. An experiment can report a failure even when its implementation tests pass.

## Reproduction checklist

1. Follow the individual README's prerequisites and run its standalone test suite in a fresh checkout.
2. For a measured result, use the provided command with a fresh output path. Keep the original saved evidence separate. Compare the recorded method and data, not just a headline number.
3. Run `python -B tools/check_artifacts.py` from the root to verify local links, navigation, and report identity. The root [CI workflow](.github/workflows/checks.yml) reproduces the standalone suite, two Node UI smoke tests, artifact-quality check, and the [rendered UI audit](tools/ui-audit/README.md). FrameCheck's extra engine-backed suite requires the pinned engine revision; it is separate from the root CI. EdgeBench's CPU verification validates a saved run, rather than asserting the same latency on every machine.
4. All nine original static reports were opened on the public site in Chromium at desktop width on 31 Dec 2026. Interactions exercised: SignalLens regression filter (3 visible cases), FrameCheck tick 8 rejoin, Safety Eval 75% prevalence scenario, DocLab corrected total and JSON download, and PolicyGate event expansion. The original deployment showed no horizontal overflow at that viewport. All nine redesigned reports and the index were also exercised in a separate offline Chromium run at 375px and 1280px, with 32 default or expanded state scans. The run found no page overflow or detected axe-core WCAG A/AA violations; seven state scans returned a color-contrast item requiring manual inspection. This is not full accessibility certification. [Axe results](tools/ui-audit/recorded-axe.json). Impeccable reported one static contrast warning for EdgeBench (the detector inferred black text rather than the computed light text on a dark background; rendered axe checks found no violation) and one advisory: repeated numeric en-dashes are valid timing intervals in SignalLens. [Detector output](tools/ui-audit/recorded-detector.json). The actual DocLab downloaded JSON was parsed in the offline browser test. See [DESIGN.md](DESIGN.md).
5. For DocLab, the public example intentionally embeds four variants of one held-out receipt and shows aggregate results from the entire experiment. `dashboard.py --public-sample` regenerates this compact report from saved numeric evidence plus the generator. The full benchmark creates its own scan files; tests do not require unpublished binaries. Run both Node smoke-test variants as documented.

6. EdgeBench now includes actual classical model inference: a stratified 1,437/360 split of the scikit-learn digits data, 348 correct test predictions, Python/JavaScript parity on 110 scores, and actual single-image CPU timings. The test set is not writer-independent and the UCI original test data was re-split; see [method and license](edgebench-astra/digits/README.md). The model is not an LLM; no GPU or phone benchmark.
7. All nine project thumbnails were captured from the real report in offline Chromium at 1280×860. [Gallery manifest](gallery/manifest.json) records image and report hashes, not a guarantee of identical rendering across platforms.

## What can and cannot be inferred

| Case study | Demonstrated | Not demonstrated |
|---|---|---|
| DataForge | SQLite transactions, replay and independent SQL reconciliation, synthetic corpus | Real source API, PostgreSQL, production ingestion throughput |
| QueueFoundry | Process crash, lock, and fenced recovery on a single SQLite host | Real notification delivery, distributed queue or exactly-once external side effects |
| DocLab | Real Tesseract OCR, exact money validation and paired evaluation | Real customer receipts, general rotation detection, production extraction SLA |
| FrameCheck | C++20 standalone comparison; earlier independent engine-linked verification with deliberately different inputs | Engine nondeterminism, cryptographic integrity, cross-platform verified benchmark |
| SignalLens | Deterministic trace differences and deliberately introduced regressions | Real LLM or tool endpoint behavior |
| Safety Eval | Calibration, threshold selection and held-out synthetic negative results | Actual model safety, calibrated live probabilities, safety guarantees |
| PolicyGate | Exact in-process authorization and transactional local audit under a stated threat model | Arbitrary Python isolation, network authentication, signature-backed audit |
| Research Audit | Manifest and compatibility checks, exact tolerance arithmetic and synthetic sensor measurement | Signed provenance, real research reproducibility of arbitrary workloads or evidence of model safety |
| EdgeBench | Real CPU calibration, real classical digit model inference, browser score parity, stream parser against mock and loopback responses | LLM inference, GPU/phone performance, writer-independent split |

The code, reports and fixture data are provided for inspection. Original software and documentation are offered under [MIT](LICENSE); third-party material retains its own terms in [NOTICE.md](NOTICE.md). None of these case studies should be represented as professional employment, independent authorship without AI assistance, or a production service.
