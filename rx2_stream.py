# SPDX-License-Identifier: GPL-3.0-only
"""Explicit Linux CP210x ground UART. Profile commands only via protocol.Control."""
from pathlib import Path
import fcntl
import os
import subprocess
import termios
import tty

from capture import BINS, parse

def resolve_port(path):
    import re
    node = Path(path).resolve(strict=True)
    if node.parent != Path('/dev') or not re.fullmatch('ttyUSB[0-9]+',node.name):
        raise OSError('Select a Linux USB serial port')
    dev = (Path('/sys/class/tty') / node.name / 'device').resolve()
    usb = next((p for p in dev.parents if (p/'idVendor').exists()), None)
    if usb is None or [(usb/k).read_text().strip() for k in ('idVendor','idProduct')] != ['10c4','ea60']:
        raise OSError('Expected a CP210x bridge')
    return str(node)


class Radio:
    def __init__(self, path):
        port = resolve_port(path)
        if subprocess.run(['fuser','-s',port]).returncode != 1:
            raise OSError('USB port busy')
        self.fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            fcntl.ioctl(self.fd, termios.TIOCEXCL)
            if resolve_port(path)!=port or not os.path.samestat(os.fstat(self.fd),os.stat(port)):
                raise OSError('USB device changed')
            self.old = termios.tcgetattr(self.fd)
            tty.setraw(self.fd, termios.TCSANOW)
            attrs = termios.tcgetattr(self.fd)
            attrs[4] = attrs[5] = termios.B57600
            attrs[2] = (attrs[2] | termios.CLOCAL | termios.CREAD) & ~(
                termios.CRTSCTS | termios.HUPCL | termios.CSTOPB)
            termios.tcsetattr(self.fd, termios.TCSANOW, attrs)
            termios.tcflush(self.fd, termios.TCIFLUSH)
            self.tail = b''
            self.sync = False
        except Exception:
            self.close()
            raise

    def close(self):
        try:
            if hasattr(self, 'old'):
                termios.tcsetattr(self.fd, termios.TCSANOW, self.old)
        except OSError:
            pass
        finally:
            os.close(self.fd)

    def write_control(self, data):
        import re
        r=re.fullmatch(rb'AT4([0-9]{3})([0-9]{3})\r',data)
        if not (r and int(r[1])<=int(r[2])<=104) and data not in (b'+',b'AT30\r',b'AT31\r',b'AT32\r',b'AT33\r',b'AT34\r'):
            raise ValueError('Unsupported command')
        if os.write(self.fd,data)!=len(data):
            raise OSError('Short USB write')

    def chunk(self):
        try:
            chunk = os.read(self.fd, 8192)
        except BlockingIOError:
            return b''
        if not chunk:
            raise OSError('USB disconnected')
        return chunk

    def read(self):
        chunk=self.chunk()
        lines = (self.tail + chunk).split(b'\n')
        self.tail = lines.pop()[:64]
        if lines and not self.sync:
            self.sync = True
            if not lines[0].startswith((b'RF,', b'STOP,')):
                lines.pop(0)
        return [line+b'\n' for line in lines]


class Survey:
    """Rows are newest first. A missing bin has no intensity."""
    def __init__(self,first=0,size=BINS):
        self.first=first
        self.size=size
        self.rows = []
        self.hold = [None]*self.size
        self.count = self.bad = self.lost = self.full = 0
        self.last = self.period = self.stop = None

    def feed(self, line, now):
        if line.rstrip() in [b'STOP,%d' % i for i in range(1,9)]:
            self.stop = line.decode().strip()
            return
        frame = parse(line)
        if not frame:
            self.bad += 1
            return
        self.sample(*frame,now)

    def sample(self,s,i,m,p,now):
        if self.rows:
            delta = (s-self.rows[0][0]) & 65535
            gap = delta*self.size+i-self.index-1
            if gap < 0 or delta >= 32768:
                self.bad += 1
                return
            self.lost += gap
            for k in range(min(delta-1,119),0,-1):
                self.rows.insert(0, ((s-k)&65535, None, [None]*self.size))
        if not self.rows or s != self.rows[0][0]:
            self.rows.insert(0,(s,now,[None]*self.size))
            del self.rows[120:]
        self.rows[0][2][i] = (m,p)
        self.hold[i] = max(self.hold[i] or 0,p)
        self.index, self.last = i, now
        self.count += 1
        if i == self.size-1 and all(self.rows[0][2]):
            self.full += 1
            if len(self.rows)>1 and all(self.rows[1][2]):
                span=1
                while span<min(8,len(self.rows)-1) and all(self.rows[span+1][2]):
                    span+=1
                self.period=(self.rows[0][1]-self.rows[span][1])/span

    def current(self):
        if not self.rows:
            return [None]*self.size
        return [v if v or i<=self.index or len(self.rows)<2 else self.rows[1][2][i]
                for i,v in enumerate(self.rows[0][2])]
