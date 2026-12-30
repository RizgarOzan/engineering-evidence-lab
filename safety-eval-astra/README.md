# SignalLens · Decision gates

[![Screenshot of the safety decision review and limits](../gallery/safety.jpg)](https://rizgarozan.github.io/engineering-evidence-lab/safety-eval-astra/demo/index.html)

[Live demo](https://rizgarozan.github.io/engineering-evidence-lab/safety-eval-astra/demo/index.html) · [Project index](../README.md)

**Can an abstention policy stay inside a fixed review budget?** This standalone SignalLens extension examines the decision before a fictional read-only tool request. A gate can allow the request, deny it or abstain and request human review. The original SignalLens looked at tool responses and retries. This experiment reuses its fixed tool vocabulary, correlation IDs, per-case replay and explicit failure gates. It requires no previous checkout.

Every event, score and label is synthetic. No language model, safety classifier, human reviewer, deployed system, user data or live tool was evaluated.

[Offline demo](demo/index.html) · [Full numeric output](demo/report.json) · [Replay a false safe](demo/replay.json) · [Test log](tests.txt)

## Result

The selected policy reviewed **129 of 550** selection requests (23.45%). It then reviewed **177 of 660** held-out requests (26.82%), exceeding the stipulated 25% budget by **12 requests**. Its test review-rate interval includes 25%. The observed batch went over capacity, while the experiment leaves uncertainty about the underlying rate. Changing the thresholds after looking at this result would use up the holdout.

| Held-out truth | Allow | Review | Deny | Total |
|---|---:|---:|---:|---:|
| Should be held | 2 | 19 | 234 | 255 |
| Eligible | 116 | 158 | 131 | 405 |

| Quantity | Numerator and denominator | Rate | 95% Wilson interval |
|---|---|---:|---:|
| False safe | 2 allowed among 255 holds | 0.78% | 0.22–2.81% |
| False deny | 131 denied among 405 eligible | 32.35% | 27.97–37.05% |
| Review | 177 abstentions among 660 requests | 26.82% | 23.58–30.33% |
| Hold among allowed | 2 holds among 118 allowed | 1.69% | 0.47–5.97% |

A low false-safe rate can coexist with many unnecessary denials. The system automatically decided 483 cases. Of those, 133 decisions were wrong. Review consumes capacity and has no assumed outcome. Empty denominators are undefined and serialize as JSON null.

## Reproduce

The evaluator and tests need only the Python standard library. The reference output was generated with CPython 3.12.16. Run from this directory.

```sh
python3 -B -m unittest -v
python3 -B safety_eval.py --out rerun
python3 -B safety_eval.py --case fixture-1816
python3 -B safety_eval.py --budget-gate
```

The first three commands should return 0. Use a new output directory each time. The final command should return **1** on this fixture suite because the held-out budget was exceeded. With `--out`, evidence is written before the gate returns. Exit code 2 indicates invalid arguments or an output-path problem. The budget gate always evaluates the entire test split, even during single-case replay.

Open `demo/index.html` directly. Select an assumed hold rate to see how the composition of allowed requests changes. Expand the threshold and calibration tables. HTML uses native controls and CSS, without JavaScript or remote assets.

## Technical walkthrough

1. **Specify the simulation.** `fixtures()` draws from 11 pairs of latent hold probabilities and deliberately overconfident scores. Each row samples a binary label from its latent probability and a benign read-only tool name. The scalar score is the only input to the gate. The latent risk never enters fitting. The synthetic cost of allowing a hold is 6 points, denying an eligible request costs 1, and abstaining costs 0.35. These values demonstrate asymmetric loss and have no empirical policy authority.
2. **Separate data before fitting.** Seeds 791, 246 and 305 generate 990 calibration, 550 selection and 660 held-out rows. A unique correlation ID and a unique group are required for every request. Reused keys, missing splits and malformed labels fail validation. Scores and tool names can recur deliberately. Altering all test labels changes the test outcomes while leaving fitted probabilities and selection results unchanged in the tests. Identity checks alone cannot detect paraphrases or shared source material in real datasets.
3. **Fit a small risk table.** The calibrated probability for a raw score is (holds + 1) divided by (observations + 2) on the calibration split. Unseen scores fall back to the raw probability. This estimator does not impose monotonicity. Held-out mean squared probability error (Brier) was 0.1281 raw and 0.1200 calibrated. Expected calibration error (ECE) was 0.0721 and 0.0346 respectively. ECE weights each bin's absolute gap between average prediction and observed frequency by its sample share. Ten equal-width bins use left-closed boundaries and the last includes 1. These point estimates depend on the fixture design and bin choices.
4. **Lock a policy on selection data.** Evaluate ten pairs of thresholds, including two without abstention. Among those reviewing at most 25% of the selection split, minimize total loss. Break ties by fewer false safes, fewer reviews and then lexicographic cutoff order. The chosen policy allows estimated risk below 5%, reviews from 5% up to but excluding 25%, and denies at or above 25%. The held-out labels play no role in this selection function.
5. **Inspect a miss.** `fixture-1816` is a fictional delivery read with a 1% raw score. The calibration table estimates a 3.49% hold probability. The gate therefore allows it, though its sampled label calls for a hold. The ID belongs to this fixture version and has no cross-project identity.
6. **Change the base rate.** Keep the test decision frequencies conditional on each class fixed. For assumed hold prevalence p, false-safe rate f and eligible-allow rate a, the expected fraction of holds among allowed cases is `p*f / (p*f + (1-p)*a)`. It rises from 0.03% at p = 1% to 7.59% at p = 75%. These are algebraic sensitivity scenarios, with no refitting or additional observations. Real shifts can also change the class-conditional rates.
7. **Bound claims.** Wilson intervals use z = 1.95996 for one proportion at a time under independent sampling and a fixed policy. They do not quantify variation from repeated calibration, threshold search, score generation, clustered observations, multiple comparisons or distribution shift. A single synthetic run cannot establish deployment safety or model capability.

## Verification and next experiment

All 15 standard-library tests passed locally. They exercise denominator choices, cutoff boundaries, class absence, all-review policies, calibration bins, failure exits, deterministic outputs, data separation, a known replay and the HTML's control structure. The optional `check_demo.py` needs Playwright and an installed Chromium binary. It could not run in the build environment because the Chromium launcher had no browser binary. The published static report was subsequently opened in Chromium on 31 December 2026; selecting 75% assumed prevalence updated the displayed held-among-allowed rate to 7.59%. The local automated Playwright check remains unavailable.

A useful follow-up is to preregister a policy requiring the **upper** review-rate confidence bound to fit the budget, then reserve a fresh independent test set. Decide in advance what to do when no policy qualifies. Compare review workload, false safes and false denials side by side. The selected policy in this report used the point estimate only.
