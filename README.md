# Programmable Wave Engine

An entry for the Jane Street Protocol Emulator competition targeting IHP
130 nm CMOS5L. The Wave Engine executes host-loaded programs from a 128 ×
24-bit store using nine generic pin, timing, flow-control and sampling
instructions. It drives six push-pull outputs, controls two open-drain
pins, and reads three synchronized inputs. Protocols are selected by
loading a program through the host interface.

| Feature | Verified scope at 50 MHz |
| --- | --- |
| UART | 8N1 transmit and receive; framing error capture |
| SPI | Full-duplex controller, modes 0–3, 1 MHz |
| I²C | 100/400 kHz, single-byte read/write, repeated START, clock stretch |
| Manchester | Fixed-length transmit/receive, 1 Mbit/s, symbol checking |
| DShot | Non-inverted 150/300/600 kbit/s frames, host checksum validation |
| PS/2 | Host command and reply after firmware-only switch from I²C, simulated peer |
| CMOS5L physical | 8 × 4 tiles, routed cell area 0.357816 mm², setup/hold slack +5.435/+0.100 ns |

The signed-off layout passed all ten Tiny Tapeout prechecks and strict
transistor-level LVS. Protocol behavior was verified in RTL and
zero-delay gate-level simulation. Fabricated chip interoperability
remains to be measured.

Start with the [architecture, ISA, pin reference and loader guide](docs/info.md).
The [verification and design write-up](docs/verification.md) covers the
physical implementation, verification results, limits and AI-use disclosure.
The [local submission-readiness checklist](docs/submission-readiness.md)
maps the competition requirements to the verified artifacts.

## Reprogram the same pins live

The host runs an I²C write, reloads the same engine without resetting it,
then exchanges a PS/2 Echo command on the same two open-drain pins. The
[annotated trace](docs/ps2-switch.md) shows the bus behavior and the
independent peer tests cover a missing ACK, bad start bit and bad parity.
The [timing-aware compiler](docs/protocol-compiler.md) generates the PS/2
program and reports controlled cycles, peer waits and memory use.

```sh
python tools/replay_submission.py runs/submission-replay
```

This command generates the I²C and PS/2 images, checks the signed-off
example manifest, runs the pin-level RTL suite, renders the switch trace
and saves the compiler's rejection of an impossible cycle deadline.

## Firmware-defined SPI trigger

The [resident firmware replay](docs/resident-programs.md) shows UART and
SPI selected by START address after one initial load.

The [firmware-defined SPI trigger](docs/spi-trigger.md) is a P4 software
demonstration for the same hardware. It compares a live reply against
a reloadable masked predicate and makes the trigger decision on-chip
without changing the SPI edge schedule.

The [DE10-Standard board replay](docs/fpga-demo.md) records the same trigger
decision with an independent internal FPGA peer. It includes raw samples,
an annotated waveform and an offline replay command.

## Signed-off physical candidate

Tag `cmos5l-incremental-store-verified` identifies the signed-off
hardware. The incremental repair reduces routed cell area by 3.46%
relative to the earlier `cmos5l-enabled-map-verified` checkpoint and
closes slew, capacitance and fanout at all three extracted corners.
[PROGRESS.md](PROGRESS.md) records the exact artifact hashes.

## Reproduce the demonstrations

Generate all 18 tested example images and their checksums from the
repository root using Python 3:

```sh
python tools/demo.py runs/competition-demo
```

Each example has `.wave` assembly and `.hex` loadable words, along with
its word count and SHA-256 in `manifest.json`. To generate and replay the
images through the actual host pins with the simulated protocol peers,
install the simulation requirements and run on Linux or WSL:

```sh
python -m pip install -r test/requirements.txt
python tools/demo.py runs/competition-demo --simulate
```

See the [demonstration guide](docs/demonstrations.md) for expected
values and pin connections. The simulator logs and the RTL regression XML
report are written into the example directory.

## Generate a UART program

```sh
python tools/uart_tx.py U uart.wave --clock-hz 50000000 --baud 115200
python tools/assemble.py uart.wave uart.hex
python tools/uart_rx.py 3 uart-rx.wave --clock-hz 50000000 --baud 115200
python tools/assemble.py uart-rx.wave uart-rx.hex
```

The output contains one hex word per line, starting at address zero. See
[the pinout, loader protocol, and instruction encodings](docs/info.md) for
loading and starting the image.

## Generate an SPI controller program

```sh
python tools/spi_controller.py 9635 spi.wave --mode 0 --half-cycles 25
python tools/assemble.py spi.wave spi.hex
```

