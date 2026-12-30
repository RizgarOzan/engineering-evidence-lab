"""Whole-process replay benchmark. Measures two traces per invocation."""
from pathlib import Path
from tempfile import TemporaryDirectory
from statistics import median
from time import perf_counter_ns
import subprocess

with TemporaryDirectory() as folder:
    pair = [Path(folder) / name for name in ('baseline', 'candidate')]
    for path in pair:
        path.write_bytes(subprocess.check_output(['.build/record', path.name, '--long']))
    ticks = int(pair[0].read_text().splitlines()[2].split()[1])
    peak = max(int(line.split()[2]) for p in pair for line in p.read_text().splitlines()
               if line.startswith('t '))
    print(f'{ticks} paired ticks, {peak} peak commands per tick per run, one warm-up')
    print('Wall time includes startup, parsing, comparison and TSV generation to /dev/null.')
    for tool in ('.build/framecheck', '.build/engine-check'):
        samples = []
        for _ in range(8):
            start = perf_counter_ns()
            result = subprocess.run([tool, *pair], stdout=subprocess.DEVNULL)
            elapsed = perf_counter_ns() - start
            if result.returncode != 1:
                raise RuntimeError('expected a valid pair with transient divergence')
            samples.append(elapsed)
        print(f'{tool}: seven runs (ns) {samples[1:]}')
        print(f'Median {median(samples[1:])/ticks:.1f} ns per paired tick')
