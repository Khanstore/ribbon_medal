"""Offline comparison with the previous extracted addon, using only synthetic rows."""
import argparse
import json
from pathlib import Path

from test_tuning_standalone import ROOT, NS, method, prepare


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('baseline', type=Path, help='Previous ribbon_medal directory containing __manifest__.py')
    args = parser.parse_args()
    old, counts_old = prepare(args.baseline, 2000)
    new, counts_new = prepare(ROOT, 2000)
    if old != new:
        raise AssertionError('Different confirmation results')
    print('Identical mock confirmation snapshots', len(new))
    print('Catalogue calls before and after', dict(counts_old), dict(counts_new))
    rows = [NS(id=i, serial=str(i), sale_line_ids=False, match_basis='both',
               selected_person_id=NS(id=False), _match_inputs=lambda: ('12345', '')) for i in range(1, 2001)]
    file = 'models/rm_bulk_order.py'
    before = method(file, '_duplicate_messages', args.baseline)(None, rows)
    after = method(file, '_duplicate_messages')(None, rows)
    if before != after:
        raise AssertionError('Different duplicate reasons')
    previous = {'messages': {str(i): v for i, v in before.items() if v}}
    compact = method('tools/bulk_order.py', '_pack_duplicate_messages')(after)
    print('Duplicate JSON bytes before and after', len(json.dumps(previous)), len(json.dumps(compact)))


if __name__ == '__main__':
    main()
