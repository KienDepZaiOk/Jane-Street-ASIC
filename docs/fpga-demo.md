# Programmable SPI trigger on the DE10-Standard

The same SPI reply went from no trigger to an eight-sample pulse after a
firmware reload. The chip select and clock followed the same schedule in
both transfers. In the captured mode 0 example, the original predicate
was `0x48`, the peer replied `0xA9`, and the reloaded predicate was
`0xA9`. Chip select stayed low for 425 samples at nominal 50 MHz,
corresponding to 8.50 µs. The matching pulse was eight samples, or
nominal 160 ns.

![Internal FPGA capture of SPI match and mismatch](fpga-evidence/capture.svg)

The physical DE10-Standard ran 20 transfers across four SPI modes, with
12 matches and eight mismatches. An independent peer in the same FPGA
supplied each response. The fixture captured CS_N, SCK, MOSI, MISO and
trigger from assertion of chip select, with 512 samples per transfer at
nominal 20 ns spacing. Host commands over USB-Blaster set up the peer and
loaded firmware through the real 40-bit loader. No host command made
the match decision during the transfer. This is internal FPGA evidence.
External peripheral interoperability and ASIC electrical timing were
outside the measurement.

The board source checkpoint is `afb42480ca14a4f0cd35a1f9b91df9e690774205`.
Quartus Prime Lite 25.1std.0 build 1129 compiled the fixture for
`5CSXFC6D6F31C6`; the programmer configured volatile FPGA TAP 2
(IDCODE `02D020DD`). The programmed SOF SHA-256 is
`c5316267018124e0bd0d07f93553f2980c4ed82809536b056f58e168f30dcd05`.
See the [board build and replay instructions](../fpga/README.md).

The [raw samples](fpga-evidence/capture.json), [case definitions](fpga-evidence/cases.json)
and [loader readback](fpga-evidence/readback.json) support offline replay.
In each sample byte, bits 0 through 4 are CS_N, SCK, MOSI, trigger and
MISO. Sample 0 corresponds to observed chip-select assertion.

```sh
python fpga/check_evidence.py docs/fpga-evidence --svg fpga-replay.svg
```
