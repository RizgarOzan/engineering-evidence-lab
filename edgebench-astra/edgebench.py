"""Offline CPU calibration and a strictly local Ollama smoke benchmark."""
import argparse
import csv
import http.client
import json
import math
import os
import platform
import re
import statistics
import sys
import time
import zlib
from html import escape
from pathlib import Path

VERSION = "1.0.0"
PROMPT = "Return exactly the single word READY in uppercase, with no punctuation or explanation."
OPTIONS = {"temperature": 0, "seed": 17, "num_predict": 16}
CORPUS = b"".join(
    f"sensor={i % 127:03d} reading={(i * 7919) % 10007:05d} zone={i % 17:02d}\n".encode("ascii")
    for i in range(32768)
)
MAX_BYTES = 1024 * 1024
MAX_LINE = 65536


class Invalid(Exception):
    """Fixed reason codes keep raw endpoint content out of reports."""


def read_local(path):
    try:
        return Path(path).read_text().strip()
    except (OSError, UnicodeError):
        return ""


def hardware():
    cpu = next((line.partition(":")[2].strip() for line in read_local("/proc/cpuinfo").splitlines()
                if line.startswith("model name")), platform.processor() or None)
    memory_limit = read_local("/sys/fs/cgroup/memory.max")
    quota = read_local("/sys/fs/cgroup/cpu.max").split()
    gpu = []
    for path in sorted(Path("/sys/class/drm").glob("card[0-9]*/device/vendor")):
        vendor = read_local(path)
        if re.fullmatch(r"0x[0-9a-fA-F]{4}", vendor):
            gpu.append(vendor)
    return {
        "os": platform.system(), "kernel": platform.release(), "arch": platform.machine(),
        "cpu": cpu, "logical_cpus": os.cpu_count(),
        "affinity_cpus": len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
        "cgroup_cpu_cores": int(quota[0]) / int(quota[1]) if len(quota) == 2
        and quota[0].isdigit() and quota[1].isdigit() and int(quota[1]) else None,
        "cgroup_memory_limit_bytes": int(memory_limit) if memory_limit.isdigit() else None,
        "drm_vendor_ids": gpu or None,
        "python": platform.python_version(), "timer": "perf_counter_ns",
    }


def calibration():
    start = time.perf_counter_ns()
    restored = zlib.decompress(zlib.compress(CORPUS, level=6))
    elapsed = time.perf_counter_ns() - start
    if restored != CORPUS:
        raise Invalid("roundtrip_mismatch")
    if elapsed <= 0:
        raise Invalid("invalid_clock")
    return {"elapsed_ms": elapsed / 1e6,
            "input_mib_per_s": (len(CORPUS) / 2**20) / (elapsed / 1e9)}


def unique_object(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise Invalid("duplicate_key")
    return row


def decode(data):
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=unique_object)
    except (ValueError, RecursionError):
        raise Invalid("malformed_json") from None
    if not isinstance(value, dict):
        raise Invalid("expected_record")
    if "error" in value:
        raise Invalid("runtime_error")
    return value


def parse_stream(body, model, start, clock=time.perf_counter_ns):
    """Stop timing at the final record. Require a clean EOF before accepting it."""
    payload, first, last, final = "", None, None, None
    received = 0
    for _ in range(1025):
        line = body.readline(MAX_LINE + 1)
        if not line:
            break
        now = clock()
        received += len(line)
        if len(line) > MAX_LINE or received > MAX_BYTES:
            raise Invalid("response_too_large")
        if not line.strip():
            continue
        if final is not None:
            raise Invalid("trailing_record")
        chunk = decode(line)
        if chunk.get("model") != model:
            raise Invalid("model_mismatch")
        text = chunk.get("response")
        if not isinstance(text, str) or type(chunk.get("done")) is not bool:
            raise Invalid("invalid_chunk")
        if text:
            if first is None:
                first = now
            payload += text
            if len(payload) > 256:
                raise Invalid("unexpected_output")
        if chunk["done"]:
            final, last = chunk, now
    else:
        raise Invalid("too_many_chunks")
    if final is None:
        raise Invalid("incomplete_stream")
    if payload.strip() != "READY":
        raise Invalid("unexpected_output")
    count, duration = final.get("eval_count"), final.get("eval_duration")
    if not all(type(value) is int and 0 < value <= 2**63 - 1 for value in (count, duration)):
        raise Invalid("missing_or_invalid_counters")
    if not start <= first <= last or last == start:
        raise Invalid("invalid_clock")
    return {"elapsed_ms": (last - start) / 1e6,
            "first_text_ms": (first - start) / 1e6, "eval_count": count,
            "eval_duration_ns": duration, "server_tokens_per_s": count * 1e9 / duration}


