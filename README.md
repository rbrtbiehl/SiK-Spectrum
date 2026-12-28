# SiK-Spectrum

**v0.3.0 beta · RX3** — turn a compatible 915 MHz USB telemetry ground radio into a swept RSSI receiver. A Linux desktop viewer plots the current spectrum, peak hold and waterfall. Run it offline first.

![Desktop demo with synthetic input](docs/viewer.png)

## Try the viewer

On Debian or Ubuntu with Python 3.10 or later, run these commands from the extracted source directory.

```sh
sudo apt install python3 python3-pyqt5 psmisc
python3 live.py --preview
```

The preview is a static synthetic example. It opens no serial device. For an **already flashed** scanner, close other serial apps, identify the port by unplugging and reconnecting only the intended unit, then substitute that path below. A stable link under /dev/serial/by-id also works when it resolves to the correct USB serial port.

```sh
python3 live.py --port /dev/ttyUSB0
```

Use your normal user account with serial access. If necessary, ask your system administrator about the dialout group and sign in again. The bridge ID alone cannot distinguish radios. The viewer checks the CP210x ID and requires two consecutive valid scanner frames before enabling controls. It does not flash firmware.

## Hardware scope

One YRRC USB ground unit with Si1000, CP2102, 915 MHz marking, HM-TRP board 0x4E and band 0x91 was tested. Other clones, bands, air units and 2.4 GHz hardware are unsupported. The scanner replaces the ground telemetry application. It cannot operate a telemetry link. Keep the separate air unit stock and disconnected.

**Read [hardware, installation and recovery](docs/HARDWARE.md) before any write.** Independent recovery from a dead application has not been demonstrated. The beta provides the scanner application and build instructions. Flashing requires a separately reviewed compatible loader client. No automatic installer or generic recovery image is included.

## Measured performance

Each 902–928 MHz sweep covers 105 centers, spaced 250 kHz apart. These are sequential, uncalibrated raw readings. Neighboring filters overlap. A sweeping receiver can miss short transmissions and cannot identify a protocol from signal strength alone.

| Profile | Settling delay | Samples/bin | ms/sweep | Sweeps/s |
|---|---:|---:|---:|---:|
| Reference | 4 ms | 8 | 881.35 | 1.135 |
| Survey | 1 ms | 2 | 235.23 | 4.251 |
| Fast | 500 µs | 1 | 128.01 | 7.812 |
| Sprint | 300 µs | 1 | 107.04 | 9.342 |

Three benchmark runs on one ground unit yielded 24 timed intervals per profile. Timing includes USB reporting. All 108 frames passed sequence and CRC checks. Short settle settings still need controlled sensitivity testing.

![Crossfire off and on, recorded in separate Fast and Sprint windows](docs/comparison.png)

In separate roughly 20-second captures with a Crossfire transmitter on, 114 of 158 Fast sweeps and 143 of 188 Sprint sweeps exceeded the strongest reading of the preceding off captures (80 raw). This demonstrates intermittent activity. These counts cannot establish the actual number, order or frequency of radio hops.

## Using the display

Choose a profile and click **Apply**. The status shows the mode reported by the scanner. **Benchmark** cycles through four profiles and restores the previous selection. Settings are volatile. The power-up default is Reference.

Cyan shows the mean and orange the peak. Peak hold retains maxima until Clear. Single-sample modes give identical mean and peak. Hover for readings. The newest waterfall row is at the top. Min and Max affect rendering only. Freeze keeps acquisition running. Save CSV writes the visible history under ~/SiK-Spectrum-sessions. Blank cells indicate missing samples. Reconnect clears the history.

## Build and verify

```sh
sudo apt install gcc sdcc sdcc-libraries sdcc-ucsim
python3 -B -m unittest discover
python3 -B build.py
python3 -B simulate.py
```

Use SDCC 4.2.0 and s51 on PATH for the reference build. The tests include a virtual serial link and a native RF register model. The simulator executes linked 8051 instructions with synthetic peripherals. None of these commands opens physical hardware. See [wire protocol](docs/PROTOCOL.md) and [release notes](CHANGELOG.md).

## Licensing

The original firmware is MIT and the desktop is GPL-3.0-only. See [LICENSE](LICENSE) and [third-party notices](THIRD_PARTY.md).
