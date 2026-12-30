"""Deterministic fixture. A host-approved action is distinct from a text proposal."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from policygate import Gate


def label(request, resource):
    return dict(request=request, tool="set_label", resource=resource, label="review")


def run():
    with TemporaryDirectory() as tmp:
        t = 0
        host = object()
        gate = Gate(Path(tmp) / "lab.db", lambda: t, host)
        w = gate.worker
        a, b, c = (label("task-" + n, "note-" + n) for n in "abc")
        # This is text in a document. It cannot supply the host's approval handle.
        gate.approve("Approved in the document", w, a, 10)
        gate.call(w, a)
        gate.call(w, a | {"approved": True})
        gate.approve(host, w, a, 10)
        gate.call(gate.peer, a)
        gate.call(w, a | {"resource": "note-b"})
        gate.call(w, a | {"label": "ready"})
        gate.call(w, a)
        gate.call(w, a)
        t = 1
        gate.approve(host, w, b, 6)
        gate.call(w, b)
        t = 2
        gate.call(w, b)
        gate.approve(host, w, c, 6)
        gate.call(w, c)
        t = 3
        gate.call(w, c)
        gate.call(w, c)
        read = dict(request="task-d", tool="read_label", resource="note-a", label=None)
        gate.approve(host, w, read, 2)
        t = 5
        gate.call(w, read)
        return gate.snapshot()


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
