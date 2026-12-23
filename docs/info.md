## How it works

The Wave Engine has one instruction stream, 128 writable 24-bit instructions,
three synchronized inputs, six push-pull outputs, and two open-drain
bidirectional pins. An instruction takes at least two chip clocks, one
to fetch and one to execute. SET updates all six outputs together. Its delay,
and the delay for WAIT, is measured from execution of that instruction to
execution of the next instruction.

The two RTL modules are `project.v` (host interface and pin mapping) and
`wave_engine.v` (instruction execution). The loader and all execution
logic run from the chip clock; the host SCK is oversampled rather than
used as an internal clock.

```text
  Host CS_N/SCK/MOSI ──> frame decoder ──> memory write / START / STOP
             MISO <──── readback <────── 128 x 24-bit word store
                                                │ registered fetch
  WAVE_IN / SDA / SCL ──> synchronizers ──> instruction engine
                                                │      │       │
                                           WAVE0-5   SDA/SCL  RUNNING
```

The store holds 3,072 data bits plus a 128-bit validity bitmap. Its
registered read port selects the program counter during execution and
the host read address when idle. A word may contain code or sample data.
The physical implementation uses standard cells. The validity bitmap
allows reset to invalidate all words without clearing the data flops.
The engine also has a seven-bit program counter, a twelve-bit delay
counter and a ten-bit sample shift register.

| Assembly | Opcode bits 23–20 | Bits 19–8 | Bits 7–0 |
| --- | --- | --- | --- |
| `HALT` | 0 | 0 | 0 |
| `SET pins, cycles` | 1 | cycles minus 2 | pin values in bits 5–0 |
| `WAIT cycles` | 2 | cycles minus 2 | 0 |
| `JUMP address` | 3 | 0 | target in bits 6–0 |
| `WAIT_PIN level, cycles[, source]` | 4 | cycles minus 2 | input level in bit 0, source in bits 2–1 |
| `SAMPLE cycles[, source]` | 5 | cycles minus 2 | source in bits 2–1 |
| `STORE address` | 6 | 0 | destination in bits 6–0 |
| `OD low_mask, cycles` | 7 | cycles minus 2 | open-drain low-drive mask in bits 1–0 |
| `BRANCH_SAMPLE level, address` | 8 | 0 | expected sample in bit 7, target in bits 6–0 |

Timed instructions accept 2 to 4097 cycles. WAIT_PIN starts its delay
when the synchronized input matches. SAMPLE shifts the synchronized input
into bit 9 of a 10-bit register and shifts prior samples toward bit 0.
The optional source for WAIT_PIN and SAMPLE defaults to 0 (WAVE_IN).
Source 1 selects SDA, and source 2 selects SCL.
OD pulls the indicated bidirectional pins low and releases the others.
BRANCH_SAMPLE jumps if the newest sample (bit 9) matches the level.
STORE writes the zero-extended sample register into the specified memory
word. It can overwrite an instruction, so reserve result addresses outside
the program. START clears the sample register. The assembler emits JUMP,
STORE, and BRANCH_SAMPLE with two-cycle execution intervals. The program counter wraps
from 127 to 0. HALT, an uninitialized
instruction, a reserved opcode, and the host STOP command retain push-pull
levels, release the open-drain pins, and clear RUNNING. With the clock running, reset clears
program validity, stops execution, and sets WAVE0 high and WAVE1–5 low.

At 50 MHz each clock is 20 ns. A timed instruction with encoded delay
`d` takes `d + 2` clocks between execution edges, i.e. 40 ns through
81.94 µs. WAIT_PIN may wait indefinitely before its programmed delay
begins. The input synchronizers add latency; actual pad delays and
metastability are outside the digital timing model. Host STOP can
interrupt a delay or input wait. RESET is synchronous to the chip clock
and is asserted when `rst_n` or `ena` is low. Reselect and reload the
program after deselection.

The assembler accepts decimal and `0x` hexadecimal operands, commas or
spaces, `#` comments, and labels for jump targets. Output is a sequence
of six-digit hex words at addresses 0–127. The assembler emits zero in
unused fields. In raw words, selector 3 reads a constant high; the
assembler accepts selectors 0–2. Raw opcode 0 and opcodes 9–15 halt.
For JUMP, STORE and BRANCH_SAMPLE the assembler sets the delay to zero;
raw instructions with nonzero delay fields still use the engine counter.

