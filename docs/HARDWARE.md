# Ground hardware and recovery

## Decide whether to proceed

The test unit reported SiK 1.9 on HM-TRP, loader version 1, board 0x4E and band 0x91. The exposed RF IC was marked Si1000 and the crystal 30 MHz. The CP2102 USB bridge reported 10c4:ea60. Check the actual device and RF switch wiring. The four small holes and the carrier solder joints have no verified recovery pinout here. Do not bridge them.

Use only a spare matching ground radio, with its antenna attached. Stock telemetry firmware can transmit. Disconnect the aircraft unit. A wrong image, interrupted write or failed application can leave the ground unit inaccessible. If you need guaranteed rollback, stop until you have demonstrated recovery independent of application code.

## Before installation

1. Confirm the port, supported board, band, flash layout, loader version and current firmware. Save the local firmware banner and every setting privately. Never share a network ID in a bug report.
2. Use a verified entry method specific to the installed firmware. Some SiK revisions erase the signature page during software entry. Do not assume the scanner command below is safe on stock firmware.
3. At 115200 8N1, check loader sync and ID. With a compatible readback tool, read the application twice independently, 0x0400 through 0xF7FF inclusive. Compare all 62,464 bytes and SHA-256 hashes. Confirm the reset jump and final 3D C2 signature. Save both copies and an address-preserving HEX on separate storage. The application excludes the loader, information page and scratch storage. A flat BIN starts at 0x0400.
4. Verify a normal stock restart with unchanged settings. Retain a known route back into the loader. Stop on any mismatch.

## Application installation contract

An experienced operator must supply a compatible HM-TRP loader client that supports application-only erase and readback. Check the release SHA-256 before use. Never use a full-chip erase, parameter erase or an uploader that silently changes radio settings.

1. Recheck ID and the live application against the backup of the currently installed application. For RX3 upgrades, retain the original stock backup separately. Keep USB power stable.
2. Erase only the application and verify blank. Program addressed records with the signature withheld. Read back the entire region and check gaps against FF.
3. Program 3D C2 at 0xF7FE last. Verify the whole region again. Leave the loader active on any verification failure and investigate before reboot.
4. Restart into Reference at 57600 8N1. Require consecutive valid frames. Verify software loader re-entry, matching ID and readback before relying on it.

## Return from a working scanner

Close the viewer. At 57600 8N1 keep host input silent for 1.2 s. Send three plus signs 60 ms apart with no line ending. Wait up to 3.5 s for a separate OK line between frames. Only then send ASCII `AT&UPDATE` plus a single CR within five seconds. Check sync and 4E 91 at 115200. A loader LED alone is insufficient. The scanner uses a reserved code read to trigger the reset recognized by this loader.

For rollback, use the original unit's verified image with the same application-only procedure. Check the original banner and settings again after reboot. RX3 and RX4 software entry, full readback and scanner reboot passed on the test unit. Restoring stock firmware, chip-level recovery, calibrated RF response and independent emissions testing remain open.

## Faults

A STOP line halts collection. Codes 1–8 denote forbidden register access, readback mismatch, band mismatch, unsupported silicon, chip-ready timeout, invalid bin, RX state error and SPI fault respectively. Close other port owners and verify board compatibility. The command console remains available after STOP if the processor and UART work. A silent device may need independent recovery.
