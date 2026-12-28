# SPDX-License-Identifier: GPL-3.0-only
import csv
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import live
from rx2_stream import Radio, Survey


class DisplayTests(unittest.TestCase):
    def test_wrap_gap_and_stale(self):
        d=Survey()
        for line in (b'RF,65535,104,30,42',b'RF,0,0,29,36',b'RF,0,0,29,36',
                     b'RF,65535,102,29,36',b'RF,0,2,30,32',b'junk'):
            d.feed(line+b'\r\n',1)
        self.assertEqual((d.count,d.bad,d.lost),(3,3,1))
        self.assertIsNone(d.current()[1])
        self.assertEqual(d.current()[104],(30,42))
        d.feed(b'RF,2,0,33,41\r\n',2)
        self.assertEqual(d.lost,208)
        self.assertFalse(any(d.rows[1][2]))
        self.assertIsNone(d.current()[104])
        d.feed(b'STOP,7\r\n',3)
        self.assertEqual(d.stop,'STOP,7')

    def test_split_input(self):
        radio=Radio.__new__(Radio)
        radio.tail,radio.sync,radio.fd=b'',False,999
        with patch('rx2_stream.os.read',side_effect=[b'27,35\r\nRF,1,',b'0,30,35\r\n',b'']):
            self.assertEqual(radio.read(),[])
            self.assertEqual(radio.read(),[b'RF,1,0,30,35\r\n'])
            with self.assertRaises(OSError): radio.read()

    def test_window(self):
        app=live.QApplication.instance() or live.QApplication([])
        w=live.Window(False)
        for s in range(122):
            for i in range(105):
                w.data.feed(f'RF,{s},{i},30,39\r\n'.encode(),s+i/105)
        self.assertEqual((w.data.full,len(w.data.rows)),(122,120))
        w.pause.click()
        w.hold.click()
        w.data.feed(b'RF,122,0,50,55\r\n',122)
        self.assertEqual(w.frozen.hold[0],39)
        self.assertEqual(w.data.hold[0],55)
        w.depth.setValue(8)
        w.low.setValue(45)
        w.show()
        app.processEvents()
        self.assertFalse(w.grab().isNull())
        with tempfile.TemporaryDirectory() as tmp, patch.object(live,'FOLDER',Path(tmp)), \
                patch.object(live.QMessageBox,'information'):
            w.save()
            with next(Path(tmp).glob('*.csv')).open() as f:
                rows=list(csv.reader(f))
            self.assertEqual(len(rows),841)
            self.assertEqual(rows[-1],['121','104','928000','30','39'])
        w.pause.click()
        self.assertIsNone(w.frozen)
        w.clear()
        self.assertFalse(w.data.rows)
        w.close()

    def test_demo_uses_no_port(self):
        app=live.QApplication.instance() or live.QApplication([])
        with patch('live.Radio',side_effect=AssertionError('serial access')):
            w=live.Window()
            live.demo(w)
            self.assertEqual(w.data.full,120)
            self.assertFalse(w.reconnect.isEnabled() or w.apply.isEnabled())
            w.close()

    def test_reject_non_serial(self):
        with self.assertRaises(OSError):
            Radio('/dev/null')
