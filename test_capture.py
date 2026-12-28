# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic scanner frames only."""
import csv
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest

from capture import capture, parse, utc_now


def frame(sweep, index):
    return f'RF,{sweep},{index},19,22\r\n'.encode('ascii')


def decode(data):
    output = io.StringIO()
    stats = capture(io.BytesIO(data), output, lambda: '2026-12-27T23:50:00+00:00')
    return list(csv.DictReader(io.StringIO(output.getvalue()))), stats


class CaptureTests(unittest.TestCase):
    def test_complete_wrap(self):
        rows, stats = decode(b''.join(frame(s, i) for s in (65535, 0) for i in range(105)))
        self.assertEqual(stats['complete_sweeps'], 2)
        self.assertEqual(stats['samples'], 210)
        self.assertEqual(stats['missing_bins'] + stats['edge_bins'], 0)
        self.assertEqual([r['center_khz'] for r in rows[:105]],
                         [str(k) for k in range(902000, 928001, 250)])
        self.assertTrue(all(row['status'] == 'ok' and row['mean_raw'] == '19'
                            and row['peak_raw'] == '22' for row in rows))
        self.assertEqual(rows[0]['received_utc'], '2026-12-27T23:50:00+00:00')
        self.assertTrue(utc_now().endswith('+00:00'))

    def test_missing_sweep_and_partial_edges(self):
        rows, stats = decode(frame(65535, 104) + frame(1, 2))
        self.assertEqual([r['status'] for r in rows], ['edge', 'ok', 'gap', 'ok', 'edge'])
        self.assertEqual([rows[2][k] for k in ('sweep', 'bin', 'count')], ['0', '0', '107'])
        self.assertEqual(stats['missing_bins'], 107)
        self.assertEqual(stats['edge_bins'], 104 + 102)
        self.assertEqual(stats['skipped_sweeps'], 1)
        self.assertEqual(stats['partial_sweeps'], 2)
        for row in rows[::2]:
            self.assertEqual((row['mean_raw'], row['peak_raw']), ('', ''))

    def test_duplicates_late_frames_and_gaps(self):
        rows, stats = decode(b''.join(frame(s, i) for s, i in
                                      [(5, 0), (5, 2), (5, 0), (5, 1), (4, 104), (6, 0)]))
        self.assertEqual([r['status'] for r in rows], [
            'ok', 'gap', 'ok', 'duplicate', 'out_of_order', 'out_of_order', 'gap', 'ok', 'edge'])
        self.assertEqual(stats['samples'], 3)
        self.assertEqual(stats['missing_bins'], 103)
        self.assertEqual(stats['duplicate'], 1)
        self.assertEqual(stats['out_of_order'], 2)
        self.assertEqual(stats['partial_sweeps'], 2)

    def test_corrupt_or_truncated_lines(self):
        invalid = [b'RF,1,0,2,1\n', b'RF,0,0,0,255\n', b'RF,0,0,1,256\n',
                   b'RF,65536,0,0,0\n', b'RF,2,105,0,0\n', b'RF,2,-1,1,1\n',
                   b'\xff\n', b'=formula\n', b'RF,1,0,0,0,0\n', b'\n',
                   b'X' * 1024 + frame(2, 3)]
        rows, stats = decode(b''.join(invalid) + frame(9, 0) + b'RF,9,1,19,22')
        self.assertEqual(stats['invalid'], len(invalid) + 1)
        self.assertEqual(stats['samples'], 1)
        self.assertTrue(all(not row['sweep'] for row in rows if row['status'] == 'invalid'))
        self.assertEqual(parse(b'RF,0,0,31,255\n'), (0, 0, 31, 255))
        self.assertEqual(parse(b'RF,0,0,0,0\n'), (0, 0, 0, 0))

    def test_halted_device_stops_capture(self):
        rows, stats = decode(frame(0, 0) + b'STOP,7\r\n' + frame(0, 1))
        self.assertEqual([r['status'] for r in rows], ['ok', 'stop_7', 'edge'])
        self.assertEqual(stats['stopped'], 7)
        self.assertEqual(stats['samples'], 1)
        self.assertFalse(rows[1]['mean_raw'])

    def test_cli_exit_codes(self):
        script = Path(__file__).with_name('capture.py')
        full = b''.join(frame(1, i) for i in range(105))
        for data, args, expected in ((b'', [], 1), (frame(1, 0), [], 0),
                                     (frame(1, 0), ['--strict'], 1), (full, ['--strict'], 0),
                                     (full + b'status\n', ['--strict'], 1), (full + b'STOP,8\r\n', [], 1)):
            result = subprocess.run([sys.executable, '-B', script, *args],
                                    input=data, capture_output=True)
            self.assertEqual(result.returncode, expected, result.stderr)
            self.assertIn('samples', json.loads(result.stderr))
            self.assertTrue(result.stdout.startswith(b'received_utc,'))


if __name__ == '__main__':
    unittest.main()
