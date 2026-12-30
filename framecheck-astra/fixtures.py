"""Refresh replay fixtures from an externally linked Lockstep recorder."""
from pathlib import Path
import subprocess

if __name__ == '__main__':
    for label in ('baseline', 'candidate'):
        recorded = subprocess.check_output(['.build/record', label])
        Path('fixtures', label + '.replay').write_bytes(recorded)
    baseline = Path('fixtures/baseline.replay').read_bytes()
    lines = baseline.splitlines(keepends=True)
    assert lines[-1] == b'end\n'
    Path('fixtures/truncated.replay').write_bytes(b''.join(lines[:-1]))
    assert lines[-2].startswith(b't ')
    lines[-2] = b't 0000000000000000 0\n'
    Path('fixtures/corrupt.replay').write_bytes(b''.join(lines))
