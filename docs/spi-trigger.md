# Make a firmware-defined decision on a live SPI reply

The one-byte SPI controller on the signed-off 50 MHz Wave Engine can
assert a trigger when `(reply & mask) == (expected & mask)`. The firmware
captures every reply bit. A selected bit that differs from the predicate
branches to a copy of the remaining waveform with the same pin schedule.
Both paths release chip select and store the complete byte at the same
time. Only the match path raises `WAVE3`, for eight clocks (160 ns) starting
at chip-select release. The decision completes without a host read or
second start command.

![Measured digital SPI trigger, including a predicate reload](spi-trigger.svg)

A replay holds the command, clock and peer response constant while it
reloads the predicate. The same response triggers before the reload and
does not trigger after it. A separate replay reduces the half-period from
25 to 6 cycles and checks the same decisions in all four SPI modes. The
host loads the firmware through the existing 40-bit interface. The
independent peer drives MISO and checks MOSI on the mode's sampling edges.
The loader is idle while the byte is clocked and compared.

| Mode 0 example | MOSI byte | Peer reply | Predicate | SCK half-period | CS low | Trigger |
| --- | --- | --- | --- | --- | --- | --- |
| Before reload | `0x52` | `0x48` | `(reply & 0xff) == 0x48` | 500 ns | 8.50 µs | 160 ns pulse |
| After reload | `0x52` | `0x48` | `(reply & 0xa5) == 0x01` | 500 ns | 8.50 µs | Low |
| Faster replay | `0x52` | `0x48` | `(reply & 0xa5) == 0x01` | 120 ns | 2.04 µs | Low |

## Build and replay

Use an LF checkout, Python 3.10 or later, Icarus Verilog and the pinned
dependencies in `test/requirements.txt`.

```sh
mkdir -p runs
python tools/spi_trigger.py runs/trigger.protocol.json \
  --command 0x96 --expected 0x42 --mask 0xff --mode 0 --half-cycles 25 --protocol-json
python tools/compile_protocol.py runs/trigger.protocol.json runs/trigger.compiled.json
python tools/replay_spi_trigger.py runs/p4-replay
```

The compiler emits addressed words. Write each `writes` record using the
[existing loader](info.md) and START at `entry_address`. Pin assignments
are WAVE0 CS_N, WAVE1 SCK, WAVE2 MOSI, WAVE3 trigger, and WAVE_IN MISO.
Read address 127 after HALT and decode it with `spi_result_byte` from
`tools/spi_controller.py`. Address 126 holds a test guard word. The worst
case is 66 code words and two reserved slots in the 128-word store.
The minimum half-period is six clocks so capture and branch fit between
edges. A zero mask is rejected.

For gate replay, set `PDK_ROOT` as in the [PS/2 replay](ps2-switch.md).
The following command covers all four modes in one fresh directory.
Alternatively set `WAVE_SPI_TRIGGER_MODE` to 0, 1, 2 or 3 and use a unique
directory and trace path for each invocation.

```sh
WAVE_SPI_TRIGGER_TRACE="$PWD/runs/p4-gate.json" bash tools/verify_ps2_gate.sh \
  runs/p4-gate firmware_spi_trigger_checks_live_peer_and_preserves_bus_timing
```

## What the independent checks establish

- The reference decoder checks actual 24-bit words against source actions,
  including branch destinations, total split delays, code and data
  allocation, and reserved result addresses. It is independent of the
  compiler's assembler and timing propagation.
- A path enumerator checks controlled timing extrema and wait dependencies
  for the tested images. Each branch is allowed either outcome for the
  static bound. A concrete interpreter checks sample-dependent decisions
  and varied external stalls separately. It takes inputs at the synchronized
  boundary. RTL and routed tests exercise the synchronizer through DUT pins.
- The checker tests all 256 replies per configuration across 60 firmware
  profiles covering four modes, three clock settings and five masks. It
  also translates all 255 nonzero masks in each mode, checks exact memory
  capacity and split waits, and exercises 128 constrained-random programs
  with 32 branch/stall combinations each. Corrupting branch polarity,
  duration, result address, a cycle report or an external dependency trips
  the checker.

The checker is bounded verification for this corpus and the compiler's
forward-only instruction subset. It does not prove compiler correctness
for arbitrary source, guarantee a peripheral will release a wait, or
validate electrical I/O. The measured waveforms are from digital
simulation. The routed replay uses zero-delay functional models.
