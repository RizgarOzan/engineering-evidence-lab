"""Exercise crash rollback, lock contention and stale writes in three spawned workers."""
from contextlib import closing, contextmanager
import json
import multiprocessing
import os
from pathlib import Path
import sqlite3
import tempfile

from queuefoundry import Failure, Provider, Queue, StaleLease

JOB = Failure("notify-process", "push", "immutable-v1")
WAIT = 10


def receive(pipe):
    if not pipe.poll(WAIT):
        raise TimeoutError("worker handshake timed out")
    return pipe.recv()


def checkpoint(pipe, **fields):
    pipe.send(dict(pid=os.getpid(), **fields))
    if receive(pipe) != "continue":
        raise RuntimeError("unexpected coordinator message")


def origin(folder, pipe):
    class PauseBeforeCommit(Queue):
        # Test hook: Queue.record already updated the row and still owns the write lock.
        def _audit(self, db, source, now, event, generation):
            super()._audit(db, source, now, event, generation)
            if event == "success":
                state = db.execute("SELECT state FROM jobs WHERE source=?", (source,)).fetchone()[0]
                checkpoint(pipe, generation=generation, uncommitted_state=state,
                           new_receipt=created)

    queue = PauseBeforeCommit(folder / "jobs.db")
    lease = queue.claim(0)
    created = Provider(folder / "receipts.db").deliver(lease.job)
    queue.record(lease, 1, "success")
    raise RuntimeError("the coordinator was supposed to kill this worker before commit")


def delayed(folder, pipe):
    path = folder / "jobs.db"
    with closing(sqlite3.connect(path, timeout=0, isolation_level=None)) as db:
        try:
            db.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                raise
            busy = exc.sqlite_errorname
        else:
            raise RuntimeError("expected a competing writer")
    # Independent read of the second database, while the first worker still holds jobs.db.
    checkpoint(pipe, busy=busy, receipts_before_crash=Provider(folder / "receipts.db").count())
    queue = Queue(path)
    recovered = queue.inspect(JOB.source)
    early = queue.claim(Queue.LEASE - 1)
    lease = queue.claim(Queue.LEASE)
    checkpoint(pipe, after_crash=recovered, early_claim=early is not None,
               generation=lease.generation)
    try:
        queue.record(lease, 2 * Queue.LEASE + 1, "permanent")
    except StaleLease:
        pipe.send({"pid": os.getpid(), "rejected": True})
    else:
        raise RuntimeError("stale writer replaced current state")


def successor(folder, pipe):
    queue = Queue(folder / "jobs.db")
    lease = queue.claim(2 * Queue.LEASE)
    created = Provider(folder / "receipts.db").deliver(lease.job)
    checkpoint(pipe, generation=lease.generation, new_receipt=created)
    queue.record(lease, 2 * Queue.LEASE + 2, "success")


@contextmanager
def worker(fn, folder):
    ctx = multiprocessing.get_context("spawn")
    parent, child = ctx.Pipe()
    process = ctx.Process(target=fn, args=(folder, child))
    process.start()
    child.close()
    try:
        yield process, parent
    finally:
        parent.close()
        if process.is_alive():
            process.kill()
        process.join(WAIT)
        if process.is_alive():
            raise TimeoutError("worker cleanup timed out")
        process.close()


def join(process, crash=False):
    process.join(WAIT)
    if process.is_alive():
        raise TimeoutError("worker failed to exit")
    if (process.exitcode != 0) != crash:
        raise RuntimeError(f"unexpected exit code {process.exitcode}")
    return process.exitcode


def run():
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        queue = Queue(folder / "jobs.db")
        queue.approve(JOB, 0)
        with worker(origin, folder) as (a, first):
            pending = receive(first)
            with worker(delayed, folder) as (b, second):
                contention = receive(second)
                a.kill()
                killed = join(a, crash=True)
                second.send("continue")
                recovery = receive(second)
                with worker(successor, folder) as (c, third):
                    takeover = receive(third)
                    second.send("continue")
                    stale = receive(second)
                    second_exit = join(b)
                    third.send("continue")
                    third_exit = join(c)
        return {"pending": pending, "contention": contention, "origin_exit": killed,
                "recovery": recovery, "takeover": takeover, "stale_write": stale,
                "delayed_exit": second_exit, "successor_exit": third_exit,
                "final": queue.inspect(JOB.source),
                "receipts": Provider(folder / "receipts.db").count()}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
