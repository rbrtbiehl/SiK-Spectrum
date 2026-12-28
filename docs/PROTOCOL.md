# RX4 and RX3 serial interface

See [RX4 framing and range commands](RX4.md#rx4-wire-changes) for variable-length packets. Both versions share the serial settings, profile commands and timing procedure below.

## RX3 fixed-length frames

57600 baud, 8N1, no hardware flow control. All multi-byte fields are little-endian. The RX3 frame is 220 bytes.

| Offset | Bytes | Contents |
|---|---:|---|
| 0 | 4 | ASCII RX3! |
| 4 | 1 | Profile 0 Reference, 1 Survey, 2 Fast, 3 Sprint |
| 5 | 1 | Normal 0 or benchmark countdown 9 through 1 per profile |
| 6 | 2 | Sweep counter, modulo 65536 |
| 8 | 210 | 105 unsigned mean/peak pairs in ascending frequency order |
| 218 | 2 | CRC-16/CCITT-FALSE over bytes 4 through 217, initial FFFF |

Center kHz = 902000 + 250 × index. Resynchronize on magic and a valid CRC. Do not split binary data at newlines. The receiver samples only one frequency at a time. RX2 ASCII frames are view-only. capture.py is a legacy RX2 stdin converter.

## Shared commands

Use the guarded escape in [hardware notes](HARDWARE.md) before each ASCII command. Follow OK with exactly one request and a single carriage return. AT30 through AT33 select profiles, AT34 starts a 36-sweep benchmark. The next frame confirms the selection. The first frame of each profile anchors timing and eight intervals follow. Timing uses host receipt timestamps. Drop incomplete runs. The USB command interface has no authentication. Do not expose it to untrusted inputs.