### Pin reference

| Tiny Tapeout pin | Name | Purpose |
| --- | --- | --- |
| `ui[0]` | HOST_CS_N | Active-low host select |
| `ui[1]` | HOST_SCK | Host serial clock |
| `ui[2]` | HOST_MOSI | Host serial input |
| `ui[3]` | WAVE_IN | Sample selector 0 |
| `ui[4:7]` | unused | Unused inputs |
| `uo[0:5]` | WAVE0–5 | Six push-pull waveform outputs |
| `uo[6]` | HOST_MISO | Host serial readback |
| `uo[7]` | RUNNING | Program executing |
| `uio[0]` | SDA / OPEN_DRAIN0 | Low-drive mask bit 0, sample selector 1 |
| `uio[1]` | SCL / OPEN_DRAIN1 | Low-drive mask bit 1, sample selector 2 |
| `uio[2:7]` | unused | Output enables always low |

All bidirectional output data bits are zero. A set output-enable bit
drives low; a cleared enable releases the line. Use suitable external
pull-ups for open-drain communication. The dedicated waveform outputs
retain their last levels on HALT and STOP.

## How to test

1. Drive the 50 MHz chip clock. Select the design and hold reset low for at
   least two clock cycles with CS_N high and SCK low.
2. Generate and assemble a UART program using `tools/uart_tx.py` and
   `tools/assemble.py`. Write each word at its zero-based line number using
   the host protocol below. Read the words back if desired.
3. Send START with address zero. Observe idle-high 8N1 UART on WAVE0. RUNNING
   falls after the final stop bit. Load and start a new program to change the
   bytes or the baud rate.

For receive, generate an 8N1 program with `tools/uart_rx.py`, load it, and
START at address zero. Drive idle-high UART on dedicated input 3
(`WAVE_IN`). The generator accepts 1 to 9 frames and defaults to 115,200
baud at 50 MHz. After RUNNING falls, READ the last N memory addresses in
ascending order, where N is the number of frames requested. In each result,
bit 0 is the sampled start level, bits 8–1 hold the byte, and bit 9 is
the sampled stop level. Treat start high or stop low as a framing error.
The program records malformed frames in their original order.

### SPI controller example

The SPI program drives existing waveform outputs WAVE0 for active-low
chip select, WAVE1 for SCK, and WAVE2 for MOSI. It samples MISO on
WAVE_IN (dedicated input 3). Run the host loader on its existing pins.
At 50 MHz, the default 25 clocks per half-period gives a 1 MHz SPI clock.

Generate an SPI program with `tools/spi_controller.py`, assemble it,
and load it starting at address zero. START asserts chip select for
the entire one- to four-byte transfer. The bytes are sent MSB first.
After RUNNING falls, READ the last N memory words in ascending order,
where N is the number of bytes transferred. Decode each word with
`spi_result_byte` from `tools/spi_controller.py`. The received bits occupy
bits 9–2 in arrival order from bit 2 to bit 9. Bits 1–0 can contain samples
from earlier bytes.

### I2C controller example

Connect SDA to bidirectional pin 0 and SCL to bidirectional pin 1, each
with an external pull-up appropriate for the attached device. The chip
drives either line low or releases it, and observes the resolved bus.

