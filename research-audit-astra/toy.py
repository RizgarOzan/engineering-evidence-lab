"""Create an integer sensor calibration exercise. There is no learned model."""
from decimal import Decimal
import hashlib
from pathlib import Path
from random import Random


def measure(seed=41):
    rng = Random(seed)
    samples = rng.sample(range(100, 1000), 16)
    rows = []
    for i, observed in enumerate(samples):
        # Eight calibration samples establish the median bias. The eight
        # holdouts alternate between two residual magnitudes in random order.
        residual = 0 if i < 8 else rng.choice((-1, 1)) * (1 + i % 2)
        rows.append({"id":f"sensor-{i:02d}", "split":"train" if i < 8 else "test",
                     "features":[observed], "target":observed + 7 + residual})
    offsets = sorted(r["target"] - r["features"][0] for r in rows if r["split"] == "train")
    bias = offsets[len(offsets)//2]
    errors = [abs(r["features"][0]+bias-r["target"]) for r in rows if r["split"] == "test"]
    return {"schema":1, "seed":seed, "config":{"estimator":"upper_median_bias", "sensor":"synthetic"},
            "source_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "data":rows, "metrics":[
                {"name":"mae","unit":"ticks","value":str(Decimal(sum(errors))/len(errors))},
                {"name":"max_error","unit":"ticks","value":str(max(errors))},
            ]}
