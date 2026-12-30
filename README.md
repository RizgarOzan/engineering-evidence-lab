# Engineering Evidence Lab
Original AI-assisted learning prototypes with reproducible synthetic engineering experiments. Generated using GPT-6.3 Astra coding agents and tested locally with Python 3.12. Candidate review and independent practice are pending; these are not professional or production experience.

| Project | Reproduce | Evidence |
|---|---|---|
| [DataForge](dataforge-astra/README.md) | `cd dataforge-astra && python3 -B -m unittest -v` | 15 tests, 100,000 synthetic deliveries, no replay differences |
| [SignalLens](signallens-astra/README.md) | `cd signallens-astra && python3 -B -m unittest -v` | 14 tests, 24 synthetic cases and 3 intentional regressions |
| [QueueFoundry](queuefoundry-astra/README.md) | `cd queuefoundry-astra && python3 -B -m unittest -v` | 11 tests, actual three-worker SIGKILL/SQLite contention/fencing experiment of a simulated receipt; [process evidence](queuefoundry-astra/evidence/process-recovery.json) |
| [DocLab](doclab-astra/README.md) | `cd doclab-astra && python3 -B -m unittest -v` | 22 tests; paired cluster bootstrap of 12 synthetic originals ([report](doclab-astra/paired_evidence/comparison.md)); 128 true OCR invocations and synthetic review; public demo includes four samples and all aggregate statistics |
| [FrameCheck](framecheck-astra/README.md) | `cd framecheck-astra && make check` | 7 standalone and 8 engine-linked checks, actual C++20 build |
| [EdgeBench](edgebench-astra/README.md) | `cd edgebench-astra && python3 -B -m unittest -v` | 14 tests, 10 CPU-only calibration rows; no local inference |

| [Safety Eval](safety-eval-astra/README.md) | `cd safety-eval-astra && python3 -B -m unittest -v` | 15 tests, 660 held-out synthetic cases, 177 reviews vs. 165 budget, 2 false-safe / 255 holds, 131 false-deny / 405 eligible; [report](safety-eval-astra/demo/index.html) |
| [PolicyGate](policygate-astra/README.md) | `cd policygate-astra && python3 -B -m unittest -v` | 15 tests, 18 audit events, 2 committed local mock writes, concurrent replay deduplicated; [report](policygate-astra/index.html) |
| [Research Audit](research-audit-astra/README.md) | `cd research-audit-astra && python3 -B -m unittest -v` | 15 tests, 9 synthetic scenarios, 17 actual CLI calls, reproducibility and content-addressed manifests; [report](research-audit-astra/evidence/report.html) |

All 128 standalone tests were independently rerun by the coordinating assistant across 30–31 December 2026 (83 in the first wave and 45 in the three safety/research prototypes). The additional prototypes use simulated scores, synthetic fixtures, and local mock operations; no real AI model, account, production system or research publication is claimed. The HTML files show actual local run reports; they do not provide a live backend. Python/SQLite, Tesseract and C++20, with CPU-only calibration. PostgreSQL, Go, OpenTelemetry, inference and production systems were not validated.

Open the [live evidence browser](https://rizgarozan.github.io/engineering-evidence-lab/), or open `index.html` locally. Each project has an implementation, tests, recorded runs and technical walkthrough. No private data, production claims or paid services.