Use `tools/i2c_controller.py` to generate a 100 or 400 kHz transfer.
The program waits for SCL to actually rise before starting each high
phase, so a target can stretch the clock. It handles a target NACK by
branching to STOP. Supported transfers are a one-byte write, a one-byte
read, and a write-address/repeated-START/read-address transaction that
reads the target's current byte. Each read ends with a controller NACK.
At 50 MHz, the nominal low/high intervals are 250/250 clocks in
Standard-mode and 65/60 clocks in Fast-mode. These intervals follow the
minimum SCL periods in [NXP UM10204, Table 10](https://www.nxp.com/docs/en/user-guide/UM10204.pdf).

Load the generated words at address zero. Clear result addresses 125
through 127 before START if the same program has been run previously.
After the program halts, read the relevant result words:

| Operation | Address 125 | Address 126 | Address 127 |
| --- | --- | --- | --- |
| write | address ACK | data ACK | unused |
| read | unused | address ACK | byte |
| repeated-read | write-address ACK | read-address ACK | byte |

An ACK result's bit 9 is the sampled SDA level (0 for ACK, 1 for NACK).
If a target NACKs, the program stops and leaves later result slots
untouched. Decode a received byte with `i2c_result_byte` in the generator.

### Manchester communication example

Connect the transmitter's WAVE0 to the receiving device's WAVE_IN.
The interface is idle high, uses a low-high start symbol, and then
sends bytes MSB first. A zero is low-high and a one is high-low.
At 50 MHz, 25 clocks per half-symbol provide a 1 Mbit/s bit rate.
Both endpoints must use the same configured nominal rate. The receiver
synchronizes to the initial falling edge and uses fixed-rate sampling
throughout the frame.

Use `tools/manchester.py tx` with hexadecimal payload bytes or `rx`
with the expected byte count. Both programs support one to six bytes.
After reception and HALT, read the final 2N words in ascending address
order for N received bytes. Each word holds eight consecutive half-symbol
levels in bits 2 through 9, with the earliest level at bit 2.
`manchester_decode` in the generator converts these words to bytes and
raises `ValueError` when any half-symbol pair has equal levels.

### DShot example

Use WAVE0 for transmit and WAVE_IN for receive. A conventional
non-inverted DShot frame has an 11-bit value, one telemetry-request bit,
and a four-bit checksum. Bits travel MSB first, with a low idle level.
High pulses occupy approximately three eighths of a bit period for zero
and three quarters for one. The examples support DShot150, DShot300,
and DShot600 at a 50 MHz ASIC clock, using the timing and checksum
definition in the [Betaflight DShot documentation](https://betaflight.com/docs/development/API/Dshot).

Generate the transmit program with `tools/dshot.py tx VALUE OUTPUT`.
Use `--rate 150`, `300`, or `600` and optionally `--telemetry` to set the
request bit. The finite program establishes low idle for 10 µs before
sending one frame, then holds the output low for at least 10 µs. The
generator sends the raw 0–2047 value; consult the device documentation
for its command assignments. For receive, generate `tools/dshot.py rx
OUTPUT --rate 600`, load, START, and send the frame at the chosen rate.
The receiver waits for each rising edge and samples its midpoint.
After HALT, READ addresses 126 and 127 and pass the two capture words
to `dshot_decode` for the value and telemetry bit. It raises `ValueError`
on a checksum mismatch. Telemetry response and inverted bidirectional
DShot are outside the scope of this example. The test is a simulated
digital sender and receiver, with no motor or ESC attached.

### Host protocol

CS_N, SCK, and MOSI are dedicated inputs 0–2. MISO is dedicated output 6,
and RUNNING is output 7. Dedicated outputs 0–5 are WAVE0–5. Leave the
bidirectional pins undriven except for their external I²C pull-ups and
open-drain target during I²C operation.

Each frame is 40 MSB-first bits under active-low CS_N. Idle SCK is low.
Transmit an 8-bit command, an 8-bit address, and a 24-bit data field. Set
MOSI while SCK is low, then sample MISO on the rising edge. Hold CS_N and
each SCK phase for at least six chip clocks, including a low SCK phase
before releasing CS_N and a high CS_N phase between frames.

| Command | Action |
| --- | --- |
| `01` WRITE | Store the data word at address 0–127 when stopped. |
| `02` READ | While stopped, return the word during the 24 data clocks. An invalid or unwritten address returns zero. |
| `03` START | When stopped, begin execution at address 0–127. The data field is ignored. |
| `04` STOP | Halt the engine. The address and data fields are ignored. |

Write, start, and stop take effect after CS_N rises on a complete frame.
Frames with a different number of clocks have no side effects.

For example, `01 05 10 00 01` writes instruction `100001` (SET 1 for
two clocks) at address 5. `02 05 00 00 00` reads it back; ignore the
first 16 MISO bits and reconstruct the final 24 MSB-first bits. The
MISO read response is produced during the data field, even before the
frame length can be checked. Unknown commands and out-of-range WRITE
or START addresses have no side effects. Writes and starts while running
are ignored; a complete STOP frame can interrupt execution. Readback
while running returns zero. The minimum six-chip-clock host phase is
the conservative documented operating requirement, giving at most
about 4.17 MHz SCK at the 50 MHz chip clock.

## External hardware

Use a 3.3 V host for the loader pins and a UART receiver or logic analyzer
on WAVE0. The same test sequence can be run in simulation with no external
hardware.
