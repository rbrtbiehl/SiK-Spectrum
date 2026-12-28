# SPDX-License-Identifier: MIT
"""Build the receive-only scanner in build/scanner. No serial access."""
import hashlib
from pathlib import Path
import re
import subprocess as sp

root = Path(__file__).resolve().parent
dest = root / 'build'



def require(valid, message):
    if not valid:
        raise ValueError(message)


def check(path):
    image = {}
    lines = path.read_text(encoding='ascii').splitlines()
    require(lines and lines[-1] == ':00000001FF', 'Missing final HEX EOF')
    for line in lines[:-1]:
        require(re.fullmatch(r':(?:[a-fA-F0-9]{2}){6,260}', line), 'Malformed data record')
        rec = bytes.fromhex(line[1:])
        require(sum(rec) % 256 == 0 and len(rec) == rec[0] + 5, 'Bad checksum or length')
        require(rec[3] == 0, 'Unexpected record type')
        start = int.from_bytes(rec[1:3], 'big')
        for addr, byte in enumerate(rec[4:-1], start):
            require(0x400 <= addr < 0xf800 and addr not in image, f'Bad address {addr:#x}')
            image[addr] = byte
    require(all(i in image for i in range(0x400, 0x403)) and image[0x400] == 2, 'No LJMP')
    entry = image[0x401] * 256 + image[0x402]
    require(0x403 <= entry < 0xf7fe and entry in image, 'Invalid reset target')
    require((image.get(0xf7fe), image.get(0xf7ff)) == (0x3d, 0xc2), 'Bad signature')
    print(f'{path.relative_to(root) if path.is_relative_to(root) else path.name} '
          f'{len(image)} populated bytes, reset to {entry:#06x}, signature OK.')
    print('HEX SHA-256', hashlib.sha256(path.read_bytes()).hexdigest())


def audit(out):
    symbols = out.with_suffix('.map').read_text()
    # No initialized XDATA via the generic 8051 P2 page register.
    require(re.search(r'^C:\s+0+\s+l_XINIT\s*$', symbols, re.M),
            'Si1000 startup must not use generic paged XINIT')
    forbidden = ('_radio_transmit', '_tdm_', '_param_', '_flash_', '_at_input',
                 '_Receiver_ISR', '_serial_interrupt', '_radio_write_transmit_fifo')
    require(not any(s in symbols for s in forbidden), 'Unexpected linked SiK module')
    asm = out.with_suffix('.asm').read_text()
    for name in ('_measure', '_scan_sweep', '_permitted', '_check_rx', '_main'):
        require(f'\n{name}:' in asm, f'Missing scanner function {name}')
    # Ignore SFR declarations in the chip header. Audit compiled instructions.
    insn = '\n'.join(line.split(';')[0] for line in asm.splitlines()
                      if line.startswith('\t') and not line.lstrip().startswith('.'))
    require(not re.search(r'_(?:FLKEY|PSCTL|SBUF0_RX|EX0|REN0)\b|\bsetb\s+_EA\b', insn),
            'Unexpected flash, radio interrupt or UART input access')
    require(len(re.findall(r'\bmov\s+_SPI1DAT,', insn)) == 1, 'Expected one SPI write site')
    require(re.search(r'\bmov\s+_SCON0,#0x10\b', insn), 'Expected polled UART input')
    require(len(re.findall(r'mov\s+dptr,#0xfc00\s+clr\s+a\s+movc\s+a,@a\+dptr', insn)) == 1,
            'Missing SiK 1.9 loader reset read')
    print('Scanner assembly and map checks passed. ')


def build():
    d = dest / 'scanner'
    require(not dest.is_symlink() and not d.is_symlink(), 'Unexpected build symlink')
    d.mkdir(parents=True, exist_ok=True)
    sp.run(['sdcc', '-mmcs51', '--model-large', '--std-sdcc99', '--Werror',
            '--opt-code-speed', '--iram-size', '256', '--xram-size', '4096',
            '--code-loc', '0x400', '--code-size', '0xf400', '--stack-size', '64',
            '../../scanner.c'], cwd=d, check=True)
    out = d / 'scanner.ihx'
    audit(out)
    check(out)


if __name__ == '__main__':
    build()
