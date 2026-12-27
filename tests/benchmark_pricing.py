"""Run with the extracted previous module directory as argument."""
from pathlib import Path
import sys

from test_pricing_batch_standalone import ROOT, simulate

if __name__ == '__main__':
    for mode in ('individual', 'average', 'auto'):
        before, old = simulate(Path(sys.argv[1]), mode)
        after, new = simulate(ROOT, mode)
        if before != after:
            raise AssertionError(mode)
        print(mode, len(after[0]), 'identical', dict(old), dict(new))
