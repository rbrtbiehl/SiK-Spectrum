# RX4 radio and desktop guide

**v0.4.0-beta was tested on one YRRC 915 MHz ground unit.** RX4 preserves the four profiles, 57600 8N1 and the guarded USB loader command. The first build stopped with STOP,6. Explicit initialization of the endpoints fixed this. The corrected build passed application readback, USB loader re-entry and reboot. RF calibration and dead-application recovery remain unverified. No ESP32 or screen wiring is required.

![RX4 synthetic preview](rx4.png)

## Try it

Use `python3 live.py --preview` for an offline demonstration. Try Trail, Learn floor, Peak hold and Auto scale. With an already flashed matching scanner, use `python3 live.py --port /dev/ttyUSB0` with your own path. The viewer also reads RX2 text and RX3 frames. Range control is enabled only after consecutive RX4 frames. The prior RX3 app cannot read RX4 frames.

- **Set range** uses inclusive endpoints on the 902–928 MHz grid at 0.25 MHz increments. Both endpoints may be identical for single-frequency monitoring. Try 915.00 through 920.00 for 21 bins. Frequencies outside that span are unobserved. Watch the footer for the confirmed bounds. Full restores 105 bins. A range change clears history and the learned floor. Reboot restores full range in Reference.
- **Benchmark** runs all four profiles on the selected span. Range changes are blocked during the run. The CSV includes the span. Very short windows can deliver multiple frames in one USB read, which invalidates a host-timed run. Use a wider span if this occurs. The live rate is averaged over up to eight contiguous intervals.
- **Busy ≥** sets the displayed peak threshold. Each turquoise bar below the spectrum shows the fraction of valid samples in that column meeting the threshold over the visible history. Missing bins are excluded. Hover for a percentage. This is sampled occupancy, not transmitter duty cycle.
- **Learn floor** takes the median of observed mean RSSI per bin over the visible history. Learn during a quiet interval. The display subtracts that fixed value from both traces, clamps at zero and changes the default threshold from 50 to 15. Disable to restore raw readings. CSV always retains raw values and absolute bin indices.
- **Trail** decays previous peaks by the selected number of raw units per sweep, over the visible window. Peak hold preserves the maximum since Clear. Auto scale follows the history. Disable it to lock the scale for comparisons.

## RX4 wire changes

The stream starts each frame with ASCII RX4!, then one byte each for profile and benchmark countdown, a little-endian 16-bit sequence, and one byte each for first and last bin indices. Data follows in ascending order. Reference and Survey use mean and peak bytes. Fast and Sprint use one sample per bin and omit the redundant peak byte. The trailing little-endian CRC-16/CCITT-FALSE covers everything between magic and CRC. Total length is 12 + count × bytes per bin. Full-band lengths are 222 and 117 bytes. A 21-bin Fast frame is 33 bytes.

Use the same guarded escape as RX3. AT4 followed by two three-digit decimal bin indices and a single CR sets the range, e.g. `AT4052072` for bins 52–72. A frame with the new bounds confirms acceptance. Reversed, incomplete and out-of-grid ranges are ignored. During a benchmark the bounds stay fixed. Only the scanner application changes. No parameters are written.

## Ground measurements

| Span | Reference | Survey | Fast | Sprint |
|---|---:|---:|---:|---:|
| 902–928 MHz | 1.13 | 4.24 | 9.22 | 11.43 |
| 910–920 MHz | 2.89 | 10.71 | 22.90 | 28.18 |
| 912.5–917.5 MHz | 5.62 | 20.46 | 42.67 | 51.93 |
| 914.5–915.5 MHz | 22.71 | 75.17 | 138.37 | 160.38 |
| 915 MHz only | 94.74 | 226.01 | 312.28 | 333.42 |

Sweeps/s or single-bin readings/s. Three runs per span, 24 timed USB intervals per mode, 540 CRC-checked frames. Corrected HEX SHA-256 `38f30ad953bf216cd995f92c92d9aa7eecbe3daee491440cdca66812c47c0d17`. The initial build with hash starting e247bd2f must not be used.

## Crossfire off/on trial

We recorded six sequential 12-second windows, one with the transmitter off and one with it on for each configuration. All 1,182 sweeps had consecutive sequence numbers within their windows. The highest raw reading with the transmitter off was 81. We counted each on-sweep once if any bin exceeded 81. For the last column we considered only bins in 905–915 MHz and excluded the first timing anchor.

| Scan | On sweeps | Above 81 anywhere scanned | Above 81 in 905–915 MHz, sweeps/s |
|---|---:|---:|---:|
| Full Fast | 112 | 67 | 4.49 |
| Full Sprint | 139 | 84 | 5.47 |
| 905–915 MHz Sprint | 340 | 175 | 14.47 |

Narrow Sprint yielded 2.65 times as many strong observations per second inside that span as full Sprint. Full Sprint recorded 17 strong sweeps with every above-threshold bin outside the span. Conditions may vary between recordings. The threshold belongs to this trial. Measure your own quiet baseline before comparing setups.

The full-band median mean reading was 40–41 raw in RX4 benchmarks and 30–31 in earlier RX3 runs. Time and USB connections differed. We cannot infer a sensitivity improvement from these values. ELRS, absolute RF calibration and independent emissions measurements remain open.

## Verification

Build and test as in the README. The native suite checks four profiles on full, one-bin and partial spans, including the synthesizer band crossover. The decoder tests all 5,565 ranges with single and paired samples. The s51 run compares SPI and UART bytes and exercises guarded mode changes, 0, 71–73 and 104 endpoints, and loader entry from scanning and STOP. Synthetic timing is not a hardware benchmark.

Before deployment, keep the verified RX3 fallback and the unit's private original backup. Use a separately approved application-only operation. First check RX4 identity, readback, Reference frames, loader re-entry, ID and reboot. Then benchmark full span and 915–920 MHz, compare stable signals with RX3 and check for unintended emissions. Do not use old single-session writers.