class LocalOllama:
    def __init__(self, port, model, timeout):
        self.port, self.model, self.timeout = port, model, timeout

    def request(self, path, request=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=self.timeout)
        data = json.dumps(request).encode() if request is not None else None
        start = time.perf_counter_ns()
        try:
            connection.request("POST" if data else "GET", path, data,
                               {"Content-Type": "application/json", "Connection": "close"})
            with connection.getresponse() as body:
                if body.status != 200:
                    raise Invalid("http_status_error")
                if data:
                    return parse_stream(body, self.model, start)
                raw = body.read(MAX_BYTES + 1)
                if len(raw) > MAX_BYTES:
                    raise Invalid("response_too_large")
                return decode(raw)
        except TimeoutError:
            raise Invalid("socket_timeout") from None
        except (OSError, http.client.HTTPException, ValueError):
            raise Invalid("transport_error") from None
        finally:
            connection.close()

    def inspect(self):
        version = self.request("/api/version").get("version")
        models = self.request("/api/tags").get("models")
        if not isinstance(version, str) or not re.fullmatch(r"[0-9][0-9a-zA-Z.+-]{0,63}", version):
            raise Invalid("invalid_version")
        if not isinstance(models, list):
            raise Invalid("invalid_inventory")
        candidates = [m for m in models if isinstance(m, dict) and m.get("name") == self.model]
        if len(candidates) != 1:
            raise Invalid("local_model_missing_or_ambiguous")
        entry = candidates[0]
        if entry.get("remote_host") or entry.get("remote_model") or self.model.lower().endswith(("cloud", "-remote")):
            raise Invalid("remote_model_disallowed")
        digest, details = entry.get("digest"), entry.get("details")
        if not isinstance(digest, str) or not re.fullmatch(r"(sha256:)?[a-fA-F0-9]{64}", digest):
            raise Invalid("invalid_digest")
        quant = details.get("quantization_level") if isinstance(details, dict) else None
        if not isinstance(quant, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,32}", quant):
            quant = None
        return {"name": "ollama", "version": version, "model": self.model,
                "digest": digest, "quantization": quant}

    def sample(self):
        return self.request("/api/generate", {"model": self.model, "stream": True,
                                             "prompt": PROMPT, "options": OPTIONS})


def stats(values):
    ordered = sorted(values)
    return {"p50": ordered[math.ceil(len(values) * .50) - 1],
            "p95": ordered[math.ceil(len(values) * .95) - 1],
            "mean": statistics.fmean(values), "population_sd": statistics.pstdev(values)}


