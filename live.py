# SPDX-License-Identifier: GPL-3.0-only
"""RX3 desktop viewer. Run with /usr/bin/python3 live.py."""
import csv
from protocol import Frame, Decoder, Control, Benchmark, NAMES, OK
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

from PyQt5.QtCore import Qt, QRectF, QPointF, QTimer
from PyQt5.QtGui import QColor, QPainter, QFont, QLinearGradient, QImage, QPen, QPainterPath
from PyQt5.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
                             QComboBox, QLabel, QSpinBox, QMessageBox)
from rx2_stream import Radio, Survey, BINS

CYAN, AMBER, WHITE, DIM = '#41e6d0','#ffb864','#edf5fc','#93a8be'
GRID, PANEL = '#23344a','#0e1928'
COLORS = ['#101933','#273e89','#137ec0','#1bd7bd','#f6e775','#ff793f','#ff3967']
FOLDER = Path.home()/'SiK-Spectrum-sessions'


def mhz(i):
    return f'{902+i/4:.2f}'


class Plot(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.host = parent
        self.setMouseTracking(True)
        self.cursor = None
        self.setMinimumSize(910,525)

    def mouseMoveEvent(self, event):
        self.cursor = event.pos()
        self.update()

    def leaveEvent(self, event):
        self.cursor = None
        self.update()

    def paintEvent(self, event):
        host = self.host
        data = host.frozen or host.data
        values = data.current()
        low, high = host.low.value(), host.high.value()
        w,h = self.width(),self.height()
        left,right = 57,w-37
        width = right-left
        top,bottom = 125,int(h*.51)
        start,end = bottom+80,h-36
        depth = host.depth.value()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        def text(x,y,s,color=DIM,size=12,bold=False,align=Qt.AlignLeft,span=260):
            f=QFont('DejaVu Sans')
            f.setPixelSize(size)
            f.setBold(bold)
            p.setFont(f)
            p.setPen(QColor(color))
            p.drawText(QRectF(x,y,span,28),align|Qt.AlignVCenter,s)

        def line(x,y,u,v,color=GRID,weight=1):
            p.setPen(QPen(QColor(color),weight))
            p.drawLine(QPointF(x,y),QPointF(u,v))

        def x(i): return left+(i+.5)*width/BINS
        def y(v): return bottom-(v-low)*(bottom-top)/(high-low)
        valid = [(i,v) for i,v in enumerate(values) if v]
        strong = max(valid,key=lambda r:r[1][0]) if valid else None
        metrics = [('STRONGEST BIN',mhz(strong[0])+' MHz' if strong else '—',CYAN),
                   ('STRONGEST RSSI',str(strong[1][0]) if strong else '—',WHITE),
                   ('HIGHEST PEAK',str(max(v[1] for _,v in valid)) if valid else '—',AMBER),
                   ('MEDIAN MEAN',f'{statistics.median(v[0] for _,v in valid):g}' if valid else '—',WHITE),
                   ('SWEEP TIME',f'{data.period:.2f} s' if data.period else '—',WHITE)]
        for j,(label,value,color) in enumerate(metrics):
            a=18+j*w/5
            if j: line(a-18,8,a-18,58)
            text(a,0,label,DIM,11,True)
            text(a,26,value,color,21,True)
        p.fillRect(0,77,w,bottom-77+39,QColor(PANEL))
        text(16,83,'Spectrum',WHITE,16,True)
        text(127,84,'RSSI  /  raw',DIM)
        for j,(label,color) in enumerate([('Mean',CYAN),('Peak',AMBER),('Hold','#db93ff')]):
            if j==2 and not host.hold.isChecked(): continue
            a=w-260+84*j
            line(a,98,a+15,98,color,2)
            text(a+21,84,label,color)
        p.fillRect(QRectF(left,top,width,bottom-top),QColor('#091421'))
        for j in range(6):
            v=low+(high-low)*j/5
            line(left,y(v),right,y(v))
            text(0,y(v)-14,f'{v:g}',DIM,11,False,Qt.AlignRight,left-10)
        for i in range(0,105,8):
            line(x(i),top,x(i),bottom)
            for base in (bottom,end):
                text(x(i)-20,base+2,str(902+i//4),DIM,12,False,Qt.AlignCenter,40)
        p.save()
        p.setClipRect(QRectF(left,top,width,bottom-top))
        if data.rows and not host.decoder.binary:
            a=x(data.index)
            line(a,top,a,bottom,'#678096')
        def trace(series,color,weight,fill=False):
            path=QPainterPath()
            first=None
            for i,v in enumerate(series+[None]):
                if v is None:
                    if first is not None:
                        if fill:
                            area=QPainterPath(path)
                            area.lineTo(x(i-1),bottom)
                            area.lineTo(x(first),bottom)
                            grad=QLinearGradient(0,top,0,bottom)
                            grad.setColorAt(0,QColor('#9341e6d0'))
                            grad.setColorAt(1,QColor('#1041e6d0'))
                            p.fillPath(area,grad)
                        p.strokePath(path,QPen(QColor(color),weight))
                        first=None
                        path=QPainterPath()
                elif first is None:
                    path.moveTo(x(i),y(max(low,min(high,v))))
                    first=i
                else:
                    path.lineTo(x(i),y(max(low,min(high,v))))
        if host.hold.isChecked(): trace(data.hold,'#db93ff',1.3)
        trace([v and v[1] for v in values],AMBER,1.5)
        trace([v and v[0] for v in values],CYAN,2,True)
        p.restore()
        if any(v[1]>high or v[0]<low for _,v in valid) or (
                host.hold.isChecked() and any((v or 0)>high for v in data.hold)):
            text(235,84,'Outside scale',AMBER,12,True)
        text(16,bottom+44,'Waterfall',WHITE,16,True)
        text(126,bottom+45,('Mean' if host.water.currentIndex() else 'Peak')+' RSSI   /   newest first')
        ramp=QLinearGradient(w-220,0,w-50,0)
        for i,c in enumerate(COLORS): ramp.setColorAt(i/(len(COLORS)-1),QColor(c))
        p.fillRect(QRectF(w-220,bottom+55,170,9),ramp)
        text(w-255,bottom+45,str(low))
        text(w-42,bottom+45,str(high))
        # One source pixel per physical bin and sweep. Never interpolate gaps.
        strip=QImage(256,1,QImage.Format_RGB32)
        q=QPainter(strip)
        ramp.setStart(low,0)
        ramp.setFinalStop(high,0)
        q.fillRect(0,0,256,1,ramp)
        q.end()
        lut=[strip.pixel(i,0) for i in range(256)]
        image=QImage(BINS,depth,QImage.Format_RGB32)
        image.fill(QColor('#070e18'))
        for j,(_,_,row) in enumerate(data.rows[:depth]):
            for i,v in enumerate(row):
                if v: image.setPixel(i,j,lut[v[1-host.water.currentIndex()]])
        p.drawImage(QRectF(left,start,width,end-start),image)
        for j in range(5):
            yy=start+(end-start)*j/4
            text(0,yy-14,'Now' if j==0 else f'−{round(depth*j/4)}',DIM,11,False,Qt.AlignRight,left-10)
        for i in range(0,105,8): line(x(i),start,x(i),end,'#22ffffff')
        if self.cursor:
            a,b=self.cursor.x(),self.cursor.y()
            if left<=a<right and (top<=b<=bottom or start<=b<end):
                i=int((a-left)*BINS/width)
                row=int((b-start)*depth/(end-start)) if b>=start else -1
                v=values[i] if row<0 else data.rows[row][2][i] if row<len(data.rows) else None
                line(x(i),top,x(i),bottom,WHITE)
                line(x(i),start,x(i),end,WHITE)
                if row>=0: line(left,b,right,b,WHITE)
                label=mhz(i)+' MHz    '+(f'Mean {v[0]}    Peak {v[1]}' if v else 'No sample')
                bx=min(w-263,a+12)
                by=b-38 if b>top+40 else b+12
                p.fillRect(bx,by,260,30,QColor('#07111f'))
                text(bx+10,by,label,WHITE,12,True)
        p.end()


class Window(QWidget):
    def __init__(self, live=False, port=None):
        super().__init__()
        self.port=port
        self.setWindowTitle('SiK-Spectrum  •  RX3')
        self.resize(1190,850)
        self.setStyleSheet("""
            QWidget { background:#080f1b; color:#cbd9ea; font:13px 'DejaVu Sans'; }
            QPushButton,QSpinBox,QComboBox { background:#142236; border:1px solid #2a3c52;
                padding:6px 10px; border-radius:5px; }
            QPushButton:disabled {color:#637288}
            QPushButton:hover {border-color:#41e6d0}
            QPushButton:checked {background:#135651; color:white}
        """)
        self.data=Survey()
        self.frozen=self.radio=None
        self.error='Offline'
        layout=QVBoxLayout(self)
        layout.setContentsMargins(20,15,20,14)
        header=QHBoxLayout()
        layout.addLayout(header)
        header.addWidget(QLabel('<b style="color:#41e6d0;font-size:21px">RX3</b> &nbsp; '
                                '<b style="font-size:17px">Spectrum monitor</b> &nbsp; 902–928 MHz'))
        header.addStretch()
        self.state=QLabel()
        header.addWidget(self.state)
        def button(label,callback,toggle=False):
            b=QPushButton(label)
            b.setCheckable(toggle)
            b.clicked.connect(callback)
            header.addWidget(b)
            return b
        self.hold=button('Peak hold',self.repaint_plot,True)
        self.pause=button('Freeze',self.freeze,True)
        button('Clear',self.clear)
        button('Save CSV',self.save)
        self.reconnect=button('Reconnect',self.connect_radio)
        self.reset_link()
        bar=QHBoxLayout()
        layout.addLayout(bar)
        self.mode_label=QLabel()
        bar.addWidget(self.mode_label)
        bar.addStretch()
        self.selector=QComboBox()
        self.selector.addItems(['Reference · 4 ms × 8','Survey · 1 ms × 2','Fast · 500 µs × 1','Sprint · 300 µs × 1'])
        self.selector.setToolTip('Settling time and sample count. Sprint is experimental.')
        bar.addWidget(self.selector)
        self.apply=QPushButton('Apply')
        self.apply.clicked.connect(lambda:self.request(self.selector.currentIndex()))
        bar.addWidget(self.apply)
        self.run_test=QPushButton('Benchmark')
        self.run_test.clicked.connect(lambda:self.request(4))
        bar.addWidget(self.run_test)
        self.water=QComboBox()
        self.water.addItems(['Peak waterfall','Mean waterfall'])
        self.water.currentIndexChanged.connect(self.repaint_plot)
        bar.addWidget(self.water)
        self.report=QLabel()
        self.report.setStyleSheet('color:#41e6d0')
        layout.addWidget(self.report)
        self.plot=Plot(self)
        layout.addWidget(self.plot,1)
        footer=QHBoxLayout()
        layout.addLayout(footer)
        self.info=QLabel()
        footer.addWidget(self.info)
        footer.addStretch()
        def spinner(label,lo,hi,value,step):
            footer.addWidget(QLabel(label))
            s=QSpinBox()
            s.setRange(lo,hi)
            s.setValue(value)
            s.setSingleStep(step)
            s.valueChanged.connect(self.repaint_plot)
            footer.addWidget(s)
            return s
        self.low=spinner('Min',0,254,20,5)
        self.high=spinner('Max',1,255,70,5)
        self.low.valueChanged.connect(lambda v:self.high.setMinimum(v+1))
        self.high.valueChanged.connect(lambda v:self.low.setMaximum(v-1))
        self.high.setMinimum(21)
        self.low.setMaximum(69)
        self.depth=spinner('Sweeps',8,120,40,8)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.tick)
        if live:
            self.connect_radio()
            self.timer.start(15)
        else:
            self.status()

    def repaint_plot(self):
        self.plot.update()

    def clear(self):
        self.frozen=None
        self.pause.setChecked(False)
        self.pause.setText('Freeze')
        self.data=Survey()
        self.status()

    def freeze(self,checked):
        import copy
        self.frozen=copy.deepcopy(self.data) if checked else None
        self.pause.setText('Resume' if checked else 'Freeze')
        self.status()

    def disconnect(self):
        if self.radio:
            self.radio.close()
            self.radio=None

    def connect_radio(self):
        self.disconnect()
        self.reset_link()
        self.clear()
        try:
            self.radio=Radio(self.port)
            self.error='Waiting for data'
        except OSError as e:
            self.error=str(e)[:32]
        self.status()

    def reset_link(self):
        self.decoder=Decoder()
        self.control=Control()
        self.bench=Benchmark()
        self.profile=''
        self.notice=''
        self.next_draw=0
        self.preview=False

    def request(self,choice):
        now=time.monotonic()
        if self.radio and self.control.ready(now) and not self.preview:
            self.control.start(choice,now)
            self.status()

    def consume(self,chunk,now):
        errors=self.decoder.errors
        for item in self.decoder.feed(chunk):
            self.control.event(item,now,self.radio.write_control if self.radio else None)
            if isinstance(item,Frame):
                self.profile=NAMES[item.mode]
                self.bench.feed(item,now)
                for i,(m,p) in enumerate(item.bins):
                    self.data.sample(item.seq,i,m,p,now)
                if self.bench.status=='Complete' and not self.notice:
                    try:
                        FOLDER.mkdir(mode=0o700,exist_ok=True)
                        path=FOLDER/datetime.now().strftime('benchmark-%Y%m%d-%H%M%S-%f.csv')
                        with path.open('x',newline='') as f:
                            out=csv.writer(f)
                            out.writerow(['profile','sweeps_per_s','period_ms','median_mean_raw','max_peak_raw'])
                            out.writerows(self.bench.results)
                        self.notice='CSV saved'
                        self.report.setToolTip(str(path))
                    except OSError:
                        self.notice='CSV failed'
                elif item.left:
                    self.notice=''
            elif item!=OK:
                self.data.feed(item,now)
                if self.data.stop:
                    self.error=self.data.stop
                    self.disconnect()
                    break
        self.data.bad+=self.decoder.errors-errors

    def tick(self):
        now=time.monotonic()
        if self.radio:
            try:
                self.consume(self.radio.chunk(),now)
                if self.radio:
                    self.control.tick(now,self.radio.write_control)
            except OSError as e:
                self.error=str(e)[:32]
                self.disconnect()
        if now>=self.next_draw:
            self.next_draw=now+.065
            self.status()

    def status(self):
        live=self.radio and self.data.last is not None
        recent=live and time.monotonic()-self.data.last<2
        label=('LIVE' if recent else 'STALE' if live else self.error)
        can=bool(recent and not self.frozen and self.control.ready(time.monotonic()))
        self.apply.setEnabled(can)
        self.run_test.setEnabled(can and not self.bench.expected)
        profile=('RX3  /  '+self.profile if self.profile else 'RX2  /  view only' if self.data.count else 'USB')
        rate=f'{1/self.data.period:.2f} sweeps/s' if self.data.period else ''
        if self.preview: profile,rate='Synthetic signal','USB disabled'
        self.mode_label.setText(profile+'     '+(self.control.message or rate))
        self.report.setVisible(bool(self.bench.status))
        self.report.setText('Benchmark    '+self.bench.status+'    '+self.notice+'    '+
                            '     '.join(f'{r[0]} {r[1]:.2f}/s' for r in self.bench.results))
        if self.preview: label='DEMO'
        if self.frozen: label='FROZEN  /  '+label
        self.state.setText('●  '+label+'  ')
        self.state.setStyleSheet('color:'+ (CYAN if recent and not self.frozen else AMBER))
        d=self.frozen or self.data
        self.info.setText(f'{Path(self.port).name if self.port else "Offline"}   ·   250 kHz   ·   {d.full:,} complete   ·   {d.lost:,} missing   ·   {d.bad:,} rejected')
        self.plot.update()

    def save(self):
        d=self.frozen or self.data
        if not d.rows:
            QMessageBox.information(self,'RX3','No readings yet.')
            return
        try:
            FOLDER.mkdir(mode=0o700,exist_ok=True)
            path=FOLDER/datetime.now().strftime('RX3-%Y%m%d-%H%M%S-%f.csv')
            with path.open('x',newline='') as f:
                out=csv.writer(f)
                out.writerow(['sweep','bin','center_khz','mean_raw','peak_raw'])
                for s,_,row in reversed(d.rows[:self.depth.value()]):
                    for i,v in enumerate(row):
                        out.writerow([s,i,902000+250*i,*(v or ('',''))])
            QMessageBox.information(self,'Saved waterfall',str(path))
        except OSError as e:
            QMessageBox.warning(self,'Cannot save',str(e))

    def closeEvent(self,event):
        self.disconnect()
        event.accept()


def demo(window):
    """Deterministic synthetic waterfall, with no USB access."""
    import random
    rng=random.Random(915)
    window.preview=True
    window.reconnect.setEnabled(False)
    for s in range(120):
        center=rng.randrange(4,101)
        for i in range(BINS):
            strength=max(0,33-14*abs(i-center)) if s%5 else 0
            mean=28+rng.randrange(5)+strength+(10 if i==65 else 0)
            window.data.sample(s,i,mean,mean+rng.randrange(7),s*.128)
    window.status()
    window.mode_label.setText('Synthetic signal  /  USB disabled')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--preview',action='store_true',help='offline synthetic waterfall (default)')
    mode.add_argument('--port',help='explicit Linux path to a flashed scanner')
    args=parser.parse_args()
    app=QApplication([sys.argv[0]])
    window=Window(bool(args.port),args.port)
    if not args.port:
        demo(window)
    window.show()
    sys.exit(app.exec_())
