# SPDX-License-Identifier: GPL-3.0-only
import csv
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import live
from protocol import Decoder, Control, Benchmark, OK, decode, Frame
from rx2_stream import Radio


class RX3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=live.QApplication.instance() or live.QApplication([])
        with tempfile.TemporaryDirectory() as td:
            for name in ('console','scanner'):
                binary=Path(td)/name
                subprocess.run(['gcc','-std=c99','-O2','-Wall','-Wextra','-Werror','-Wno-cpp',
                                '-fsanitize=undefined','-fno-sanitize-recover=all',
                                f'test_{name}.c','-o',binary],check=True)
                result=subprocess.run([binary],check=True,capture_output=True,timeout=10)
            cls.raw=result.stdout
            cls.frames=[]
            pos=0
            for i in range(37):
                n=117 if 18<=i<36 else 222
                cls.frames.append(cls.raw[pos:pos+n])
                pos+=n
            cls.narrow=cls.raw[pos:]
            cls.raw=cls.raw[:pos]

    def test_firmware_narrow(self):
        d=Decoder()
        frames=d.feed(self.narrow)
        self.assertFalse(d.errors or d.buf)
        self.assertEqual(len(frames),16)
        for j,f in enumerate(frames):
            self.assertEqual(f.bounds,[(0,0),(71,73),(52,72),(104,104)][j//4])
            self.assertEqual((f.seq,f.mode),(35+j,j%4))
            for i,pair in enumerate(f.bins,f.first):
                samples=[i+3*k for k in range((8,2,1,1)[f.mode])]
                self.assertEqual(pair,(255,255) if i==104 else (0,0) if i==0 else (sum(samples)//len(samples),max(samples)))

    def test_c_frames(self):
        self.assertEqual(len(self.frames),37)
        for i,packet in enumerate(self.frames):
            f=decode(packet)
            self.assertEqual(f.seq,(65534+i)%65536)
            mode=i//9 if i<36 else 1
            self.assertEqual((f.mode,f.left),(mode,9-i%9 if i<36 else 0))
            self.assertEqual(f.bins[0],(0,0))
            self.assertEqual(f.bins[-1],(255,255))
            for j in range(1,104):
                samples=[j+3*k for k in range([8,2,1,1][mode])]
                self.assertEqual(f.bins[j],(sum(samples)//len(samples),max(samples)))

    def test_fragments_crc_and_resync(self):
        d=Decoder()
        frames=[]
        for b in self.raw:
            frames.extend(d.feed(bytes([b])))
        self.assertEqual(len(frames),37)
        for i in range(222):
            bad=bytearray(self.frames[0])
            bad[i]^=1
            self.assertIsNone(decode(bad))
            d=Decoder()
            valid=d.feed(b'junk'+bad+self.frames[1]+OK)
            self.assertEqual(valid,[frames[1],OK])
        self.assertEqual(Decoder().feed(self.frames[0][:130]+self.frames[1]),[frames[1]])

    def test_control(self):
        for choice in range(5):
            c=Control()
            sent=[]
            emit=sent.append
            c.event(decode(self.frames[0]),0,emit)
            self.assertFalse(c.ready(0))
            c.event(decode(self.frames[1]),1,emit)
            c.start(choice,1)
            for now in (1,1.07,1.14):
                c.tick(now,emit)
            c.event(OK,1.2,emit)
            self.assertEqual(sent,[b'+']*3)
            c.event(OK,2.4,emit)
            self.assertEqual(sent[-1],b'AT3%d\r'%choice)
            c.event(Frame(choice%4,9 if choice==4 else 0,0,[]),3,emit)
            self.assertFalse(c.phase or c.message)
            self.assertFalse(c.ready(3))
        with self.assertRaises(ValueError):
            Radio.__new__(Radio).write_control(b'AT&UPDATE\r')

    def test_timeout(self):
        c=Control()
        out=[]
        for i in range(2):
            c.event(decode(self.frames[i]),i,out.append)
        c.start(4,1)
        for t in (1,1.1,1.2,6):
            c.tick(t,out.append)
        c.event(OK,7,out.append)
        self.assertEqual(out,[b'+']*3)
        self.assertFalse(c.ready(7))

    def test_missing_benchmark_data(self):
        b=Benchmark()
        b.feed(decode(self.frames[0]),0)
        b.feed(decode(self.frames[2]),1)
        self.assertIsNone(b.expected)
        self.assertIn('Interrupted',b.status)

    def test_gui_end_to_end(self):
        w=live.Window(False)
        w.show()
        with tempfile.TemporaryDirectory() as td,patch.object(live,'FOLDER',Path(td)):
            for i,packet in enumerate(self.frames):
                w.consume(packet[:100],i*.25)
                w.consume(packet[100:],i*.25)
            w.status()
            self.app.processEvents()
            self.assertEqual((w.data.full,w.data.lost,w.data.bad),(37,0,0))
            self.assertEqual(w.bench.status,'Complete')
            self.assertEqual(w.profile,'Survey')
            with next(Path(td).glob('benchmark*.csv')).open() as file:
                rows=list(csv.reader(file))
            self.assertEqual(len(rows),5)
            self.assertTrue(all(float(r[1])==4 for r in rows[1:]))
            self.assertFalse(w.grab().isNull())
        w.close()

    def test_rx2_view_only(self):
        w=live.Window(False)
        w.consume(b'RF,2,0,28,31\r\nRF,2,1,29,31\r\n',0)
        w.status()
        self.assertFalse(w.apply.isEnabled() or w.run_test.isEnabled() or w.control.trusted)
        self.assertEqual(w.data.count,2)
        w.close()
    def test_desktop_over_virtual_serial(self):
        import pty
        import time
        import tty
        import select
        master,slave=pty.openpty()
        tty.setraw(slave)
        os.set_blocking(slave,False)
        w=live.Window(False)
        w.radio=Radio.__new__(Radio)
        w.radio.fd=slave
        try:
            with tempfile.TemporaryDirectory() as td,patch.object(live,'FOLDER',Path(td)):
                # Supply two consecutive normal frames with recomputed checksums.
                from binascii import crc_hqx
                for seq in (65532,65533):
                    body=bytes([1,0])+seq.to_bytes(2,'little')+self.frames[-1][8:-2]
                    os.write(master,b'RX4!'+body+crc_hqx(body,65535).to_bytes(2,'little'))
                    self.assertTrue(select.select([slave],[],[],1)[0])
                    w.tick()
                    w.status()
                self.assertTrue(w.run_test.isEnabled())
                w.run_test.click()
                for _ in range(3):
                    w.tick()
                    self.assertTrue(select.select([master],[],[],1)[0])
                    self.assertEqual(os.read(master,32),b'+')
                    time.sleep(.08)
                time.sleep(1.04)
                os.write(master,b'OK\r\n')
                self.assertTrue(select.select([slave],[],[],1)[0])
                w.tick()
                self.assertTrue(select.select([master],[],[],1)[0])
                self.assertEqual(os.read(master,32),b'AT34\r')
                for packet in self.frames:
                    os.write(master,packet)
                    self.assertTrue(select.select([slave],[],[],1)[0])
                    w.tick()
                    self.app.processEvents()
                self.assertEqual(w.control.message,'')
                self.assertEqual(w.bench.status,'Complete')
                self.assertEqual(w.data.full,39)
                self.assertFalse(select.select([master],[],[],0)[0])
        finally:
            w.close()
            os.close(master)
