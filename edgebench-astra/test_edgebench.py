"""The mock inventory and stream are synthetic. They contain no benchmark evidence."""
import contextlib
import csv
import io
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

import edgebench as e

MODEL = "fixture:tiny"
TAG = {"name": MODEL, "digest": "a" * 64, "details": {"quantization_level": "Q4_0"}}
STREAM = (Path(__file__).parent / "fixtures/response.ndjson").read_bytes()


def parse(body):
    return e.parse_stream(io.BytesIO(body), MODEL, 0)


class Stream(unittest.TestCase):
    def test_controlled_clock_and_counters(self):
        sample = e.parse_stream(io.BytesIO(STREAM), MODEL, 0, iter([1, 2_000_000, 3_000_000, 44_000_000]).__next__)
        self.assertEqual(sample["first_text_ms"], 2)
        self.assertEqual(sample["elapsed_ms"], 44)
        self.assertEqual(sample["server_tokens_per_s"], 50)

    def test_bad_framing(self):
        for data, code in [
            (b"{}", "model_mismatch"), (b"[]", "expected_record"), (b"\xff", "malformed_json"),
            (b'{"x":1,"x":2}', "duplicate_key"), (b'{"error":"private error"}', "runtime_error"),
            (STREAM.splitlines(keepends=True)[0], "incomplete_stream"),
            (STREAM + STREAM, "trailing_record"),
            (STREAM.replace(b"false", b"0"), "invalid_chunk"),
            (STREAM.replace(b"ADY", b"ADX"), "unexpected_output"),
            (STREAM.replace(b"fixture", b"other"), "model_mismatch"),
            (b"x" * 65537, "response_too_large"), (b"\n" * 1025, "too_many_chunks"),
            ((b" " * 65535 + b"\n") * 17, "response_too_large")]:
            with self.subTest(code=code), self.assertRaisesRegex(e.Invalid, code):
                parse(data)

    def test_missing_or_invalid_counters(self):
        for original, replacement in [(b"40000000", b"0"), (b"40000000", b"-1"),
                                      (b"40000000", b"true"), (b"40000000", b"1e6"),
                                      (b"eval_count", b"count"), (b"eval_count", b"eval")]:
            with self.subTest(value=replacement), self.assertRaisesRegex(e.Invalid, "counters"):
                parse(STREAM.replace(original, replacement))

    def test_inventory_validation(self):
        client = e.LocalOllama(1, MODEL, 1)
        for tags in [[], [TAG, TAG], [{"name": MODEL}], [{**TAG, "remote_host": "example.invalid"}]]:
            with patch.object(client, "request", side_effect=[{"version": "1.0"}, {"models": tags}]):
                with self.assertRaises(e.Invalid):
                    client.inspect()

    def test_clock_validation(self):
        with self.assertRaisesRegex(e.Invalid, "invalid_clock"):
            e.parse_stream(io.BytesIO(STREAM), MODEL, 5, lambda: 1)

    def test_http_timeout_and_redirect(self):
        client = e.LocalOllama(1, MODEL, 1)
        with patch("edgebench.http.client.HTTPConnection") as connection:
            response = connection.return_value.getresponse.return_value.__enter__.return_value
            response.status = 302
            with self.assertRaisesRegex(e.Invalid, "http_status_error"):
                client.sample()
            connection.assert_called_once_with("127.0.0.1", 1, timeout=1)
            connection.return_value.request.side_effect = TimeoutError("hidden details")
            with self.assertRaisesRegex(e.Invalid, "socket_timeout"):
                client.sample()


