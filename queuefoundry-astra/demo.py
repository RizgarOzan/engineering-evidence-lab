"""Deterministic crash rehearsal using two independent databases and a real child exit."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from queuefoundry import Failure, Lease, Provider, Queue, StaleLease

JOB = Failure("notify-007", "email", "template-v3-007")


def crash_child(folder):
    lease = Queue(folder / "jobs.db").claim(4)
    if lease != Lease(JOB, 2) or not Provider(folder / "provider.db").deliver(lease.job):
        raise RuntimeError("unexpected crash fixture")
    os._exit(42)  # accepted by provider, no local acknowledgement or normal cleanup


def run(folder):
    queue = Queue(folder / "jobs.db")
    queue.approve(JOB, 0)
    duplicate = queue.approve(JOB, 1)
    first = queue.claim(1)
    queue.record(first, 2, "transient")
    exit_code = subprocess.run([sys.executable, "-B", __file__, "--worker", str(folder)]).returncode
    if exit_code != 42:
        raise RuntimeError(f"unexpected child exit {exit_code}")
    reopened = Queue(folder / "jobs.db")
    provider = Provider(folder / "provider.db")
    next_lease = reopened.claim(14)
    effect = provider.deliver(next_lease.job)
    try:
        reopened.record(Lease(JOB, 2), 15, "permanent")
    except StaleLease:
        fenced = True
    else:
        fenced = False
    reopened.record(next_lease, 16, "success")
    return {"duplicate_approved": duplicate, "worker_exit": exit_code, "stale_fenced": fenced,
            "replay_created_new_effect": effect, "simulated_receipts": provider.count(),
            "job": reopened.inspect(JOB.source)}


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--worker":
        crash_child(Path(sys.argv[2]))
    elif len(sys.argv) == 1:
        with tempfile.TemporaryDirectory() as folder:
            print(json.dumps(run(Path(folder)), indent=2))
    else:
        raise SystemExit("usage: python3 -B demo.py")
