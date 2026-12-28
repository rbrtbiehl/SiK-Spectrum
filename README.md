# SiK-Spectrum

**v0.4.0-beta · RX4** turns a spare 915 MHz SiK USB ground radio into a receive-only spectrum scanner. The radio steps through frequencies and reports signal strength over USB. A Linux desktop app plots the latest sweep, holds peaks and draws a waterfall so you can see where brief signals appear over time.

Use it to survey the band at an FPV field, compare a transmitter off and on, or revisit a busy slice more often. It measures one frequency at a time. It cannot decode packets, identify a transmitter, reconstruct a hop sequence or guarantee that a channel is clear. Readings are raw RSSI units without dBm calibration.

**Flashing replaces ground telemetry.** Keep the air module stock and disconnected. You can try the desktop without any radio.

![RX4 Linux viewer showing a synthetic spectrum and waterfall](docs/rx4.png)

## Choose a download

Get the [v0.4.0-beta release](https://github.com/rbrtbiehl/SiK-Spectrum/releases/tag/v0.4.0-beta). Check the downloaded files against `SHA256SUMS`.

- **Source ZIP** includes the desktop app, firmware source and tests. Extract it first.
- **HM-TRP-915 ZIP** contains the tested RX4 application image and notices for experienced operators. Read the [backup and recovery guide](docs/HARDWARE.md) before deciding to install. There is no bundled flasher.
- **Upgrading from RX3?** Update the desktop first. It reads RX3 and RX4 and displays legacy RX2 data. The RX3 viewer cannot read RX4. Keep the [RX3 release](https://github.com/rbrtbiehl/SiK-Spectrum/releases/tag/v0.3.0-beta) and your own stock backup.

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

## Choosing a scan speed

Start with **Sprint** across 902–928 MHz to search for bursts. Once you find activity, set a smaller range to revisit it more often. For example, 912.5–917.5 MHz gives about 52 sweeps/s. Both endpoints are included. Anything outside the selected range disappears from the scan. Use **Full** to search again.

The same ground radio measured the following full-band rates over USB. RX4 sends one byte per bin in Fast and Sprint because a single sample already gives both mean and peak.

| Profile | Settle | Samples/bin | RX3 sweeps/s | RX4 sweeps/s |
|---|---:|---:|---:|---:|
| Reference | 4 ms | 8 | 1.135 | 1.134 |
| Survey | 1 ms | 2 | 4.251 | 4.244 |
| Fast | 500 µs | 1 | 7.812 | 9.224 |
| Sprint | 300 µs | 1 | 9.342 | 11.429 |

Fast gained 18% and Sprint gained 22%. The other rates barely changed. A full sweep visits 105 centers spaced 250 kHz apart. Adjacent filters overlap, so this spacing does not establish frequency resolution. Shorter settling times may change readings. Sensitivity has not been compared with a controlled source.

## What we saw with Crossfire

![Separate Crossfire off and on captures in Fast, Sprint and narrow Sprint](docs/comparison.png)

In the same 905–915 MHz window, narrow Sprint observed strong signals in **14.47 sweeps/s** versus **5.47** when scanning the full band. Full Sprint also caught 17 strong sweeps entirely outside that window. These are separate recordings of signal strength. Multiple sweeps may see the same burst, and other bursts can fall between visits. **ELRS remains untested.**

See the [RX4 controls, measurements and test method](docs/RX4.md) for all five spans, threshold selection and verification limits.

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
