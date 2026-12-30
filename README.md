# Rızgar Ozan — Engineering Evidence Lab

A collection of engineering case studies in data reliability, backend systems, document extraction, simulation debugging and evaluation. Each case starts with one concrete failure mode, examines it with executable code and keeps the original measurements and limits alongside the implementation.

[Browse the interactive evidence reports](https://rizgarozan.github.io/engineering-evidence-lab/) · [CI results](https://github.com/RizgarOzan/engineering-evidence-lab/actions) · [Verification guide](QUALITY.md) · [Contribute](CONTRIBUTING.md) · [MIT license](LICENSE)

[![The real DocLab receipt review workbench](gallery/doclab.jpg)](https://rizgarozan.github.io/engineering-evidence-lab/doclab-astra/evidence/report.html)

The report screenshots in each case README are actual browser captures; [capture manifest and procedure](gallery/README.md).

## Start here

These three case studies show the most complete end-to-end work: a measured workload, a failure or recovery case, and a report that explains the observed behavior.

| Case study | Finding | Explore |
|---|---|---|
| **DocLab** — OCR and validation | Real Tesseract calls on 64 synthetic receipt scans. Held-out exact fields: 148/240 raw → 228/240 prepared. Without the known rotation condition: 148/180 → 168/180. | [Live review](https://rizgarozan.github.io/engineering-evidence-lab/doclab-astra/evidence/report.html) · [Method and code](doclab-astra/README.md) · [Paired evaluation](doclab-astra/paired_evidence/comparison.md) |
| **QueueFoundry** — durable redrive | A real three-process experiment forces SQLite lock contention, process death and stale lease fencing. The receiver is simulated; exactly one local receipt survives. | [Live timeline](https://rizgarozan.github.io/engineering-evidence-lab/queuefoundry-astra/index.html) · [Design](queuefoundry-astra/README.md) · [Process evidence](queuefoundry-astra/evidence/process-recovery.json) |
| **FrameCheck** — deterministic simulation | Two traces end on the same checksum despite four divergent ticks. A linked C++20 build independently recomputes the recorded state; final-hash-only comparison misses the divergence. | [Live inspector](https://rizgarozan.github.io/engineering-evidence-lab/framecheck-astra/index.html) · [Design and fixtures](framecheck-astra/README.md) |

## Further experiments

| Project | Question and result | Code and evidence |
|---|---|---|
| DataForge | Can an interrupted ingestion be safely replayed? 100,000 synthetic deliveries; independent reconciliation finds no cursor or projection differences after replay. | [README](dataforge-astra/README.md) · [Report](https://rizgarozan.github.io/engineering-evidence-lab/dataforge-astra/evidence/run.html) |
| SignalLens | Can a faster retry path hide regressions? Three deliberate regressions are detected in 24 synthetic tool-response cases. | [README](signallens-astra/README.md) · [Report](https://rizgarozan.github.io/engineering-evidence-lab/signallens-astra/demo.html) |
| Safety Eval | Can a fixed abstention policy meet a review budget? The held-out synthetic batch exceeded it by 12 requests; false-safe and false-deny rates are separately reported. | [README](safety-eval-astra/README.md) · [Report](https://rizgarozan.github.io/engineering-evidence-lab/safety-eval-astra/demo/index.html) |
| PolicyGate | Can a document authorize a tool call? Exact approval scope, expiry, retries and local audit are exercised against mock requests, including concurrent duplicates. | [README](policygate-astra/README.md) · [Report](https://rizgarozan.github.io/engineering-evidence-lab/policygate-astra/index.html) |
| Research Audit | Are two experiments comparable? Nine synthetic scenarios test provenance, compatibility, missing metrics, drift and exact tolerance boundaries. | [README](research-audit-astra/README.md) · [Report](https://rizgarozan.github.io/engineering-evidence-lab/research-audit-astra/evidence/report.html) |
| EdgeBench | Actual CPU digit classifier: 348/360 held-out images correct (96.67%); Python/JavaScript score parity. Separate compression calibration and mock LLM adapter. | [README](edgebench-astra/README.md) · [Model inspector](https://rizgarozan.github.io/engineering-evidence-lab/edgebench-astra/digits/index.html) · [CPU calibration](https://rizgarozan.github.io/engineering-evidence-lab/edgebench-astra/calibration/index.html) |

## Reproduce

Clone this repository. Run the commands from each project directory; dependencies and expected nonzero demonstration exits are documented in the linked READMEs.

| Project | Verification | Tests |
|---|---|---:|
| DataForge | `python3 -B -m unittest -v` | 15 |
| SignalLens | `python3 -B -m unittest -v` | 14 |
| QueueFoundry | `python3 -B -m unittest -v` | 11 |
| DocLab | Install Tesseract/English data, DejaVu fonts and pinned Python requirements; `python3 -B -m unittest -v` | 24 |
| FrameCheck | `make check` (C++20, Make, Python) | 7 |
| EdgeBench | `python3 -B -m unittest -v`; `python3 -B verify.py calibration`; [separate digits checks](edgebench-astra/digits/README.md) | 18 + 2 |
| Safety Eval | `python3 -B -m unittest -v` | 15 |
| PolicyGate | `python3 -B -m unittest -v` | 15 |
| Research Audit | `python3 -B -m unittest -v` | 15 |

**136 standalone tests** (including two digits model tests) in the listed suites. The FrameCheck engine-linked suite additionally recorded eight tests in an earlier pinned-engine run. The root CI runs the standalone suites, digits refit and Node score parity, saved calibration verification, DocLab's compact report JavaScript smoke test and FrameCheck's viewer smoke test. A separate [rendered UI audit](tools/ui-audit/README.md) uses pinned Playwright, axe-core and Impeccable tools at mobile and desktop widths. For exact scope and known limitations, see [QUALITY.md](QUALITY.md). For portfolio design principles, see [DESIGN.md](DESIGN.md). Local report files are self-contained and open directly in a browser; no cloud backend is required.

## Scope and attribution

Original learning prototypes assembled with GPT-6.3 Astra coding assistance, with subsequent coordinating-assistant review. Candidate independent practice and review remain pending. The OCR and systems workloads were actually run against synthetic inputs. EdgeBench uses an attributed public handwritten digits dataset to train and evaluate a classical model; it does not measure an LLM. The other AI evaluation, tool-call and policy-gate studies do not test a real language model or external accounts. Recorded metrics are not production performance, customer outcomes, or peer-reviewed research. The aim is to make the evidence inspectable, including negative results and limitations, rather than imply capabilities the experiments did not measure.

## Contribute and license

Independent reproductions, regression tests and bounded new experiments are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and the [open issues](https://github.com/RizgarOzan/engineering-evidence-lab/issues). Original software and documentation are offered under [MIT](LICENSE); third-party datasets and dependencies remain subject to their own terms in [NOTICE.md](NOTICE.md).
