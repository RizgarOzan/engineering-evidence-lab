# Digit inference

Open [index.html](index.html) from disk with JavaScript enabled. Choose one of eleven held-out images and use the arrow keys on the slider to zero the bottom rows. The browser evaluates 640 weights plus ten intercepts and a stable softmax on each change. The initial example (#1553) is an 8 predicted as 1 with an 88.45% score. These scores are uncalibrated. The examples deliberately include the highest-scoring mistake and the first correct prediction per class in split order. Only the full test split estimates accuracy.

## Reproduce from this directory

The saved run used CPython 3.12.16 on Linux x86_64. In a fresh virtual environment provision the packages in [requirements.txt](requirements.txt). For an offline install with prepositioned wheels, use the commented alternative. The training and verification commands require no downloads.

```sh
python -m pip install -r requirements.txt
# For a provisioned offline wheelhouse instead:
# python -m pip install --no-index --find-links "$WHEELHOUSE" -r requirements.txt
python -B benchmark.py
python -B -m unittest -v test_model
node parity.cjs
python -B benchmark.py --out fresh.js
```

Without arguments the benchmark refits and checks [run.js](run.js), the portable data file loaded by the page. The fresh run refuses to overwrite a file. To inspect another run, copy the inspector directory and replace run.js in that copy with fresh.js. Re-run the checks there.

- Scikit-learn 1.8.0 load_digits supplies 1,797 images. The package contains the UCI **test set**. Here it is re-split by class with seed 730 into 1,437 training and 360 test images. This is a new experiment. The same writer may appear on both sides. The test index fingerprint covers the ordered little-endian int32 indices.
- Pixel counts are divided by 16. Multinomial logistic regression uses L2 regularization, C=1, LBFGS and tolerance 1e-8. The confusion matrix has true classes in rows. Accuracy was 348/360 (96.67%). The verifier checks the split fingerprint, classes, examples, scores and coefficients against a refit, allowing 1e-7 absolute numerical drift. BLAS differences can change optimizer results.
- The timed operation is one Python predict_proba call on a pre-normalized row. Training, slicing, warmups and validation are excluded. Native thread pools are limited to one thread. After 24 warmups on the first row, all 360 test rows run sequentially once. Each score vector is checked against batched inference. The monotonic nanosecond durations include Python and estimator overhead. Nearest ranks 180 and 342 give **58.112 µs p50 and 107.190 µs p95**. The verifier checks positive durations and summary consistency. It cannot authenticate the host or original timing. Host load varies. This measures neither browser speed nor LLM, GPU, mobile or production performance.

## Local checks

Two model tests cover the saved evidence and six mutations. Node 24.24.0 matched 110 Python scores within 4.45e-16 absolute error, with a 1e-12 test limit. The optional browser check uses Python Playwright 1.62.0 and a Chromium executable. Supply CHROMIUM_PATH or use Playwright's installed Chromium.

```sh
python -B browser_check.py
# With the repository UI audit dependencies installed
python -B browser_check.py ../../tools/ui-audit/node_modules/axe-core/axe.min.js
```

Offline Chromium at 375 and 1280 px exercised keyboard selection, full masking, reset and the error matrix. Four axe-core 4.14.1 scans reported zero violations and an incomplete mobile contrast check with the matrix expanded. This is a limited automated screen.

## Data credit

E. Alpaydin and C. Kaynak (1998), [Optical Recognition of Handwritten Digits](https://doi.org/10.24432/C50P49), UCI Machine Learning Repository, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The eleven sample arrays and labels retain that license. They are extracted via scikit-learn, stored as integer counts and rendered with optional row masking. Predictions and timings were generated for this experiment.
