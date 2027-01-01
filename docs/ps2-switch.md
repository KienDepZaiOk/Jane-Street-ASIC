# Reprogram the same pins from I²C to PS/2

Run the simulated switch test with Python, cocotb and Icarus Verilog.
The two pulled-up lines remain `uio[0]` (data) and `uio[1]` (clock).
The test loads an I²C write, checks address `0x52` and payload `0x96`
on the bus, waits for the engine to stop, then loads the PS/2 image
through the same 40-bit host frames. The switch uses no reset.

![Annotated RTL simulation trace](ps2-switch.svg)

```sh
mkdir -p runs
python tools/ps2.py runs/ps2.hex
trace="$PWD/runs/ps2-rtl.json"
(cd test && WAVE_PS2_TRACE="$trace" make FST=-none \
  COCOTB_TEST_FILTER=same_pins_i2c_then_bidirectional_ps2)
python tools/plot_ps2_trace.py runs/ps2-rtl.json runs/ps2-switch.svg
bash tools/verify_ps2_gate.sh runs/ps2-gate same_pins_i2c_then_bidirectional_ps2
python tools/plot_ps2_trace.py runs/ps2-gate/ps2.json runs/ps2-switch-gate.svg
```

The generator uses the [timing-aware compiler](protocol-compiler.md).
Use `python tools/ps2.py --protocol-json runs/ps2.protocol.json` to export
the high-level steps and inspect the word budget and timing dependencies.

The gate replay requires `PDK_ROOT` pointing to the released CMOS5L
revision `e73adb4045731ddec21634146d536380057f6a26`. It verifies the
three frozen artifact hashes and simulates the released gate netlist
in a fresh directory. The traces are zero-delay digital simulations.
Each event records time in nanoseconds, an annotation, the resolved
pin state and separately the host and peer low-drive masks. Each SVG
panel uses its own time origin. The JSON preserves the reload interval.

The 81-word PS/2 image inhibits clock for 120 µs, requests to send,
waits for the released clock to synchronize, and sends one byte in
device-clocked slots. The peer independently checks bit order, parity,
stop, and that the host releases clock. The chip samples the link ACK,
branches to HALT on missing ACK, and captures the reply on peer clock
edges. A bad start bit stops capture. The simulated peer varies its
clock intervals and sends an alternate response without regenerating
the host program. The alternate byte exercises capture and is a peer
stimulus, rather than a conforming response to the keyboard Echo command.
[PS/2 protocol reference](https://www.sra.uni-hannover.de/Lehre/WS23/L_BST/doc/ps2.html)

Read word 125 for link ACK and word 126 for reply start. Bit 9 of
each is the sample. Read word 127 for the reply after execution stops.
It stores data in bits 0–7, parity in bit 8 and stop in bit 9.
Host software checks reply parity and stop, and rejects the injected
parity error. Initialize result slots to `0xFFFFFF` before starting if
the host needs to detect aborted capture on a subsequent run. A stalled
device can leave the engine waiting; a host watchdog can issue STOP.
The test does not establish interoperability with a physical keyboard
or electrical suitability for direct connection to a 5 V PS/2 port.
