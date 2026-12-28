# SPDX-License-Identifier: MIT
"""Run the unmodified scanner.ihx in uCsim s51, with synthetic SPI and UART.

A generic C52 executes the linked 8051 code. After each SPI1DAT or SBUF0
write we check the emitted byte and supply peripheral completion flags via
the simulator console. No ports or hardware. Timing and RF are not modeled.
"""
import binascii
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from build import audit, check, dest, require

# Independent expected register trace. Numeric addresses per AN440.
PROFILE = [
    (5, 0), (6, 0), (8, 0), (0x30, 0), (11, 0x15), (12, 0x12), (9, 0xcc),
    (0x71, 2), (0x1c, 0x83), (0x1d, 4), (0x1f, 3), (0x20, 0x5e),
    (0x21, 1), (0x22, 0x5d), (0x23, 0x86), (0x24, 2), (0x25, 0xbb),
    (0x73, 0), (0x74, 0), (0x79, 0), (0x7a, 0)
]


def trace(mode=0, left=0, seq=0, first=0, last=104):
    def read(reg, value):
        yield 'spi', reg, 0
        yield 'spi', 0, value

    def write(reg, value):
        yield 'spi', reg + 128, 0
        yield 'spi', value, 0
        if (reg, value) != (7, 0x81):
            yield from read(reg, value)

    def rx():
        for pair in ((2, 0x21), (7, 5), (8, 0)):
            yield from read(*pair)

    if not seq:
        for pair in ((1, 7), (0, 8), (3, 0), (4, 2)):
            yield from read(*pair)
        yield from write(7, 0x81)
        yield from read(4, 2)
        yield from write(7, 1)
        for pair in PROFILE:
            yield from write(*pair)
    payload = bytearray([mode,left,seq,0,first,last])
    for i in range(first,last+1):
        block, khz = divmod(902000 + 250 * i, 20000)
        carrier = khz * 64000 // 20000
        for pair in ((7, 1), (0x75, 0x60 | (block - 24)), (0x76, carrier >> 8),
                     (0x77, carrier & 255), (7, 5)):
            yield from write(*pair)
        yield from rx()
        samples = [(i * 73 + 191 * j) % 256 for j in range((8,2,1,1)[mode])]
        for sample in samples:
            yield from read(0x26, sample)
        yield from rx()
        yield from write(7, 1)
        payload.append(sum(samples)//len(samples))
        if mode<2: payload.append(max(samples))
    for byte in b'RX4!' + payload + binascii.crc_hqx(payload,65535).to_bytes(2,'little'):
        yield 'uart', byte, 0


def unique(listing, pattern):
    matches = re.findall(pattern, listing, flags=re.M)
    require(len(matches) == 1, f'Unexpected SDCC listing for {pattern}')
    return int(matches[0], 16)


def execute(exe, out, commands):
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / 'simulate.cmd'
        script.write_text('\n'.join(commands) + '\n')
        proc = subprocess.run([exe, '-X', '24.5M', '-t', 'C52', '-b', '-q',
                               '-c', '-', '-C', str(script)], cwd=out.parent,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=25, check=True)
    log = proc.stdout.decode('ascii', errors='replace')
    return log


def recovery(exe, out, listing, uart, spi, active, choice=None):
    # Force STOP,3 before RF startup. Drive the actual poll loop and reset code.
    def symbol(name):
        return unique(listing, rf'^ +([\dA-F]{{6}}) +\d+ _{name}:$')
    service, pending = symbol('console'), symbol('pending')
    received = unique(listing, r'^ +([\dA-F]{6}) E5 99 .*\bmov\s+a,_SBUF0$') + 2
    after = symbol('enter_loader') + 5  # MOV DPTR,#FC00 / CLR A / MOVC A,@A+DPTR
    commands = ['file "scanner.ihx"', 'set mem sfr 0xc4 0x91' if active else 'set mem sfr 0xc4 0x86',
                'set mem sfr 0x80 0x7f',
                'break sfr w 0x8f', 'break sfr w 0xb7']
    for addr in (spi, uart, service, received, after):
        commands.append(f'break {addr}')
    expected = []

    def until(addr):
        commands.append('run' if expected else 'run 0x400')
        expected.append(addr)

    def tx(data):
        for _ in data:
            until(uart)
            commands.extend(['expression /0 0xabcd0000+sfr[0xe0]', 'set mem sfr 0x98 0x12'])

    def inject(byte):
        commands.append('set mem sfr 0x98 0x11')
        until(received)
        # Supply the simulated SBUF read result before the next instruction.
        commands.append(f'set mem sfr 0xe0 {byte}')

    def idle(n):
        for _ in range(n):
            commands.append('set mem sfr 0xc8 0x84')
            until(service)

    if active:
        # Advance virtual time during startup, then inject the escape during
        # the first RX settling interval. Require the full row before OK.
        clock = symbol('overflowed')
        def advance(n):
            commands.append(f'break {clock}')
            for _ in range(n):
                until(clock)
                commands.append('set mem sfr 0xc8 0x84')
            commands.append(f'clear {clock}')
        advance(33)
        rx_started = False
        for kind, byte, reply in trace():
            if kind == 'uart':
                tx(bytes([byte]))

            else:
                until(spi)
                commands.extend([f'set mem sfr 0x86 {reply}', 'set mem sfr 0xb0 0x81'])
                if reply == 5 and not rx_started:
                    rx_started = True
                    commands.append(f'break {pending}')
                    for _ in range(3):
                        until(pending)
                        inject(43)
                    commands.append(f'clear {pending}')
                    advance(33)
        until(service)
        prefix = bytes(b for kind,b,_ in trace() if kind=='uart')
    else:
        prefix = b'STOP,3\r\n'
        tx(prefix)
        until(service)
        idle(33)
        for _ in range(3):
            inject(43)
            until(service)
        idle(32)
        commands.append('set mem sfr 0xc8 0x84')
    tx(b'OK\r\n')
    commands.append(f'break {pending}')
    command = (b'AT&UPDATE\r' if choice is None else
               b'AT4%03d%03d\r'%choice if isinstance(choice,tuple) else b'AT3%d\r'%choice)
    for byte in command:
        until(pending)
        inject(byte)
    prefix += b'OK\r\n'
    if choice is None:
        until(after)
        commands.append('expression /0 0xcafe0000+(sfr[0x83]<<8)+sfr[0x82]')
    else:
        commands.append(f'clear {pending}')
        second=list(trace(0,0,1,*choice) if isinstance(choice,tuple) else trace(choice%4,9 if choice==4 else 0,1))
        for kind,byte,reply in second:
            if kind=='uart':
                tx(bytes([byte]))
                prefix+=bytes([byte])
            else:
                until(spi)
                commands.extend(['expression /0 0xdead0000+sfr[0xe0]',
                                 f'set mem sfr 0x86 {reply}', 'set mem sfr 0xb0 0x81'])
        until(service)
    commands.append('quit')
    log = execute(exe, out, commands)
    stops = [int(v, 16) for v in re.findall(r'^Stop at 0x([a-fA-F0-9]+):', log, re.M)]
    require(stops == expected, f'Unexpected recovery trace {stops[-25:]}')
    reply = bytes(int(v, 16) for v in re.findall(r'^0xabcd00([0-9a-f]{2})$', log, re.M))
    if choice is not None:
        bus=bytes(int(v,16) for v in re.findall(r'^0xdead00([0-9a-f]{2})$',log,re.M))
        require(bus==bytes(b for k,b,_ in second if k=='spi'),'Profile SPI mismatch')
        require(reply==prefix,'Profile wire format mismatch')
        print(f'8051 guarded {command!r} passed, exact SPI trace and CRC frame')
        return
    require(reply == prefix and '\n0xcafefc00\n' in log,
            f'Unexpected recovery response or address {reply!r}')
    print(f'8051 simulated {prefix[:4]!r} → guarded +++ → OK → AT&UPDATE → MOVC at 0xFC00 passed.')


def run():
    exe = shutil.which('s51')
    require(exe is not None, 'Install sdcc-ucsim')
    out = dest / 'scanner' / 'scanner.ihx'
    check(out)
    audit(out)
    listing = out.with_suffix('.rst').read_text()

    # Match exactly one 8051 MOV direct,A per data register. Stop just after it.
    spi = unique(listing, r'^ +([\dA-F]{6}) F5 86 .*\bmov\s+_SPI1DAT,a$') + 2
    uart = unique(listing, r'^ +([\dA-F]{6}) F5 99 .*\bmov\s+_SBUF0,a$') + 2
    sweep = unique(listing, r'^ +([\dA-F]{6}) +\d+ _scan_sweep:$')
    halt = unique(listing, r'^ +([\dA-F]{6}) +\d+ _stop:$')
    # 0xC4 holds band code, P0.7 is simulated active-low chip-ready.
    # Trap any byte write to PSCTL or FLKEY. Bit 0xB7 is unrelated (SPIF1).
    commands = ['file "scanner.ihx"', 'set mem sfr 0xc4 0x91', 'set mem sfr 0x80 0x7f',
                f'break {spi}', f'break {uart}', f'break {halt}', f'break {sweep} 2',
                'break sfr w 0x8f', 'break sfr w 0xb7', 'run 0x400']
    # Snapshot processor configuration at the first SPI transfer. 0xD5
    # reserves manual NSS, 0x85 selects the SPI divisor and 0x98 enables polled RX.
    initial = {0xd5: 0x78, 0x85: 1, 0x98: 0x10, 0x8e: 8, 0x8d: 0x2b, 0xa8: 0}
    for addr in initial:
        commands.append(f'expression /0 0xbeef0000+sfr[{addr}]')
    expected = list(trace())
    for kind, _, reply in expected:
        commands.append('expression /0 0xa1000000+(sfr[0x90]<<8)+sfr[0xe0]')
        if kind == 'spi':
            commands.extend([f'set mem sfr 0x86 {reply}', 'set mem sfr 0xb0 0x81'])
        else:
            commands.append('set mem sfr 0x98 0x12')
        commands.append('run')
    commands.extend(['state', 'quit'])
    log = execute(exe, out, commands)
    values = re.findall(r'^0xbeef00([0-9a-f]{2})$', log, re.M)
    require([int(s, 16) for s in values] == list(initial.values()),
            f'Unexpected simulated startup SFRs {values}')
    stops = [int(v, 16) for v in re.findall(r'^Stop at 0x([a-fA-F0-9]+):', log, re.M)]
    captured = re.findall(r'^0xa100([0-9a-f]{2})([0-9a-f]{2})$', log, re.M)
    for i, (kind, byte, _) in enumerate(expected):
        require(i < len(stops) and i < len(captured), f'Incomplete trace at byte {i}')
        require(stops[i] == (spi if kind == 'spi' else uart),
                f'Unexpected stop at {stops[i]:#x} for {kind} byte {i}')
        port, actual = (int(v, 16) for v in captured[i])
        require(bool(port & 0x10) == (kind == 'uart'), f'Wrong NSS at byte {i}')
        require(actual == byte, f'{kind} byte {i} got {actual:#x}, expected {byte:#x}')
    require(len(captured) == len(expected) and stops[len(expected):] == [sweep],
            'Did not arrive at the next sweep cleanly')
    high = unique(log, r'^Max value of stack pointer= 0x([0-9a-fA-F]+),')
    first = unique(out.with_suffix('.mem').read_text(), r'^Stack starts at: 0x([0-9a-fA-F]+)')
    require(first <= high < first + 64, 'Simulated stack outside reservation')
    count = sum(k == 'spi' for k, _, _ in expected)
    print(f'8051 simulation passed 105 bins, {count} SPI bytes and {len(expected)-count} UART bytes.')
    print(f'Peak stack occupancy in this simulated path was {high-first+1}/64 bytes.')
    for active in (False, True):
        recovery(exe, out, listing, uart, spi, active)
    for choice in [0,1,2,3,4,(0,0),(71,73),(104,104)]:
        recovery(exe, out, listing, uart, spi, True, choice)


if __name__ == '__main__':
    run()
