# EdgeBench

[![Screenshot of the actual digit classifier showing a misclassified sample](../gallery/edgebench.jpg)](https://rizgarozan.github.io/engineering-evidence-lab/edgebench-astra/digits/index.html)

[Live demo](https://rizgarozan.github.io/engineering-evidence-lab/edgebench-astra/calibration/index.html) · [Project index](../README.md)

EdgeBench measures two local CPU workloads. The Python 3.10+ standard-library CLI handles compression calibration and a separate Ollama adapter tested with synthetic responses. The optional scikit-learn experiment runs a real handwritten digit classifier. Neither run measures an LLM, GPU or phone.

## Inspect real model inference

Open the [offline digit inspector](digits/index.html) and cover rows of a held-out image to change its prediction. The browser computes scores from exported weights. The Python model classified 348 of 360 test images correctly (96.67%). Its warmed single-row CPU calls measured 58.112 µs p50 and 107.190 µs p95 on this host. [Method, data attribution, reproduction and parity checks](digits/README.md).

## Open the saved demo

Open [calibration/index.html](calibration/index.html) locally in a browser. The page contains no scripts, external assets or network requests. [Raw rows](calibration/samples.csv) and [machine-readable report](calibration/report.json) are available alongside it.

| Workload | Warmups | Samples | p50 elapsed | p95 elapsed | Population SD |
|---|---:|---:|---:|---:|---:|
| zlib 1.4, level 6, 1,081,344 synthetic bytes | 2 | 10 | 29.632 ms | 32.184 ms | 1.189 ms |

This run used Linux x86_64, an Intel Xeon Platinum 8573C and CPython 3.12.16. Only the input and procedure are deterministic. Timing changes with host load. With ten samples, the nearest-rank p95 is the slowest observation.

## Reproduce the checks

From this directory, use a new output path for each run.

```sh
python3 -B -m unittest -v
python3 -B verify.py calibration
python3 -B edgebench.py calibrate --warmups 2 --repeats 10 --out my-cpu-run
python3 -B verify.py my-cpu-run
```

The original [test log](test-results.txt) covers 14 local tests; the [QA log](qa-test-results.txt) adds four evidence-verifier tests (18 total). The standalone workflow file is retained as a template for Python 3.10 and 3.12; the repository root CI has successfully run this project on Python 3.12. The 3.10 matrix has not been verified here. The test server binds only to ephemeral IPv4 loopback. The independent verifier checks the sample order, workload fingerprint, units, CSV/JSON agreement, statistics, report disclaimer, every chart meter value and rendered summary table; tampered visuals and workload parameters are rejected.

## Try a user-provided local model

An operator must first install a compatible local Ollama daemon and a licensed, fully local model of their choice. Verify the license and exact tag against the model source. Keep cloud routing disabled and isolate the server from external networks for an offline run. Substitute real values for the two shell variables below. The CLI has no pull, install, credential or publication option.

```sh
python3 -B edgebench.py infer --model "${LOCAL_MODEL_TAG}" --license "${MODEL_LICENSE_ID}" \
  --port 11434 --timeout 60 --warmups 2 --repeats 10 --out my-local-model
```

The adapter uses the Ollama HTTP contract as implemented by a local fixture. A real installation still needs compatibility testing. It uses a fixed prompt expecting exactly `READY` after trimming whitespace. A model that writes additional text fails the check. The short prompt is useful for a correctness and latency smoke test. It is too short for reliable sustained decoding throughput. The license field is the operator's declaration. The tool cannot verify licensing, prove the provenance of a daemon or establish that a server did not forward requests.

## Engineering walkthrough

1. **Choose a mode.** CPU calibration builds 32,768 synthetic records outside the timed region. Each timed cycle compresses then decompresses one buffer and stops the monotonic clock. Byte equality is checked before accepting a sample. The rate counts original input bytes once, divided by elapsed seconds and 2²⁰.
2. **Pin the runtime.** Inference connects directly to `127.0.0.1`, reads `/api/version` and `/api/tags`, requires an exact tag and digest, and rejects explicit remote markers. The version, tag, digest and available quantization are checked again after the final sample. This catches persistent tag changes, though a transient change between checks can escape detection.
3. **Measure the response.** Each `/api/generate` request uses a fresh connection and the same prompt, seed, output limit and temperature. Client elapsed time starts before the request and ends when the terminal line arrives. First-text latency stops on the first nonempty response string. This may include whitespace or several tokens. Server tokens per second uses reported evaluation count divided by server evaluation duration in seconds. The client never estimates token counts from text.
4. **Reject ambiguous runs.** The parser limits record size, total bytes and line count, rejects duplicate keys, and requires one terminal record with integer counters and a clean end of stream. HTTP redirects are rejected. The timeout applies to individual socket operations, with no global deadline. There are no automatic retries. A failed warmup, failed sample or metadata change suppresses all summary metrics and leaves a header-only CSV. Earlier accepted samples remain in JSON for diagnosis. Fixed error codes avoid echoing endpoint bodies. Settings such as model tag and license are written to disk, so supply public identifiers only.
5. **Inspect uncertainty.** Runs are sequential with one input per request. Warmups are excluded. p50 and p95 use nearest rank, with the population standard deviation and arithmetic mean computed on unrounded values. Client peak RSS is the Python process high-water mark on Linux/macOS. It includes setup and excludes daemon memory. Linux DRM vendor IDs and cgroup limits are best effort. Null means unknown. Device acceleration and model memory are unverified.

Exit code 0 indicates a completed run. Code 1 indicates a failed benchmark with a structured error report. Code 2 indicates invalid CLI arguments or an output directory error. A failed write may leave partial files. Reports from incomplete directories should be discarded.

## Candidate exercise

Start with the fixture in [fixtures/response.ndjson](fixtures/response.ndjson). Change the final counter to zero and explain why client elapsed time cannot recover a server evaluation rate. Then add a separate long-generation workload with independent correctness checks. On a machine with two verified local quantizations, alternate their order, pin both digests, distinguish cold and warmed runs, and capture raw evidence before comparing them. Explain caching, thermal drift and the effect of batching before reporting any speed difference.