class Cli(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name) / "run"

    def execute(self, *args):
        self.messages = io.StringIO()
        with contextlib.redirect_stdout(self.messages), contextlib.redirect_stderr(self.messages):
            return e.main([*args, "--out", str(self.out)])

    def read_report(self):
        return json.loads((self.out / "report.json").read_text())

    def test_roundtrip(self):
        with patch.object(e.LocalOllama, "request", side_effect=AssertionError):
            self.assertEqual(self.execute("calibrate", "--repeats", "2", "--warmups", "1"), 0)
        report = self.read_report()
        self.assertEqual(len(report["samples"]), 2)
        self.assertNotIn("tokens", json.dumps(report))
        self.assertIn("No AI model ran", (self.out / "index.html").read_text())
        with (self.out / "samples.csv").open() as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 2)
        self.assertEqual(float(rows[0]["elapsed_ms"]), report["samples"][0]["elapsed_ms"])

    def test_bad_roundtrip(self):
        with patch.object(e.zlib, "decompress", return_value=b"bad"):
            self.assertEqual(self.execute("calibrate"), 1)
        self.assertEqual(self.read_report()["error"]["code"], "roundtrip_mismatch")

    def test_no_overwrite_or_invalid_config(self):
        for args in [("calibrate", "--repeats", "0"), ("calibrate", "--warmups", "-1"),
                     ("infer", "--model", "no_tag", "--license", "MIT"),
                     ("infer", "--model", MODEL, "--license", "MIT", "--port", "0")]:
            with self.assertRaises(SystemExit) as err:
                self.execute(*args)
            self.assertEqual(err.exception.code, 2)
            self.assertFalse(self.out.exists())
        self.out.mkdir()
        with self.assertRaises(SystemExit):
            self.execute("calibrate")
        self.assertFalse(list(self.out.iterdir()))

    def test_aggregates(self):
        self.assertEqual(e.stats([3, 1, 4, 2])["p50"], 2)
        self.assertEqual(e.stats(list(range(20)))["p95"], 18)
        self.assertEqual(e.stats([9])["population_sd"], 0)

    def infer(self, port=11434):
        return self.execute("infer", "--model", MODEL, "--license", "Fixture", "--repeats", "2",
                            "--warmups", "1", "--port", str(port))

    def test_no_aggregate_on_partial_run(self):
        with patch.object(e.LocalOllama, "inspect", return_value={}), patch.object(
                e.LocalOllama, "sample", side_effect=[{}, parse(STREAM), e.Invalid("runtime_error")]):
            self.assertEqual(self.infer(), 1)
        report = self.read_report()
        self.assertEqual(report["summary"], {})
        self.assertEqual(report["error"], {"phase": "measure", "run": 2, "code": "runtime_error"})
        self.assertEqual(len(report["samples"]), 1)
        self.assertEqual(len((self.out / "samples.csv").read_text().splitlines()), 1)

    def test_mutable_tag(self):
        with patch.object(e.LocalOllama, "inspect", side_effect=[TAG, {**TAG, "digest": "b" * 64}]), \
             patch.object(e.LocalOllama, "sample", return_value=parse(STREAM)):
            self.assertEqual(self.infer(), 1)
        self.assertEqual(self.read_report()["error"]["code"], "runtime_or_model_changed")

    def test_transport_error_redacted(self):
        with patch("edgebench.http.client.HTTPConnection.request", side_effect=OSError("PRIVATE")):
            self.assertEqual(self.infer(), 1)
        self.assertEqual(self.read_report()["error"]["code"], "transport_error")
        self.assertNotIn("PRIVATE", self.messages.getvalue() + "".join(p.read_text() for p in self.out.iterdir()))

    def test_end_to_end_local_fixture(self):
        requests = []

        class Fake(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                data = {"/api/version": {"version": "0.0.1"}, "/api/tags": {"models": [TAG]}}
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(data[self.path]).encode())

            def do_POST(self):
                requests.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(STREAM)

        with HTTPServer(("127.0.0.1", 0), Fake) as server:
            thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
            thread.start()
            try:
                self.assertEqual(self.infer(server.server_port), 0)
            finally:
                server.shutdown()
                thread.join()
        self.assertEqual(requests, [("/api/generate", {"model": MODEL, "prompt": e.PROMPT,
                                                      "stream": True, "options": e.OPTIONS})] * 3)
        self.assertEqual(len(self.read_report()["samples"]), 2)
        self.assertEqual(self.read_report()["workload"]["digest"], TAG["digest"])


if __name__ == "__main__":
    unittest.main()
