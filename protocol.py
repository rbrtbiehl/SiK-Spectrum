# SPDX-License-Identifier: GPL-3.0-only
"""RX3 wire protocol, no hardware dependencies."""
from binascii import crc_hqx
from dataclasses import dataclass
from statistics import median

NAMES = ('Reference', 'Survey', 'Fast', 'Sprint')
COUNTS = (8,2,1,1)
MAGIC = b'RX3!'
OK = b'OK\r\n'


@dataclass
class Frame:
    mode: int
    left: int
    seq: int
    bins: list


def decode(packet):
    body = packet[4:-2]
    if (len(packet)!=220 or packet[:4]!=MAGIC or
            crc_hqx(body,65535)!=int.from_bytes(packet[-2:],'little')):
        return None
    mode,left,lo,hi=body[:4]
    if mode>=4 or left>9:
        return None
    bins=list(zip(body[4::2],body[5::2]))
    if any(not p//COUNTS[mode] <= m <= p for m,p in bins):
        return None
    return Frame(mode,left,lo+256*hi,bins)


class Decoder:
    def __init__(self):
        self.buf=b''
        self.errors=0
        self.binary=False

    def feed(self,chunk):
        self.buf+=chunk
        events=[]
        while self.buf:
            if self.buf.startswith(MAGIC):
                if len(self.buf)<220:
                    break
                f=decode(self.buf[:220])
                if f:
                    self.binary=True
                    self.buf=self.buf[220:]
                    events.append(f)
                    continue
                self.errors+=1
                self.buf=self.buf[1:]
                continue
            if self.buf.startswith(OK):
                events.append(OK)
                self.buf=self.buf[4:]
                continue
            if self.buf.startswith(b'STOP,') or (not self.binary and self.buf.startswith(b'RF,')):
                end=self.buf.find(b'\n')
                if 0<=end<32 and MAGIC not in self.buf[:end]:
                    events.append(self.buf[:end+1])
                    self.buf=self.buf[end+1:]
                    continue
                if len(self.buf)<32 and MAGIC not in self.buf:
                    break
            if len(self.buf)<5:
                break
            self.buf=self.buf[1:]
        return events


class Control:
    """No arbitrary writes. Only send a mode after a fresh guarded prompt."""
    def __init__(self):
        self.last=None
        self.trusted=False
        self.phase=''
        self.message=''
        self.allowed_at=0

    def ready(self,now):
        return bool(self.trusted and self.last and now-self.last[1]<2 and
                    not self.phase and now>=self.allowed_at)

    def start(self,choice,now):
        if choice not in range(5) or not self.ready(now):
            raise ValueError('No recent consecutive RX3 frames')
        self.choice=choice
        self.phase='escape'
        self.message='Waiting for USB prompt'
        self.next=now
        self.sent=0
        self.deadline=now+4

    def cancel(self,now):
        self.phase=''
        self.message='Unconfirmed · check mode'
        self.allowed_at=now+6
        self.trusted=False

    def tick(self,now,write):
        if self.phase and now>=self.deadline:
            self.cancel(now)
        if self.phase=='escape' and now>=self.next:
            if self.sent and now-self.next>.6:
                self.cancel(now)
                return
            write(b'+')
            self.sent+=1
            self.next=now+.06
            if self.sent==3:
                self.phase='prompt'
                self.earliest=now+0.9
                self.deadline=now+3.5

    def event(self,item,now,write):
        if self.phase and now>=self.deadline:
            self.cancel(now)
        if item==OK and self.phase=='prompt' and now>=self.earliest:
            write((b'AT30\r',b'AT31\r',b'AT32\r',b'AT33\r',b'AT34\r')[self.choice])
            self.phase='confirm'
            self.deadline=now+3
            self.allowed_at=now+1.3
            self.message='Confirming profile'
        if isinstance(item,Frame):
            self.trusted=bool(self.last and (item.seq-self.last[0])%65536==1 and now-self.last[1]<2)
            self.last=(item.seq,now)
            if self.phase=='confirm':
                expected=(0,9) if self.choice==4 else (self.choice,0)
                if (item.mode,item.left)==expected:
                    self.phase=self.message=''
                else:
                    self.cancel(now)


class Benchmark:
    def __init__(self):
        self.results=[]
        self.status=''
        self.expected=None

    def feed(self,f,now):
        if (f.mode,f.left)==(0,9):
            self.results=[]
            self.expected=(0,9,f.seq)
        if not self.expected:
            if f.left and not self.status:
                self.status='Partial run · restart benchmark'
            return
        if (f.mode,f.left,f.seq)!=self.expected or (f.left!=9 and now<=self.previous):
            self.expected=None
            self.status='Interrupted · discard partial run'
            return
        self.previous=now
        self.status=f'{NAMES[f.mode]}  {10-f.left}/9'
        if f.left==9:
            self.start=now
            self.means=[]
            self.peaks=[]
        else:
            self.means.extend(m for m,p in f.bins)
            self.peaks.extend(p for m,p in f.bins)
        self.expected=(f.mode,f.left-1,(f.seq+1)%65536)
        if f.left==1:
            seconds=(now-self.start)/8
            self.results.append((NAMES[f.mode],round(1/seconds,3),round(1000*seconds,2),
                                 median(self.means),max(self.peaks)))
            self.expected=(f.mode+1,9,(f.seq+1)%65536)
            if f.mode==3:
                self.status='Complete'
                self.expected=None