def run(args):
    report = {"schema": "edgebench/1", "version": VERSION, "mode": args.mode,
              "environment": hardware(), "config": {"warmups": args.warmups,
              "repeats": args.repeats, "concurrency": 1, "batch_size": 1},
              "samples": [], "summary": {}, "status": "failed"}
    phase, index = "setup", None
    try:
        if args.mode == "calibrate":
            report["workload"] = {"name": "zlib-roundtrip", "runtime": zlib.ZLIB_RUNTIME_VERSION,
                                  "level": 6, "bytes": len(CORPUS),
                                  "input_crc32": f"{zlib.crc32(CORPUS):08x}"}
            sample = calibration
            metrics = ("elapsed_ms", "input_mib_per_s")
        else:
            client = LocalOllama(args.port, args.model, args.timeout)
            report["config"].update({"requested_model": args.model, "declared_license": args.license,
                                     "port": args.port, "socket_timeout_s": args.timeout,
                                     "prompt": PROMPT, "options": OPTIONS})
            report["workload"] = client.inspect()
            sample = client.sample
            metrics = ("elapsed_ms", "first_text_ms", "server_tokens_per_s")
        for phase, count in [("warmup", args.warmups), ("measure", args.repeats)]:
            for index in range(1, count + 1):
                result = sample()
                if phase == "measure":
                    report["samples"].append({"run": index, **result})
        if args.mode == "infer":
            phase, index = "verify", None
            if client.inspect() != report["workload"]:
                raise Invalid("runtime_or_model_changed")
        report["summary"] = {key: stats([s[key] for s in report["samples"]]) for key in metrics}
        report["status"] = "passed"
    except Invalid as exc:
        report["error"] = {"phase": phase, "run": index, "code": str(exc)}
    report["client_process_peak_rss_bytes"] = None
    if sys.platform in ("linux", "darwin"):
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        report["client_process_peak_rss_bytes"] = peak * (1024 if sys.platform == "linux" else 1)
    return report


