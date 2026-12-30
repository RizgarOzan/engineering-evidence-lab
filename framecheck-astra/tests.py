"""Black-box checks against the CLI. No network or third-party modules."""
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import io
import subprocess
import sys
import unittest

ENGINE = '--engine' in sys.argv or '--san' in sys.argv
BIN = '.build/engine-san' if '--san' in sys.argv else '.build/engine-check' if ENGINE else '.build/framecheck'
LEFT = Path('fixtures/baseline.replay')
RIGHT = Path('fixtures/candidate.replay')


class Inspector(unittest.TestCase):
    def cli(self, code, *paths):
        p = subprocess.run([BIN, *paths], capture_output=True, text=True, timeout=15)
        self.assertEqual(p.returncode, code, p.stderr)
        if code == 2:
            self.assertEqual('', p.stdout)
            self.assertTrue(p.stderr)
            return p.stderr
        self.assertEqual('', p.stderr)
        return list(csv.DictReader(io.StringIO(p.stdout), delimiter='\t'))

    def test_golden_pair(self):
        data = self.cli(1, LEFT, RIGHT)
        self.assertEqual([r['status'] for r in data],
                         ['match', 'input-only', 'match', 'split', 'drift', 'drift', 'drift', 'rejoin'] + ['match']*4)
        self.assertEqual(data[1]['input_diff'], 'count: 0 vs 1')
        self.assertEqual(data[3]['tick'], '4')
        self.assertEqual(data[3]['input_diff'], 'command[0].target_id: 90 vs 91')
        if ENGINE:
            self.assertEqual(data[3]['state_diff'], 'unit#1.target_id: 90 vs 91')
        self.assertEqual(data[-1]['baseline'], '632c3f148b0ddb09')
        self.assertEqual(data[-1]['candidate'], data[-1]['baseline'])

    def test_deterministic_identity(self):
        a = self.cli(0, RIGHT, RIGHT)
        self.assertEqual(a, self.cli(0, RIGHT, RIGHT))
        self.assertTrue(all(r['status'] == 'match' for r in a))

    def test_reverse_direction(self):
        data = self.cli(1, RIGHT, LEFT)
        self.assertEqual(data[3]['input_diff'], 'command[0].target_id: 91 vs 90')

    def test_no_partial_report_on_truncation(self):
        self.assertIn('truncated', self.cli(2, LEFT, 'fixtures/truncated.replay'))

    def test_last_tick_corruption(self):
        bad = 'fixtures/corrupt.replay'
        if ENGINE:
            self.assertIn('candidate checksum mismatch at tick 12', self.cli(2, LEFT, bad))
            self.assertIn('baseline checksum mismatch at tick 12', self.cli(2, bad, bad))
        else:
            self.assertEqual('split', self.cli(1, LEFT, bad)[-1]['status'])

    def test_usage_and_missing_file(self):
        self.assertIn('usage', self.cli(2))
        self.assertIn('cannot open', self.cli(2, LEFT, 'fixtures/not-present'))

    def test_rejected_profiles(self):
        raw = LEFT.read_bytes()
        mutations = [
            (b'replay 1', b'replay 2'), (b'seed 73', b'seed 18446744073709551616'),
            (b'seed 73', b'seed 74'), (b'ticks 12', b'ticks 0'),
            (b'ticks 12', b'ticks 100001'), (b'96f07f653c277015', b'123'),
            (b'96f07f653c277015', b'96f07f653c27701x'),
            (b'7015 0', b'7015 257'), (b'7015 0', b'7015 -1'),
            (b'c 0 1 2', b'c 0 1 3'), (b'c 0 1 2', b'c 2 1 1'),
            (b'1 7 7 0', b'1 16 7 0'), (b'1 7 7 0', b'1 -1 7 0'),
            (b'seed 73', b'seed 73\x00'), (b'end\n', b'end'),
            (b'end\n', b'end extra\n'), (b'end\n', b'end\nextra\n'),
            (b'end\n', b'end' + b' '*260 + b'\n')]
        with TemporaryDirectory() as d:
            path = Path(d) / 'input'
            for x, y in mutations:
                with self.subTest(replaced=x, by=y):
                    self.assertIn(x, raw)
                    path.write_bytes(raw.replace(x, y, 1))
                    self.cli(2, LEFT, path)
            short = b'lockstep-replay 1\nseed 73\nticks 1\n' + raw.splitlines()[3] + b'\nend\n'
            path.write_bytes(short)
            self.assertIn('different tick counts', self.cli(2, LEFT, path))

    if ENGINE:
        def test_external_engine_reproduces_fixtures(self):
            for path in [LEFT, RIGHT]:
                self.assertEqual(subprocess.check_output(['.build/record', path.stem]), path.read_bytes())


if __name__ == '__main__':
    print(BIN, flush=True)
    unittest.main(argv=[sys.argv[0]], verbosity=2)
