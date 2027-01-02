# Switch between two resident protocol programs

Load a single sparse image once. Then send one 40-bit host START frame
whose address selects the UART transmitter or the SPI trigger. The two
programs execute in turn on the same engine. The image stays resident
across launches. Each program halts before the next START.

![Measured alternating UART and SPI pin traces](resident-programs.svg)

The default example sends UART byte `0xA6` at 1 Mbit/s and SPI command
`0x52` in mode 0 at 1 MHz. The SPI trigger compares the live response
against predicate `0x48` with mask `0xff`. The launcher can choose both
bytes, the expected reply, mask, and which protocol goes first.

| Default memory map | Addresses | Words |
| --- | --- | --- |
| SPI trigger, START at 0 | 0–65 | 66 |
| UART TX, START at 80 | 80–91 | 12 |
| Guard and SPI readback | 126–127 | 2 |
| Total used | Sparse allocation | 80 of 128 |

The SPI image stays at its original entry address, preserving its
absolute branch targets. UART TX contains only sequential SET operations
and HALT, so the same instruction words can start at 80. The packer
rejects overlaps and out-of-range layouts. Read slot 127 after SPI HALT
if the captured byte is needed. The UART program leaves that slot alone.

## Generate and verify

Use a fresh output directory, Python 3.10 or later, Icarus Verilog and
the pinned cocotb dependencies. The first command generates the stock
image. The replay command builds a judge-selected variation and runs the
full RTL suite and compiler/oracle tests.

```sh
mkdir -p runs
python tools/resident_demo.py runs/resident.json
python tools/replay_resident.py runs/resident-replay \
  --uart-byte 0x55 --command 0xa5 --expected 0x29 --mask 0x0f --first spi
```

The JSON `writes` records are address/word pairs for the
[existing serial loader](info.md). After the initial writes, use the
chosen `programs` entry address in each START frame. For gate replay, set
`PDK_ROOT` as in the [PS/2 replay](ps2-switch.md).

```sh
WAVE_RESIDENT_IMAGE="$PWD/runs/resident.json" \
WAVE_RESIDENT_TRACE="$PWD/runs/resident-gate.json" \
  bash tools/verify_ps2_gate.sh runs/resident-gate resident_programs_alternate_without_writes_or_reset
```

Use `'.*'` as the test filter in a fresh directory to replay all prior
and resident cases together on the exact same routed netlist.

## Verification scope

The test independently decodes the physical loader wires and checks
100 alternating launches, 50 for each program. Each launch uses one
START frame. No WRITE or reset occurs between launches. The UART edges
encode the selected byte; the SPI peer checks MOSI and supplies 25
matching and 25 nonmatching replies. The test checks the SCK schedule,
the trigger decision, and every code and data word after the replay.
A separate START to empty address 100 halts after two engine clocks
without changing the bus pins.

With the 50 MHz test clock, accepted START to first visible bus edge
takes 52 clocks for UART, including its 50-clock idle preamble, or
27 clocks for SPI, including 25 clocks before chip select. The log
keeps the host frame's close timestamp separately from the engine's
acceptance timestamp. These are digital RTL and routed simulations.
The public P5 FPGA capture covers the SPI trigger on its own.

In the default replay, host CS release to engine acceptance was about
46 ns in both simulations, with the testbench's host clock and phase.
The 100 accepted-START-relative pin traces matched cycle-for-cycle.