At 50 MHz, 25 clocks per half-period gives a 1 MHz SPI clock. Modes 0–3
support one to four bytes per chip-select assertion. The program uses the
[existing waveform pins and loader](docs/info.md#spi-controller-example).

## Generate an I²C controller program

```sh
python tools/i2c_controller.py write 0x52 i2c.wave --data 0x96
python tools/assemble.py i2c.wave i2c.hex
python tools/i2c_controller.py repeated-read 0x52 i2c-rx.wave --frequency 400000
python tools/assemble.py i2c-rx.wave i2c-rx.hex
```

The program uses two open-drain bidirectional pins and supports clock
stretching, target ACK/NACK, repeated START, and byte reads and writes.
See the [I²C pinout and result words](docs/info.md#i2c-controller-example).

## Generate a Manchester communication program

```sh
python tools/manchester.py tx 96a5 manchester-tx.wave
python tools/assemble.py manchester-tx.wave manchester-tx.hex
python tools/manchester.py rx 2 manchester-rx.wave
python tools/assemble.py manchester-rx.wave manchester-rx.hex
```

The programs transmit or receive one to six bytes at 1 Mbit/s by default,
using WAVE0 and WAVE_IN. The receiver samples a fixed-length frame at
the configured clock rate. See the [frame and result format](docs/info.md#manchester-communication-example).

## Generate a DShot program

```sh
python tools/dshot.py tx 0x5a3 dshot-tx.wave --rate 600
python tools/assemble.py dshot-tx.wave dshot-tx.hex
python tools/dshot.py rx dshot-rx.wave --rate 600
python tools/assemble.py dshot-rx.wave dshot-rx.hex
```

Generate or capture a non-inverted 16-bit DShot frame at 150, 300 or
600 kbit/s using WAVE0 and WAVE_IN. The host calculates or validates the
checksum. See [DShot framing and result words](docs/info.md#dshot-example).

## Simulate

Run on Linux or WSL with Python, GNU Make, and Icarus Verilog installed.

```sh
python -m pip install -r test/requirements.txt
cd test
make
python -m cocotb_tools.check_results results.xml
```

The tests drive the Tiny Tapeout pins, read the program back, and compare all TX
edges for two different UART programs loaded without resetting between them.
The suite also checks back-to-back receive frames, framing errors, all
four SPI modes, I²C ACK/NACK and clock stretching, Manchester symbols, DShot
frames and checksums, malformed loader
transfers, writes during execution, and reset.
The randomized regression loads four seeded programs through the host pins,
checks all instruction types against an independent timing-and-output model,
and verifies that malformed writes leave a random sentinel intact.
The waveform is written to `test/tb.fst`.

## Formal verification

From the repository root with Yosys available, run:

```sh
python test/formal/prove.py --output runs/formal-verification/proofs
```

The proof uses Yosys SAT temporal induction, with reset assumed at the
first clock and arbitrary host and input signals thereafter. The engine
properties cover instruction execution, exact delay decrement, branch
targets, reset, STOP, open-drain release, and memory writes at a symbolic
address (all 128 words). The loader properties cover synchronization,
frame count and shift behavior, reset, and MISO gating. The induction
checks are unbounded digital safety properties. Pin-level simulation
checks complete transactions and timed waveforms. The proofs model
synchronous digital behavior and do not measure electrical timing or
metastability.

The runner inserts the assertions into temporary copies of the source.
It leaves the synthesizable RTL intact. Proof logs and counterexamples
are written to the specified output directory. The verified tool version
is Yosys 0.71 in LibreLane 3.1.0rc1.

## Harden for Tiny Tapeout

The included GDS, precheck, and gate-level workflows use the `ttihp27a` shuttle
actions. The GDS workflow selects `ihp-sg13cmos5l`. The design is configured for
an 8 × 4 tile slot and a 20 ns clock period.

For local hardening, run these commands from the repository root on Linux or WSL
with a running Docker engine and a Python 3.11 virtual environment. LibreLane
3.1.0rc1 matches the version selected by the shuttle action.

```sh
git clone https://github.com/TinyTapeout/tt-support-tools.git tt
git -C tt checkout a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd
python -m pip install -r tt/requirements.txt
python -m pip install librelane==3.1.0rc1
export PDK=ihp-sg13cmos5l
export PDK_ROOT="$HOME/.cache/janestreet/pdk"
mkdir -p "$PDK_ROOT"
python tt/tt_tool.py --pdk "$PDK" --create-user-config
python tt/tt_tool.py --pdk "$PDK" --harden
```

The generated layouts, netlists, and reports are under `runs/wokwi/`.
