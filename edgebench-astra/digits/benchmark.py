"""Offline CPU benchmark. No installer, network or pickle required."""
import argparse
import hashlib
import json
import platform
from pathlib import Path
from time import perf_counter_ns

import numpy as np
import scipy
import sklearn
from sklearn.datasets import load_digits
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix
from sklearn.model_selection import train_test_split
from threadpoolctl import threadpool_limits

SEED = 730
WARMUPS = 24
HERE = Path(__file__).resolve().parent


def train():
    x, y = load_digits(return_X_y=True)
    train_ids, test_ids = train_test_split(
        np.arange(len(y)), test_size=360, stratify=y, random_state=SEED
    )
    model = LogisticRegression(C=1.0, solver="lbfgs", max_iter=1000, tol=1e-8)
    model.fit(x[train_ids] / 16, y[train_ids])
    if model.n_iter_.max() >= model.max_iter:
        raise RuntimeError("Optimizer failed to converge")
    inputs = x[test_ids] / 16
    actual = y[test_ids]
    scores = model.predict_proba(inputs)
    predicted = scores.argmax(axis=1)
    # Show one correct example per digit and the most confident error.
    good = predicted == actual
    chosen = [np.flatnonzero(good & (actual == i))[0] for i in range(10)]
    wrong = np.flatnonzero(~good)
    chosen.append(wrong[scores[wrong].max(axis=1).argmax()])
    report = {
        "source": "sklearn.datasets.load_digits",
        "seed": SEED, "train": len(train_ids), "test": len(test_ids),
        "test_ids_sha256": hashlib.sha256(test_ids.astype("<i4").tobytes()).hexdigest(),
        "confusion": confusion_matrix(actual, predicted).tolist(),
        "correct": int(good.sum()),
        "weights": model.coef_.tolist(), "bias": model.intercept_.tolist(),
        "examples": [
            {"id": int(test_ids[i]), "label": int(actual[i]),
             "pixels": x[test_ids[i]].astype(int).tolist(), "scores": scores[i].tolist()}
            for i in chosen
        ],
    }
    return model, inputs, scores, report


def measure(model, inputs, scores):
    durations = []
    for i in range(-WARMUPS, len(inputs)):
        row = inputs[i:i+1] if i >= 0 else inputs[:1]
        start = perf_counter_ns()
        result = model.predict_proba(row)
        elapsed = perf_counter_ns() - start
        if i >= 0:
            np.testing.assert_allclose(result[0], scores[i], rtol=0, atol=1e-12)
            durations.append(elapsed)
    return {
        "runtime": [platform.system(), platform.machine(), platform.python_version(),
                    sklearn.__version__, np.__version__, scipy.__version__],
        "warmups": WARMUPS, "elapsed_ns": durations,
        "p50_ns": sorted(durations)[179], "p95_ns": sorted(durations)[341],
    }


def encode(data):
    return "const run = " + json.dumps(data, allow_nan=False, indent=1) + ";\n"


def verify(data, expected):
    timing = data["timing"]
    ns = timing["elapsed_ns"]
    if len(ns) != 360 or any(type(t) is not int or t <= 0 for t in ns):
        raise ValueError("Invalid samples")
    if (timing["warmups"], timing["p50_ns"], timing["p95_ns"]) != (
            WARMUPS, sorted(ns)[179], sorted(ns)[341]):
        raise ValueError("Invalid timing summary")
    for key, value in expected.items():
        if key in ("weights", "bias"):
            np.testing.assert_allclose(data[key], value, rtol=0, atol=1e-7)
        elif key == "examples":
            for a, b in zip(data[key], value, strict=True):
                np.testing.assert_allclose(a["scores"], b["scores"], rtol=0, atol=1e-7)
                if any(a[k] != b[k] for k in ("id", "label", "pixels")):
                    raise ValueError("Incorrect example")
        elif value != data[key]:
            raise ValueError("Mismatch in " + key)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, help="write new evidence file instead of verifying")
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        model, inputs, scores, expected = train()
        if args.out:
            data = dict(expected, timing=measure(model, inputs, scores))
            with args.out.open("x", encoding="utf-8") as f:
                f.write(encode(data))
        else:
            raw = (HERE / "run.js").read_text(encoding="utf-8")
            data = json.loads(raw.removeprefix("const run = ").removesuffix(";\n"))
            if encode(data) != raw:
                raise ValueError("Noncanonical evidence")
        verify(data, expected)
        print(data["correct"], data["timing"]["p50_ns"], data["timing"]["p95_ns"])
