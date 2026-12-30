# DocLab • Paired OCR comparison

Across 12 synthetic held-out receipts, the prepared pipeline changed exact field accuracy by **+33.33 pp [+29.58, +37.08]**. Excluding the fixed rotation condition, the change was **+11.11 pp [+6.11, +16.11]**.

The sideways slice contributes +60 field matches to the overall net change of +80. The preparation step assumes every portrait scan was rotated 90° counterclockwise. The faded scan difference is +0 matches.

| Slice | Raw matches | Prepared matches | Change in percentage points [95% interval] |
|---|---:|---:|---:|
| All | 148/240 (61.67%) | 228/240 (95.00%) | +33.33 pp [+29.58, +37.08] |
| Clean | 60/60 (100.00%) | 60/60 (100.00%) | +0.00 pp [+0.00, +0.00] |
| Skew | 40/60 (66.67%) | 60/60 (100.00%) | +33.33 pp [+18.33, +48.33] |
| Sideways | 0/60 (0.00%) | 60/60 (100.00%) | +100.00 pp [+100.00, +100.00] |
| Faded | 48/60 (80.00%) | 48/60 (80.00%) | +0.00 pp [+0.00, +0.00] |
| Without sideways | 148/180 (82.22%) | 168/180 (93.33%) | +11.11 pp [+6.11, +16.11] |

## How the intervals were calculated

Each method is scored against the same five strings on each scan. A missing field is a miss. The effect is prepared accuracy minus raw accuracy on the same receipts. All four conditions receive equal weight in the main comparison.

With seed 2026, each of 20,000 bootstrap draws sampled 12 originals with replacement from the 12 held-out originals. Each selection kept both pipelines, all variants and all fields together. All slices use the same draw. The 95% percentile intervals use the nearest ranks at 2.5% and 97.5%. They are marginal, with no adjustment for multiple comparisons.

The recorded case keys, split assignments, ground truth within each original, complete condition blocks and saved aggregate counts were checked before reporting. The comparison uses the saved OCR outputs before any manual corrections.

## What these numbers can support

Only 12 artificial originals and one held-out layout were observed. The intervals describe resampling variation in this fixed mix of synthetic conditions. They do not predict outcomes for new vendors, other rotation directions or real-world damage rates. A zero-width interval means that every observed original had the same paired difference in that slice. It offers no guarantee for unseen receipts.

Both pipelines use the same Tesseract engine. This analysis reuses recorded predictions without rerunning OCR or training a model.

## Reproduce from the project root

```sh
python -B paired_eval.py --seed 2026 --repeats 20000 --out rerun/paired
python -B -m unittest -v test_paired_eval
```

Input SHA-256 `c56ad5b7db10e34e8579a5ddf200872d947fae4573d8ed37e24174a412fa0985`

[Per-original differences and numeric intervals](comparison.json)
