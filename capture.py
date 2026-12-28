# SPDX-License-Identifier: GPL-3.0-only
"""Decode the scanner's RF lines on stdin. No serial port is opened.

Only 'ok' CSV rows are measurements. A 'gap' starts at the first missing bin
and spans count bins in sweep order. 'edge' counts bins outside the captured
portion of the first or last sweep. Both have blank readings. Timestamps mark
host receipt or detection, so a replay gets new times. Start a new capture
after a radio restart. Like any 16-bit counter, the sweep ID alone cannot
distinguish restarts or long gaps from wraparound or stale data.
"""
import argparse
import csv
from datetime import datetime, timezone
import json
import re
import sys

BINS = 105
FRAME = re.compile(rb'RF,([0-9]{1,5}),([0-9]{1,3}),([0-9]{1,3}),([0-9]{1,3})\r?\n')


def parse(line):
    match = FRAME.fullmatch(line)
    if not match:
        return None
    sweep, index, mean, peak = map(int, match.groups())
    # The integer mean of eight unsigned samples includes at least one peak.
    if sweep > 65535 or index >= BINS or peak > 255 or not peak // 8 <= mean <= peak:
        return None
    return sweep, index, mean, peak


def lines(source):
    """Bound memory on corrupt streams. Discard an overlong line as one error."""
    while line := source.readline(64):
        if not line.endswith(b'\n'):
            while line and not line.endswith(b'\n'):
                line = source.readline(64)
            yield b''  # includes an unterminated final frame
        else:
            yield line


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


def capture(source, output, now=utc_now):
    writer = csv.writer(output, lineterminator='\n')
    writer.writerow(('received_utc', 'status', 'sweep', 'bin', 'center_khz',
                     'mean_raw', 'peak_raw', 'count'))
    stats = dict(samples=0, invalid=0, stopped=0, duplicate=0, out_of_order=0, missing_bins=0,
                 edge_bins=0, complete_sweeps=0, partial_sweeps=0, skipped_sweeps=0)
    prev = None
    seen = set()

    def finish_sweep():
        stats['complete_sweeps' if len(seen) == BINS else 'partial_sweeps'] += 1
        seen.clear()

    for line in lines(source):
        stamp = now()
        halt = re.fullmatch(rb'STOP,([1-8])\r?\n', line)
        if halt:
            stats['stopped'] = int(halt[1])
            writer.writerow((stamp, f"stop_{stats['stopped']}", None, None, None, None, None, 1))
            break  # firmware is halted and the USB serial stream may never close
        frame = parse(line)
        if frame is None:
            stats['invalid'] += 1
            writer.writerow((stamp, 'invalid', None, None, None, None, None, 1))
            continue
        sweep, index, mean, peak = frame
        if prev is None:
            if index:
                stats['edge_bins'] += index
                writer.writerow((stamp, 'edge', sweep, 0, None, None, None, index))
        else:
            distance = (sweep - prev) & 0xffff
            if distance >= 0x8000 or (distance == 0 and index <= last):
                status = 'duplicate' if distance == 0 and index in seen else 'out_of_order'
                stats[status] += 1
                writer.writerow((stamp, status, sweep, index, None, None, None, 1))
                continue
            missing = distance * BINS + index - last - 1
            if missing:
                carry, start = divmod(last + 1, BINS)
                stats['missing_bins'] += missing
                writer.writerow((stamp, 'gap', (prev + carry) & 0xffff, start,
                                 None, None, None, missing))
            if distance:
                finish_sweep()
                stats['skipped_sweeps'] += distance - 1

        seen.add(index)
        prev, last = sweep, index
        stats['samples'] += 1
        writer.writerow((stamp, 'ok', sweep, index, 902000 + 250 * index, mean, peak, 1))
        output.flush()

    if prev is not None:
        finish_sweep()
        tail = BINS - last - 1
        if tail:
            stats['edge_bins'] += tail
            writer.writerow((now(), 'edge', prev, last + 1, None, None, None, tail))
    output.flush()
    return stats


def main():
    parser = argparse.ArgumentParser(
        description='Read RF,sweep,bin,mean_raw,peak_raw from stdin and write CSV to stdout. '
                    'Only ok rows hold raw samples. JSON counts go to stderr at EOF.',
        epilog='Use one capture per boot. UTC is host receipt time, including on replay.')
    parser.add_argument('--strict', action='store_true',
                        help='also exit 1 for partial sweeps, gaps or rejected frames')
    args = parser.parse_args()
    stats = capture(sys.stdin.buffer, sys.stdout)
    print(json.dumps(stats, sort_keys=True), file=sys.stderr)
    issues = ('invalid', 'duplicate', 'out_of_order', 'missing_bins', 'partial_sweeps')
    return int(bool(stats['stopped']) or not stats['samples'] or (args.strict and any(stats[key] for key in issues)))


if __name__ == '__main__':
    sys.exit(main())
