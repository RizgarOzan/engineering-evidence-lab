"""Produce an offline, self-contained report for this particular golden pair."""
import csv
import io
import json
from pathlib import Path
import subprocess

check = subprocess.run(['.build/engine-check', 'fixtures/baseline.replay',
                        'fixtures/candidate.replay'], capture_output=True, text=True)
if check.returncode != 1 or check.stderr:
    raise RuntimeError('expected a verified counterexample: ' + check.stderr)
rows = list(csv.DictReader(io.StringIO(check.stdout), delimiter='\t'))
assert len(rows) == 12 and rows[3]['status'] == 'split' and rows[7]['status'] == 'rejoin'
assert rows[-1]['baseline'] == rows[-1]['candidate']
Path('evidence/timeline.tsv').write_text(check.stdout)
data = json.dumps(rows).replace('<', r'\u003c')
page = Path('viewer.template').read_text().replace('__ROWS__', data)
Path('index.html').write_text(page)
