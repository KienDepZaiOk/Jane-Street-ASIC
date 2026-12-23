# Reproducible protocol demonstrations

Run `python tools/demo.py runs/competition-demo` from the repository
root. The script uses the same generators and assembler as the tested
protocol programs. Every `.hex` file has one 24-bit word on each line.
Load from address zero using the [host protocol](info.md#host-protocol),
then START at zero and observe RUNNING. The programs share one memory;
load the next image after execution finishes. Reset and reload when
selecting the chip again.

Run with `--simulate` under the Linux/WSL simulation environment from
the README. This replays the generated images directly through the
host pins of the RTL, verifies equality to the expected program words,
and checks all eight tests against independent peer models and edge
expectations. A logic analyzer or simulator can inspect the signals.

| Image | Setup and expected behavior |
| --- | --- |
| `uart-tx-115200` | WAVE0 emits 8N1 bytes `55 00` at 115,200 baud. |
| `uart-tx-57600` | WAVE0 emits `a6 ff` at 57,600 baud. |
| `uart-rx` | WAVE_IN receives `96 00 f1` at 115,200 baud; the test uses a bad stop bit on the third frame. Read 125–127. |
| `spi-mode0` through `spi-mode3` | Active-low select on WAVE0, SCK on WAVE1, MOSI on WAVE2, target MISO on WAVE_IN. Transfer `96 35`, return `ca 73` at 1 MHz. Read 126–127. |
| `i2c-write` | SDA/SCL on uio[0]/uio[1], 100 kHz, address `0x52`, data `0x96`; target ACK or address NACK. Read 125–126. |
| `i2c-read` | 400 kHz, address `0x52`, target byte `0x3c`, controller NACK. Read 126–127. |
| `i2c-repeated-read` | 400 kHz, address `0x52`, repeated START and 20-clock SCL stretch, target byte `0xa7`. Read 125–127. |
| `manchester-tx` | WAVE0 emits a low-high start symbol and `96 a5`, 1 Mbit/s. |
| `manchester-rx` | WAVE_IN receives the same frame. Read 124–127 for symbol validation. |
| `dshot-tx-150`, `dshot-rx-150` | Non-inverted frame with value 0 and request bit 0. |
| `dshot-tx-300`, `dshot-rx-300` | Value 2047 and request bit 1. |
| `dshot-tx-600`, `dshot-rx-600` | Value `0x5a3`, request bit 1; the receiver test also corrupts one checksum bit. |

I²C requires pull-ups and an open-drain target on its bus pins. Clear
its result words before repeated runs, using the host writes described
in the reference. DShot examples use a simulated digital peer and read
addresses 126–127 on reception. The test harness provides the external
signals for receive cases; hardware interoperability remains untested.

The manifest records SHA-256 for both source and hex files and the word
count. Run the generator again in a different directory to reproduce
the same image bytes and manifest. The optional replay creates
`rtl.log` and `rtl-results.xml`; these simulator reports contain run
timestamps and therefore vary between runs.