def render(report):
    cpu = report["mode"] == "calibrate"
    title = "CPU calibration" if cpu else "Local inference"
    explanation = ("No AI model ran. Each sample compresses and decompresses a fixed buffer, "
                   "then checks every byte. These measurements cannot predict model speed." if cpu
                   else "Ollama loopback test. First text measures the first nonempty response field. "
                   "Token throughput uses server evaluation counters.")
    content = ""
    if report["status"] == "passed":
        summary = "".join(f"<tr><th>{name}</th>" +
                          "".join(f"<td>{values[k]:.3f}</td>" for k in ("p50", "p95", "mean", "population_sd"))
                          + "</tr>" for name, values in report["summary"].items())
        peak = max(s["elapsed_ms"] for s in report["samples"])
        bars = "".join(f'<li><span>{s["run"]:02d}</span><meter min="0" max="{peak}" '
                       f'value="{s["elapsed_ms"]}"></meter><b>{s["elapsed_ms"]:.3f} ms</b></li>'
                       for s in report["samples"])
        content = f"""<section><h2>Measured samples</h2><div role="region" aria-label="CPU calibration statistics" tabindex="0"><table><thead>
        <tr><th>Metric</th><th>p50</th><th>p95</th><th>Mean</th><th>SD</th></tr></thead>
        <tbody>{summary}</tbody></table></div></section>
        <section><h2>Elapsed time per run</h2><ol>{bars}</ol>
        <small>Bars start at zero and end at the slowest run. Warmups excluded.</small></section>"""
    else:
        content = "<section><h2>Run failed</h2>No aggregate metrics. See the error code below.</section>"
    meta = escape(json.dumps({k: v for k, v in report.items() if k not in ("summary", "samples")}, indent=2))
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>EdgeBench / {title}</title>
<style>
body{{margin:0 auto;max-width:860px;padding:5vw;background:#f1f4f2;color:#142b29;
font:16px/1.6 system-ui;font-variant-numeric:tabular-nums}}
header{{letter-spacing:.13em;color:#146149;font-weight:700;font-size:13px}}
h1{{font-size:clamp(32px,6vw,54px);letter-spacing:-.04em;line-height:1.15;margin:.45em 0}}
h2{{font-size:19px;margin:0 0 14px}}section,details{{margin:20px 0;background:white;
padding:clamp(16px,4vw,30px);border-radius:15px;border:1px solid #dce6df}}
table{{width:100%;text-align:right;border-collapse:collapse}}div,pre{{overflow:auto}}
th,td{{padding:10px;border-bottom:1px solid #e8ebe9}}th:first-child{{text-align:left}}
ol{{padding:0}}li{{display:grid;grid-template-columns:2em 1fr 7em;align-items:center;gap:10px}}
meter{{width:100%;height:20px}}b{{text-align:right}}small,span{{color:#486360}}summary{{cursor:pointer}}

body{{background:#18212a;color:#e4edf4;font-family:ui-monospace,Consolas,monospace}}
header{{color:#9bccfc;border-bottom:2px solid #668ab0;padding-bottom:12px}}
h1{{color:#e4edf4;letter-spacing:-.065em}}section,details{{background:#202e3a;border:1px solid #465b70;border-radius:0}}
h2{{color:#a9d1f9}}small,span{{color:#b4c8da}}td,th{{border-color:#465b70}}
meter{{accent-color:#9bccfc}}meter::-webkit-meter-bar{{background:#33495d;border:0;border-radius:0}}
meter::-webkit-meter-optimum-value{{background:#8bbfee;border-radius:0}}
meter::-moz-meter-bar{{background:#8bbfee}}
li{{margin:7px 0}}b{{font-size:14px}}summary:focus-visible{{outline:2px solid #9bccfc;outline-offset:3px}}
@media(max-width:480px){{li{{grid-template-columns:1.6em 1fr 6.5em;gap:5px}}body{{padding:4vw}}}}

.lab-home{{display:block;width:fit-content;margin:36px 0 0;border-top:1px solid currentColor;padding:11px 0 0;font:600 12px/1.5 ui-monospace,monospace;letter-spacing:.02em;text-decoration:none;color:inherit}}.lab-home:hover{{text-decoration:underline}}.lab-home:focus-visible{{outline:2px solid currentColor;outline-offset:4px}}
[tabindex="0"]:focus-visible{{outline:3px solid #9bccfc;outline-offset:3px}}
</style></head><body><main><h1>EdgeBench / {title}</h1><p><strong>Run status: {report["status"]}</strong></p><p>{explanation}</p>{content}
<details><summary>Workload and environment</summary><pre tabindex="0" role="region" aria-label="Workload metadata">{meta}</pre></details>
<a class="lab-home" href="https://rizgarozan.github.io/engineering-evidence-lab/">Rızgar Ozan <span aria-hidden="true">/</span> Engineering Evidence Lab</a>
</main></body></html>"""


def write(report, directory):
    fields = (["run", "elapsed_ms", "input_mib_per_s"] if report["mode"] == "calibrate" else
              ["run", "elapsed_ms", "first_text_ms", "eval_count", "eval_duration_ns", "server_tokens_per_s"])
    with (directory / "samples.csv").open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        if report["status"] == "passed":
            writer.writerows(report["samples"])
    (directory / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (directory / "index.html").write_text(render(report), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--out", required=True, type=Path, help="New report directory")
    shared.add_argument("--warmups", type=int, default=2)
    shared.add_argument("--repeats", type=int, default=10)
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("calibrate", parents=[shared], help="CPU roundtrip only, no model")
    model = modes.add_parser("infer", parents=[shared], help="An already installed local Ollama tag")
    model.add_argument("--model", required=True)
    model.add_argument("--license", required=True, help="Verified license identifier supplied by operator")
    model.add_argument("--port", type=int, default=11434)
    model.add_argument("--timeout", type=int, default=60, help="Per socket operation, in seconds")
    args = parser.parse_args(argv)
    if not 0 <= args.warmups <= 100 or not 1 <= args.repeats <= 1000:
        parser.error("Expected 0–100 warmups and 1–1000 repeats")
    if args.mode == "infer":
        if not 1 <= args.port <= 65535 or not 1 <= args.timeout <= 600:
            parser.error("Expected a valid TCP port and 1–600 second timeout")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./-]{0,126}:[A-Za-z0-9_.-]{1,64}", args.model):
            parser.error("Provide an exact model:tag from the local inventory")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,79}", args.license):
            parser.error("Provide a license identifier")
    try:
        args.out.mkdir()
        report = run(args)
        write(report, args.out)
    except OSError:
        parser.error("Use a new writable directory under an existing parent")
    if report["status"] == "failed":
        print(json.dumps(report["error"]), file=sys.stderr)
        return 1
    print(args.mode, json.dumps(report["summary"], sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
