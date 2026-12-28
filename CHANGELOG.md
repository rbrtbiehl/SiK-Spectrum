# v0.3.0 beta • RX3

First public release candidate. Four selectable profiles, a 36-sweep benchmark, binary CRC frames, guarded USB loader re-entry and a Linux viewer with peak and mean waterfalls. The cleaned firmware build matches the hardware-tested image.

- SDCC 4.2.0 HEX SHA-256 `b3ff16709398ec5498ddefea2a94f8a9a4c625208b6858e44d8100ee1761e05c`
- Padded application SHA-256 `51176bfd0199c6d2934614ba6547728d60144af52eaf2f0b98815b09c3c3aa63` over 0x0400–0xF7FF

Beta scope is one tested HM-TRP 915 MHz variant. See docs/HARDWARE.md before installation. The portable viewer's explicit port selection was tested offline. No independent dead-application recovery or RF calibration is claimed.
