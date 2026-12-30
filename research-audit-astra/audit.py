"""Offline audit of small, synthetic experiment snapshots. Python 3.11+, no dependencies."""
import argparse
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

DIGEST = re.compile(r"[0-9a-f]{64}")
TOKEN = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}")
NUMBER = re.compile(r"-?(?:0|[1-9][0-9]{0,15})(?:\.[0-9]{1,12})?")


class Invalid(ValueError):
    """A record or its provenance failed a contract check."""


def require(ok, message):
    if not ok:
        raise Invalid(message)


def parse(payload):
    def unique(pairs):
        obj = {}
        for key, value in pairs:
            require(key not in obj, f"duplicate JSON key {key!r}")
            obj[key] = value
        return obj

    def no_float(value):
        raise Invalid(f"unexpected floating-point literal {value!r}, use decimal strings")

    return json.loads(payload.decode("utf-8"), object_pairs_hook=unique,
                      parse_float=no_float, parse_constant=no_float)


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                       allow_nan=False) + "\n").encode("ascii")


def fingerprint(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def shape(obj, *fields):
    require(isinstance(obj, dict) and set(obj) == set(fields), f"expected keys {fields}")


def schema(obj):
    require(type(obj["schema"]) is int and obj["schema"] == 1, "unsupported schema version")


def token(value):
    require(isinstance(value, str) and TOKEN.fullmatch(value), "invalid identifier")


def decimal(value):
    require(isinstance(value, str) and NUMBER.fullmatch(value), "invalid decimal string")
    return Fraction(value)


def metrics(rows, policy=False):
    require(isinstance(rows, list) and rows, "nonempty metric list required")
    indexed = {}
    for item in rows:
        if policy:
            shape(item, "name", "unit", "atol", "rtol")
            require(decimal(item["atol"]) >= 0 and decimal(item["rtol"]) >= 0,
                    "negative tolerance")
        else:
            shape(item, "name", "unit", "value")
            decimal(item["value"])
        name = item["name"]
        token(name)
        token(item["unit"])
        require(name not in indexed, f"duplicate metric {name}")
        indexed[name] = item
    return indexed


def manifest(run):
    shape(run, "schema", "seed", "config", "source_sha256", "data", "metrics")
    schema(run)
    require(type(run["seed"]) is int and 0 <= run["seed"] < 2**63, "invalid seed")
    config = run["config"]
    require(isinstance(config, dict) and config, "missing config")
    for key, value in config.items():
        token(key)
        require(type(value) in (str, int, bool), "config values must be strings, ints or booleans")
    source = run["source_sha256"]
    require(isinstance(source, str) and DIGEST.fullmatch(source), "invalid source SHA-256")
    data = run["data"]
    require(isinstance(data, list), "expected data list")
    identifiers, seen, partitions = set(), {}, set()
    for row in data:
        shape(row, "id", "split", "features", "target")
        key, split, features = row["id"], row["split"], row["features"]
        token(key)
        require(key not in identifiers, f"duplicate sample ID {key}")
        identifiers.add(key)
        require(split in ("train", "test"), "unsupported split")
        partitions.add(split)
        require(type(row["target"]) is int and isinstance(features, list) and features
                and all(type(v) is int for v in features), "expected integer data")
        # Independent of the sample ID and target. Relabeling cannot hide a copy.
        signature = tuple(features)
        if signature in seen:
            raise Invalid("split leakage" if seen[signature] != split else "duplicate input")
        seen[signature] = split
    require(partitions == {"train", "test"}, "both train and test data required")
    metrics(run["metrics"])
    return {"run": run, "config_sha256":fingerprint(config), "data_sha256":fingerprint(data)}


def record(store, run):
    obj = manifest(run)
    key = fingerprint(obj)
    store.mkdir(parents=True, exist_ok=True)
    dest = store / (key + ".json")
    # Link a fully flushed temporary file. No check-then-replace window.
    with tempfile.NamedTemporaryFile(dir=store, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(canonical(obj))
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            try:
                os.link(temp, dest)
            except FileExistsError:
                require(not dest.is_symlink() and dest.read_bytes() == canonical(obj),
                        "existing object does not match its address")
        finally:
            temp.unlink(missing_ok=True)
    return key


def verify(store, key):
    require(isinstance(key, str) and DIGEST.fullmatch(key), "expected full run SHA-256")
    path = store / (key + ".json")
    require(not path.is_symlink() and path.is_file(), "run object missing or symlinked")
    payload = path.read_bytes()
    require(hashlib.sha256(payload).hexdigest() == key, "run content digest mismatch")
    obj = parse(payload)
    shape(obj, "run", "config_sha256", "data_sha256")
    require(canonical(manifest(obj["run"])) == payload, "metadata or canonical encoding mismatch")
    return obj


def compare(store, baseline, candidate, policy):
    shape(policy, "schema", "metrics")
    schema(policy)
    rules = metrics(policy["metrics"], policy=True)
    left, right = verify(store, baseline), verify(store, candidate)
    a, b = left["run"], right["run"]
    mismatches = [k for k in ("seed", "source_sha256") if a[k] != b[k]]
    mismatches += [k for k in ("config_sha256", "data_sha256") if left[k] != right[k]]
    first, second = metrics(a["metrics"]), metrics(b["metrics"])
    for side, index in (("baseline", first), ("candidate", second)):
        for key in sorted(set(index) | set(rules)):
            if key not in index:
                mismatches.append(f"{side}.missing.{key}")
            elif key not in rules:
                mismatches.append(f"{side}.unexpected.{key}")
            elif index[key]["unit"] != rules[key]["unit"]:
                mismatches.append(f"{side}.unit.{key}")
    report = {"schema":1, "baseline":baseline, "candidate":candidate,
              "policy_sha256":fingerprint(policy), "mismatches":mismatches, "checks":[]}
    if mismatches:
        return {**report, "status":"incompatible"}
    for name, rule in sorted(rules.items()):
        x, y = first[name]["value"], second[name]["value"]
        error = abs(decimal(x) - decimal(y))
        limit = decimal(rule["atol"]) + abs(decimal(x)) * decimal(rule["rtol"])
        report["checks"].append({**rule, "baseline":x, "candidate":y,
                                 "absolute_error":str(error), "allowed_error":str(limit),
                                 "passed":error <= limit})
    passed = all(c["passed"] for c in report["checks"])
    return {**report, "status":"pass" if passed else "drift"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=Path("runs"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("record").add_argument("input", type=Path)
    verify_cmd = commands.add_parser("verify")
    verify_cmd.add_argument("run_id")
    verify_cmd.add_argument("--source", type=Path, help="also check runner file against recorded SHA-256")
    check = commands.add_parser("compare")
    check.add_argument("baseline")
    check.add_argument("candidate")
    check.add_argument("policy", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "record":
            result = {"status":"recorded", "id":record(args.store, parse(args.input.read_bytes()))}
        elif args.command == "verify":
            obj = verify(args.store, args.run_id)
            if args.source is not None:
                require(hashlib.sha256(args.source.read_bytes()).hexdigest() == obj["run"]["source_sha256"],
                        "source file digest mismatch")
            result = {"status":"verified", "source_checked":args.source is not None,
                      "id":args.run_id, "seed":obj["run"]["seed"],
                      "source_sha256":obj["run"]["source_sha256"],
                      "config_sha256":obj["config_sha256"], "data_sha256":obj["data_sha256"]}
        else:
            result = compare(args.store, args.baseline, args.candidate, parse(args.policy.read_bytes()))
    except (ValueError, OSError, RecursionError) as error:
        result = {"status":"invalid", "reason":str(error)}
    print(json.dumps(result, sort_keys=True))
    return {"pass":0,"drift":1,"incompatible":2,"invalid":3}.get(result["status"], 0)


if __name__ == "__main__":
    raise SystemExit(main())
