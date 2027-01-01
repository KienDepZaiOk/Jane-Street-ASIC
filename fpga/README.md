# DE10-Standard SPI trigger replay

The FPGA fixture uses the existing Wave Engine host interface. The
USB-Blaster presents complete 40-bit loader frames to a local serializer.
The serializer drives the engine's actual CS_N, SCK and MOSI host inputs
and shifts its serial readback. A separate on-FPGA SPI peer sees only the
engine's SPI pins, the selected mode and the byte that the host supplies.
It does not know the trigger predicate. The capture starts when the SPI
chip select asserts and records 512 consecutive clock samples of CS_N,
SCK, MOSI, MISO and the raw trigger. The host reads the capture after the
engine finishes. It issues no loader command during the SPI transaction.

| Board connection | Role |
| --- | --- |
| USB-Blaster II JTAG | Volatile configuration, fixture input and captured samples |
| 50 MHz board clock, PIN_AF14 | FPGA fixture and Wave Engine clock, 3.3-V LVTTL |
| Built-in FT232R USB UART | HPS console, separate from the fixture |

Only the clock pin is assigned outside the dedicated JTAG interface. All
unused FPGA pins are tri-stated. The SPI peer and all measured signals
are internal FPGA logic. The [Terasic board manual](https://www.mouser.com/datasheet/2/598/Terasic_02282019_DE10-Standard_User_manual-1536901.pdf)
documents the clock and UART connections in §§3.5 and 3.7.3.

## Build, program and capture

Run from the candidate root in PowerShell, with an installed Quartus Prime
Lite supporting Cyclone V and Python 3.10 or later. Use `jtagconfig` to
check the cable name. The scripts require the DE10-Standard FPGA IDCODE
`02D020DD` and identify the FPGA separately from the HPS TAP.

```powershell
$bin = 'D:/Quartus/quartus/bin64'
& ./fpga/build.ps1 -QuartusBin $bin
& ./fpga/program.ps1 -QuartusBin $bin -Cable 'DE-SoC [USB-1]'
python fpga/demo.py runs/fpga-capture --quartus-bin $bin --cable 'DE-SoC [USB-1]'
```

The fixture is configured as a volatile `.sof` on FPGA TAP 2. The
programmer does not access flash, SD, SSD, or the HPS console. The build
adapts the generate-loop syntax of a *generated* FPGA copy of the program
store for Quartus Standard. The original ASIC source is read-only. Its
register transitions and outputs were checked against the FPGA parser
input using Yosys equivalence induction.

The host picks a new reply after compiling the initial firmware. The
test reloads a matching predicate for that same reply at the same rate,
checks a one-bit mismatch, and repeats at the faster rate. Optional
`--peer BYTE BYTE BYTE BYTE` repeats specified replies for SPI modes 0–3.
The recordings include the complete command list, firmware images, Tcl
transcript, raw packed samples, decoded JSON and an annotated SVG. At the
nominal clock the sample spacing is 20 ns. This is FPGA internal digital
timing evidence. External-device interoperability would require a
verified 3.3 V-compatible SPI peer and a shared ground, with documented
FPGA header pins assigned for CS_N, SCK, MOSI and MISO. An independent
logic analyzer would be needed for external-pin timing measurements.

## Recorded board result

Quartus Prime Lite 25.1std.0 build 1129 compiled the fixture for
`5CSXFC6D6F31C6`. With Fast Fit and four compiler workers, the 50 MHz
clock had worst setup and hold slacks of +6.488 ns and +0.160 ns,
respectively, across the reported FPGA corners. Quartus reports 1,983
ALMs, 3,839 registers and one RAM block for the FPGA fixture and engine.

The programmer configured FPGA TAP 2 on `DE-SoC [USB-1]`. The recorded
SOF SHA-256 is
`c5316267018124e0bd0d07f93553f2980c4ed82809536b056f58e168f30dcd05`.
The final capture passed 20 transfers across all four modes, with 12
matches and eight mismatches. In mode 0, peer byte `0xA9` produced no
trigger under the initial `0x48` predicate and eight high samples under
the reloaded `0xA9` predicate. Both transactions had 16 SCK edges and
425 sampled clocks from CS assertion to release. The 25-cycle and
6-cycle half-periods correspond to nominal 500 ns and 120 ns. The trigger
width is eight samples, or nominal 160 ns. An adjacent-byte mismatch
stayed low. Guard and result readback passed for each capture.

The first board run exposed corrupted JTAG command payloads during a
reload. The final Tcl protocol settles the payload before toggling the
request bit and reads back each loader write. The repeat capture followed
a fresh volatile program operation with the same hashed SOF.
