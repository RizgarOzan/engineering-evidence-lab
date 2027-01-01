# DocLab • When a confident receipt reader loses a digit

[![Screenshot of the actual receipt review desk with original scan and extracted fields](../gallery/doclab.jpg)](https://rizgarozan.github.io/engineering-evidence-lab/doclab-astra/evidence/report.html)

[Live demo](https://rizgarozan.github.io/engineering-evidence-lab/doclab-astra/evidence/report.html) · [Project index](../README.md)

A damaged receipt showed a subtotal of **112.52** and tax of **9.00**. Tesseract returned **21.52** for the total with a confidence score of **95.57**. Decimal arithmetic flagged the mismatch. The paired clean scan confirmed **121.52**.

[Open the offline review dashboard](evidence/report.html) after downloading • [Raw results](evidence/report.json) • [Turkish walkthrough](WALKTHROUGH.tr.md)

The GitHub edition embeds a representative four-scan review sample and all aggregate metrics. The complete scan set is reproducible from the generator below; original PNGs are not committed as binary files. Regenerate the entire report with the command sequence below.

## Reproduce

Use Python 3.12, Tesseract 5 with English trained data, and DejaVu Sans, Sans Bold and Sans Mono TTFs on the system font path. On Debian the system packages are tesseract-ocr, tesseract-ocr-eng and fonts-dejavu-core. The recorded environment used Linux x86_64, Python 3.12.16, Tesseract 5.5.0 and the versions in requirements.txt. The model checksum is in report.json. A fresh Python environment needs the pinned dependencies. OCR and evaluation run offline after installation.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
tesseract --list-langs
python -B -m unittest -v
node check_dashboard.cjs # optional, Node.js
python -B dashboard.py evidence/report.json --public-sample --out public-replay.html
python -B benchmark.py --seed 57 --out rerun
python -B extract.py rerun/scans/heldout-00-faded.png
python -B dashboard.py rerun/report.json
python -B review.py evidence/report.json evidence/example-patch.json reviewed.json
```

Open `public-replay.html` for the compact public edition (rebuilt from the existing measurements, no OCR rerun), or `rerun/report.html` for the complete fresh run. Test the full report with `node check_dashboard.cjs rerun/report.html 48`. No generated scan files are required for the unit tests. The regenerated compact payload was compared to the previously published payload in the recorded environment and was identical. A fresh run on 31 Dec 2026 repeated all 128 OCR calls and reproduced the held-out quality totals (148 and 228 exact fields); timings changed. The full 48-scan HTML also passed the Node smoke check. Results may vary across environments. The separate [example patch](evidence/example-patch.json) simulates a review by consulting the clean paired image. It was created after scoring. The validated [audit record](evidence/reviewed.json) preserves the previous value and flags. The report and measurements stay immutable. To try the UI, use the first flagged case, inspect the paired clean scan, enter 121.52, give a reason and export. Validate the exported JSON by substituting its path for the example patch and choosing a fresh output filename. The command rejects stale values, unknown cases, invalid schemas and unbalanced totals. A review is a local record, not authenticated approval.

## Experiment

The synthetic corpus contains **16 original receipts** with five target strings per receipt. Four development originals and 12 held-out originals use different identifier ranges, fictional vendor names, fonts, value alignment and field ordering. The generator assigns splits before rendering. Each original contributes exactly four related images to one split. There are 64 scans total and 128 actual Tesseract subprocess calls. No training or fine-tuning was performed. The model and parsing rules are shared. The evaluation compares preprocessing pipelines.

- **Raw** sends the grayscale image straight to Tesseract in English single-block mode (PSM 6).
- **Prepared** assumes portrait images were turned 90° counterclockwise, restores orientation, stretches contrast, searches −6° to +6° by horizontal ink concentration and doubles small scans. Both paths read TSV, extract labeled lines and flag duplicate labels or minimum word confidence below 80. Confidence is an engine score, not a probability.
- **Validation** requires a six-digit ID, a real ISO calendar date and three decimal strings with two fractional digits. Pydantic validates the shape and Decimal checks subtotal plus tax equals total. Failed checks go to review. Nothing silently rewrites an OCR result.

### Recorded held-out results

Each condition has 12 scans and 60 expected fields. Inputs were generated with seed 57. Every score excludes manual corrections.

| Condition | Raw exact fields | Prepared exact fields | Prepared exact scans | Prepared to review |
|---|---:|---:|---:|---:|
| Clean | 60/60 | 60/60 | 12/12 | 0 |
| Low resolution, noise, blur and skew | 40/60 | 60/60 | 12/12 | 0 |
| Sideways, one fixed direction | 0/60 | 60/60 | 12/12 | 0 |
| Obscured total | 48/60 | 48/60 | 0/12 | 12 |
| **Total** | **148/240** | **228/240** | **36/48** | **12** |

Exact field accuracy went from 61.67% to 95.00%. **60 of the 80 recovered fields came from the known rotation convention.** Excluding sideways images, the same comparison is 148/180 versus 168/180. All remaining prepared errors were wrong totals. All twelve were routed to review on these fixtures. A coherent but incorrect set of values can still pass. The 48 images come from 12 held-out originals and must not be treated as independent real-world receipts.

Micro-F1 counts each exact field and value pair as a hit and equals twice the hits divided by predicted plus expected fields. Raw F1 was 0.72372 and prepared F1 was 0.95. A wrong value counts as both a false positive and a false negative. A missing value only contributes a false negative. JSON includes per-field counts, missing versus wrong values, confidence, transcript, review decisions and per-call elapsed times.

Median / nearest-rank p95 latency was 181.351 / 285.289 ms raw and 176.930 / 217.728 ms prepared. One sequential pass alternated pipeline order by original. Time includes preparation, in-memory PNG encoding, process launch, OCR and validation. It excludes fixture creation, file reads and reporting. These observed timings do not establish a general speedup.

## Tests, boundaries and provenance

[Original 11 unittest cases](evidence/tests.txt) exercise actual OCR on clean and sideways development scans, bad files, confidence and ambiguity, calendar and amount validation, correction isolation, deterministic fixtures and score recomputation. With Node available, run `node check_dashboard.cjs` for a separate script-flow check using DOM doubles. The published four-scan dashboard was checked in a live Chromium browser on 31 December 2026: the scan rendered, the incorrect total could be edited and a review JSON download was issued. The Node smoke test also checks invalid amounts and reset behavior; the browser download contents were not separately parsed in that session.

The figures only cover two related English layouts, four controlled conditions and synthetic amounts. Arbitrary orientation, multi-page PDFs, hostile uploads, other currencies, locale parsing, background queues, production access control and calibrated confidence are outside scope. The single-image CLI accepts trusted local raster files up to six megapixels. Reports include OCR text and images. Keep real customer content out of this demo. Before wider use, test more vendors split by vendor and source, mixed rotation directions and several confidence thresholds on a dedicated validation set. Compare multiple OCR engines only with untouched independent test data.

The 64 benchmark scans come from fixtures.py, with no external customer dataset. Tesseract and its installed English tessdata_fast weights use Apache-2.0. The environment's DejaVu font package uses the Bitstream Vera license with public-domain DejaVu changes. No weights, font binaries or third-party scans are bundled. Rendered pixels and OCR output may vary across font and engine versions.

## Additional paired evaluation

See [paired bootstrap report](paired_evidence/comparison.md) and [numeric evidence](paired_evidence/comparison.json). 11 additional tests cover pairing and reproducibility. Two more tests cover the public dashboard reconstruction and wrong-truth rejection (24 in the [recorded run](evidence/qa-tests.txt)). The result is +33.33 percentage points [29.58, 37.08] in this fixed synthetic mix, or +11.11 [6.11, 16.11] without the fixed sideways condition. No generalization to real receipts.

## Can the reader tell tax from subtotal?

Run `python -B counter.py` to compare the existing Birch preset with [Paper Moon](counter.py). Both render the same invented sale (426831, 2026-04-17, 19.87 + 1.13 = 21.00). Paper Moon right-aligns the amounts, prints total first, then tax and subtotal, and moves the date and ID below a rule. This is one sale rendered twice, outside the scored corpus.

The table counts exact fields from 12 OCR calls on Linux x86_64, Python 3.12.3, the pinned packages, DejaVu 2.37 and Tesseract 5.5.0 with English data and Pillow RAQM layout.

| Capture | Birch raw | Birch prepared | Paper Moon raw | Paper Moon prepared |
|---|---:|---:|---:|---:|
| Upright | 5/5 | 5/5 | 5/5 | 5/5 |
| 90° counterclockwise | 0/5 | 5/5 | 0/5 | 5/5 |
| 90° clockwise | 0/5 | 0/5 | 0/5 | 0/5 |

Every 0/5 returned five missing-field flags. Every 5/5 had an empty review list. Preparation turns **every** portrait clockwise, so the opposite capture ends up upside down. The script prints fields and review flags for each run.

[Three tests](test_counter.py) use real OCR on counterclockwise captures. They check line order and exact strings, exchange the two addends on the paper (the sum still balances), then separately print a total one cent short. The reader must keep `20.99` and flag `unbalanced`.

### Separate check of the original seed-57 receipts

From `doclab-astra/`, in the environment above with RAQM available (including the FriBidi runtime), run

```sh
OMP_THREAD_LIMIT=1 python -B compare_layouts.py > layout-rerun.json
diff -u layout-comparison.json layout-rerun.json
```

[compare_layouts.py](compare_layouts.py) passes `layout_engine=ImageFont.Layout.RAQM`, then `ImageFont.Layout.BASIC`, to the fixture fonts. It checks the actual engine and stops on fallback. No system library changes are needed. Each run uses a fresh temporary directory and all 128 OCR calls, including development scans. Only the 48 held-out scans appear in the [comparison](layout-comparison.json). The reference stays read-only. Timing is excluded. Check the environment and font hashes if the diff shows changes.

| Layout | Raw exact / 240 | Raw sent to review | Prepared exact / 240 | Prepared sent to review |
|---|---:|---:|---:|---:|
| RAQM | 148 | 34 | 228 | 12 |
| BASIC | 145 | 32 | 227 | 15 |

`fields_changed` and `review_changed` list IDs whose field dictionaries or review lists differ from [the saved run](evidence/report.json). RAQM matched both for every held-out scan. BASIC changed four prepared review lists but added only three scans to review. The fourth, `heldout-03-faded`, already had an imbalance. On `heldout-06-skew`, the prepared reader saw `225,05` instead of `225.05`. These results describe this generator and environment.
