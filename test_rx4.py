# SPDX-License-Identifier: GPL-3.0-only
import csv
import os
import tempfile
import unittest
from binascii import crc_hqx
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from protocol import Control,Decoder,OK,decode,range_command
import live
from rx2_stream import Radio,Survey


def packet(seq,first=71,last=73,mode=3):
    payload=bytes((mode,0,seq&255,seq>>8,first,last))
    payload+=(b'\x21\x28' if mode<2 else b'\x21')*(last-first+1)
    return b'RX4!'+payload+crc_hqx(payload,65535).to_bytes(2,'little')


class RangeTests(unittest.TestCase):
    def test_all_ranges(self):
        for start in range(105):
            for end in range(start,105):
                for mode in (0,3):
                    raw=packet(0,start,end,mode)
                    f=decode(raw)
                    self.assertEqual(f.bounds,(start,end))
                    self.assertEqual(len(raw),12+(end-start+1)*(2 if mode==0 else 1))
                    self.assertEqual(f.bins[-1],(33,33 if mode==3 else 40))

    def test_corruption_and_bounds(self):
        for a,b in ((0,105),(5,4),(200,200)):
            self.assertIsNone(decode(packet(0,a,b)))
            with self.assertRaises(ValueError): range_command((a,b))
            with self.assertRaises(ValueError):
                Radio.__new__(Radio).write_control(b'AT4%03d%03d\r'%(a,b))
        d=Decoder()
        self.assertFalse(d.feed(packet(1)[:-1]+b'X'))
        self.assertEqual(d.errors,1)
        self.assertEqual(d.feed(packet(2))[0].seq,2)

    def test_confirmation_and_legacy(self):
        c=Control()
        send=[]
        for i in (0,1):
            c.event(decode(packet(i)),i,send.append)
        c.start((0,0),1)
        for now in (1,1.1,1.2): c.tick(now,send.append)
        c.event(OK,2.4,send.append)
        self.assertEqual(send,[b'+']*3+[b'AT4000000\r'])
        c.event(decode(packet(2,0,0)),3,send.append)
        self.assertFalse(c.phase or c.message)
        payload=bytes([0,0,3,0])+bytes([30,38])*105
        f=decode(b'RX3!'+payload+crc_hqx(payload,65535).to_bytes(2,'little'))
        self.assertEqual(f.bounds,(0,104))
        c.event(f,4,send.append)
        with self.assertRaises(ValueError): c.start((0,3),5)

    def test_occupancy(self):
        s=Survey(5,1)
        for seq,p in ((0,90),(2,40),(3,20)):
            s.sample(seq,0,20,p,seq)
        s.baseline=[20]
        busy,trail,_=live.analysis(s,8,30,5)
        self.assertEqual(busy,[1/3])
        self.assertEqual(trail,[55])
        self.assertEqual(s.lost,1)

    def test_window(self):
        app=live.QApplication.instance() or live.QApplication([])
        w=live.Window(False)
        w.show()
        for i in range(10): w.consume(packet(i),i*.04)
        w.status()
        w.learn.click()
        self.assertEqual(w.data.baseline,[33]*3)
        self.assertEqual(w.data.lost,0)
        with tempfile.TemporaryDirectory() as tmp,patch.object(live,'FOLDER',Path(tmp)),patch.object(live.QMessageBox,'information'):
            w.save()
            with next(Path(tmp).glob('*.csv')).open() as fp:
                rows=list(csv.reader(fp))
            self.assertEqual(rows[1][1:],['71','919750','33','33'])
            self.assertEqual(rows[-1][2],'920250')
        w.consume(packet(10,104,104),1)
        w.status()
        app.processEvents()
        self.assertEqual(w.data.full,1)
        self.assertFalse(w.learn.isChecked())
        self.assertFalse(w.grab().isNull())
        w.close()
