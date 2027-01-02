# Project progress

## Programmable UART prototype — December 16, 2026

- The prototype supports one engine with 128 writable 24-bit words, six timed
  digital outputs, and a host loader with write, readback, start, and stop.
  The assembler supports SET, WAIT, JUMP, and HALT. The UART generator uses
  SET and HALT.
- Both RTL acceptance tests passed with Icarus Verilog 12.0 and cocotb
  2.1.0. The suite loaded and read back two programs through the top-level
  pins, verified every TX edge for `55 00` at 115,200 baud and `a6 ff` at
  57,600 baud at a 50 MHz chip clock, and checked malformed transfers, reset,
  the stop command, and write rejection while running.
- Both functional acceptance tests also passed on the mapped
  CMOS5L netlist with zero-delay cell models. The original PDK timing models
  leave delayed inputs undriven in Icarus 12, so the simulator now generates
  a model copy that connects those inputs directly.
- The CMOS5L baseline uses LibreLane 3.1.0rc1, PDK revision
  `e73adb4045731ddec21634146d536380057f6a26`, 8 × 4 tiles, 20 ns clock.
  Synthesis mapped 13,436 cells into 304,615.91 µm². The routed cell area
  before filler insertion is 379,875 µm², with zero router DRC and antenna
  violations. Extracted timing showed +7.571 ns worst setup slack and
  +0.122 ns worst hold slack across three corners at 50 MHz.
- The known-good prototype is tagged `uart-prototype-baseline` at
  `761b8c786e7a575eef325012f6f8c8e1aca9d1c8`. Commit `e76cbde` records
  the routed baseline. RTL, post-synthesis, and post-route results are
  under `runs/baseline/`. Physical-design evidence is under `runs/wokwi/`.
- Both tests also passed on the routed, filler-inserted functional
  netlist. The CMOS5L GDS was streamed out. The local Tiny Tapeout
  precheck passed eight checks and did not complete the KLayout CMOS5L
  DRC check. WSL reported an out-of-memory kill of KLayout. The bundled
  Verilog check also could not find `yowasp-yosys` on its PATH. The same
  syntax check passed when rerun with the precheck environment activated.
  The dedicated rerun passed the full precheck, as recorded below.

## Routed area experiment

Timing-repair buffers account for 61,154.4 µm² (16.1%) of the routed
cell area. Attempt 1 varies only the placement hold-repair slack target
from 0.10 ns to 0.05 ns. The same flow, PDK, floorplan, and 20 ns clock
are used. The experimental run is isolated in `runs/hold005/`.
Acceptance requires lower routed cell area, the full regression, zero
routing and antenna violations, and nonnegative setup and hold slack
across all three timing corners at 50 MHz.

At the equivalent global-route checkpoint, total cell area moved from
379,696 to 379,152 µm² and timing-repair buffer area moved from 61,154.4 to
60,533.8 µm². After detailed routing, cell area fell from 379,875 to
379,353 µm² (0.14%). Worst setup slack rose from +7.571 to +7.960 ns.
Worst hold slack fell from +0.122 to +0.076 ns. Both runs reported zero
router DRC and antenna violations. The candidate passed both RTL tests
and both routed functional tests. The committed configuration uses the
baseline 0.10 ns setting. The trial is recorded on local branch
`experiment/hold-repair-005` and has no sign-off tag.

The candidate regression uses the same tests as the baseline commit.
Its log is under `runs/hold005-regression.log`. The next physical milestone
was a passing baseline precheck. The next protocol milestone is UART
receive, which requires approval before changing the instruction set or
pinout.

## Baseline precheck passed — December 16, 2026

The two previous LibreLane jobs were stopped while running Magic DRC
after preserving their routed outputs. The baseline GDS byte-matches
the KLayout stream-out (SHA-256 starts with `e8d77727c0f379dd`).
Tiny Tapeout precheck was rerun against that GDS, its LEF, and its
unpowered netlist, with KLayout 0.30.8 and the precheck virtual
environment on PATH. The standalone run has exclusive use of the WSL
EDA environment. The prior report is preserved in
`runs/baseline/precheck-initial-reports/`.

All 10 checks passed, including the KLayout CMOS5L DRC deck with zero
reported violations and the Verilog syntax check. The DRC check took
2,615 seconds. The passing report is in `tt/precheck/reports/results.xml`
and the run log is `runs/baseline/precheck-serial.log`. The checked GDS
has SHA-256
`e8d77727c0f379ddc99ad30969bfedc55c1890f4f42e4fede955c032e8aed22e`.
The prechecked design is identical to `uart-prototype-baseline`.
Its RTL, post-synthesis, and post-route regressions each passed two
tests and its routed area and timing are recorded above.

The same KLayout release was staged for a Windows fallback. Its pin
label check and the Tiny Tapeout netlist syntax check passed in a smoke
run. The watcher exited after the Linux pass. The local checkpoint for
the completed milestone is `cmos5l-baseline-precheck`.

## Programmable UART receive — December 16, 2026

The approved design assigns dedicated input 3 to WAVE_IN/UART_RX.
WAIT_PIN, SAMPLE, and STORE provide synchronized input, timed capture,
and result storage in writable memory. The UART program generator
accepts up to nine 8N1 frames. The host uses the existing READ command
after the program halts to recover each sampled start bit, byte, and
stop bit.

The full RTL, post-synthesis, and routed functional suites each passed
three tests. The receive case checks a host STOP during an idle wait, two
back-to-back valid bytes, and a bad stop bit at 115,200 baud. The
transmit waveform and loader regressions passed at their baseline
settings. A nine-frame program also assembled to 118 words, leaving
space for all nine results.

The routed comparison uses LibreLane 3.1.0rc1, the baseline CMOS5L
PDK revision, and the same 20 ns clock and 8 × 4 floorplan.

| Metric | TX baseline | UART RX |
| --- | ---: | ---: |
| Mapped cell area | 304,615.91 µm² | 315,996.13 µm² |
| Routed cell area before filler | 379,875 µm² | 391,520 µm² |
| Worst setup slack across three corners | +7.571 ns | +6.910 ns |
| Worst hold slack across three corners | +0.122 ns | +0.133 ns |
| Router DRC violations | 0 | 0 |
| Router antenna violations | 0 | 0 |

The routed functional suite used the filler-inserted netlist. Evidence
is under `runs/uart-rx/`. The local checkpoint is `uart-rx-verified`.
The full Tiny Tapeout precheck applies to the transmit-only layout in
the preceding milestone. The UART RX build ran through extracted timing.
The next planned protocol milestone is an SPI controller program.

## SPI controller program — December 16, 2026

The SPI program uses the UART RX checkpoint (`d8feda3`) with the
same RTL, pinout, and loader. It supports full-duplex, MSB-first modes
0–3 and one to four bytes per chip-select assertion. At a 50 MHz
chip clock, 25 clocks per half-period give a 1 MHz SPI clock. The
existing host READ command returns the captured bytes from result words
after HALT.

The acceptance test loads and runs one two-byte transaction per mode.
It checks SPI edge polarity and spacing, chip select across the byte
boundary, MOSI stability on sample edges, and both transferred byte
streams. The RTL suite passed all four tests, including the existing
UART transmit, UART receive, and host-loader regressions.

The post-synthesis and routed functional tests use the existing
`uart-rx-verified` CMOS5L netlists. The source and physical
configuration match that checkpoint. Its routed cell area is
391,520 µm² before filler, and the worst setup and hold slack at
50 MHz are +6.910 ns and +0.133 ns. Both gate-level runs passed all
four tests. Reports and logs are under `runs/spi-regression/`.

The verified SPI program and regression are kept in local checkpoint
`spi-controller-verified`. The next planned protocol milestone is the
I²C controller program.

## I2C controller program — December 18, 2026

The approved I²C extension assigns bidirectional pins 0 and 1 to SDA and
SCL. The OD instruction controls low-drive/release, WAIT_PIN and SAMPLE
select a synchronized input, and BRANCH_SAMPLE jumps on the latest
sampled bit. The existing UART/SPI encodings and loader continue to work.
STOP, HALT, and reset release the open-drain pins.

The RTL regression passed all five tests. The I²C acceptance case
verified 100 kHz write/ACK and address NACK termination, 400 kHz
single-byte read and repeated START read, a 20-clock stretch, and
open-drain release on host STOP and reset. It checks the clock periods,
every transferred bit, target ACK and controller NACK, and returned data.
The existing UART and SPI cases also passed.

The same 50 MHz clock, 8 × 4 allocation, and CMOS5L tool/PDK settings are
used for the new physical run in `runs/i2c/`. Mapped standard-cell area
is 316,473.77 µm², compared with 315,996.13 µm² for the UART RX/SPI baseline.
All five post-synthesis functional tests passed.

| Metric | UART RX/SPI baseline | I²C |
| --- | ---: | ---: |
| Routed cell area before filler | 391,520 µm² | 392,300 µm² |
| Worst setup slack across three corners | +6.910 ns | +8.307 ns |
| Worst hold slack across three corners | +0.133 ns | +0.129 ns |
| Router DRC violations | 0 | 0 |
| Router antenna violations | 0 | 0 |

The routed design meets 50 MHz in the same allocation. All five routed
functional tests passed independently against identical copies of the
filler-inserted netlist. Evidence is under `runs/i2c-regression/`.
The local checkpoint is `i2c-controller-verified`. The measured area
increase is 0.20%; no further optimization experiment was needed for
the protocol acceptance criteria. The next milestone is Manchester-coded
communication using the existing instruction set.
The full Tiny Tapeout precheck remains associated with the earlier TX
baseline.

## Manchester communication — December 18, 2026

The generator uses the existing SET, WAIT_PIN, SAMPLE, and STORE
instructions. It transmits or receives finite frames of one to six
bytes on WAVE0 and WAVE_IN at a configured half-period. The default
rate at 50 MHz is 1 Mbit/s. The frame has an idle-high line, a low-high
start symbol, and MSB-first payload. Reception uses fixed-rate sampling
from the start edge; the host checks every pair of samples for a
Manchester transition and decodes the bytes after HALT.

The complete RTL suite passed all six tests, including exact transmit
edges, capture and decoding of two bytes, detection of a deliberately
invalid symbol, and code-memory bounds for six-byte programs.
The RTL, pinout, loader, assembler, and physical configuration match
`i2c-controller-verified` (`03145bd`). The inherited CMOS5L routed area
is 392,300 µm², with worst setup slack +8.307 ns and worst hold slack
+0.129 ns at 50 MHz. No physical redesign was needed.

All six post-synthesis and all six routed functional tests passed in
independent simulator processes, with identical test stimuli and
verified netlist hashes for each stage. Reports and logs are under
`runs/manchester-regression/`. The local checkpoint is
`manchester-link-verified`. The program and regression are kept; ASIC
area and timing are identical to the I²C baseline because the hardware
sources and configuration are unchanged.

The two assigned protocol milestones are complete. The next recommended
milestone is a full Tiny Tapeout physical precheck of the current
CMOS5L design, including layout-level checks beyond routed timing.

## Current CMOS5L physical precheck

The design revision is `91250233fb105111d1499874b73e84d32c42f147`
(`manchester-link-verified`). The full RTL regression was rerun and
passed 6/6. The six post-synthesis and six routed functional reports
from that checkpoint were checked again, with all stimulus copies
matching the current test source and all results passing. No RTL,
pinout, loader, instruction-set, or physical configuration changed.

LibreLane 3.1.0rc1 resumed from `runs/i2c/55-openroad-stapostpnr/state_out.json`
through Magic.WriteLEF in `src/runs/i2c-precheck/`. The resolved
configuration is identical to the routed run. The original DEF and
unpowered netlist byte-match the exported artifacts, so the previously
measured 392,300 µm² routed area before filler, +8.307 ns worst setup
slack, and +0.129 ns worst hold slack at 50 MHz apply to this layout.
The primary GDS byte-matches the KLayout stream-out. The checked
artifact directory is `runs/current-checkpoint/artifacts/`.

| Artifact | SHA-256 |
| --- | --- |
| GDS | `55fb92f3678617c6c6994b695da741697a110f664aaa5f0a4ad41b7e2b9d5fe9` |
| LEF | `e1b6b17d7bde8ba4c31c1d4098f0cd6e1df50d224b9b78670d8fe8e269a4941b` |
| Unpowered netlist | `4cffdb343cae9b28c86d96cb21e1b6d2709def0bbd8f3d083d11440fa887e6c5` |
| DEF | `7873d2f1238f2f6e10aaf9da3e22a9baaa46995d1e591e1615c7f60bf83fe81b` |

Tiny Tapeout support tools revision `a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd`,
KLayout 0.30.8 and the existing CMOS5L PDK revision are used for the
standalone precheck. The log is `runs/current-checkpoint/precheck.log`,
and its separate reports directory is
`runs/current-checkpoint/support/precheck/reports/`.

All ten Tiny Tapeout prechecks passed (exit code 0), including the
unmodified SG13CMOS5L DRC deck, pin-label overlap, zero-area shapes,
boundary, layer, cell name, analog pin, pin geometry, and Verilog
syntax checks. The CMOS5L DRC check took 2,774.25 seconds. Independent
inspection of `drc_sg13cmos5l.xml`, `drc_pin_label.xml`, and
`drc_zero_area.xml` showed zero report items in each. The final results
are in `results.xml` and `results.md` in the separate reports directory.
All artifact hashes were rechecked after the run. The previous verified
I²C and Manchester tags are preserved.

The precheck milestone is saved locally as `cmos5l-current-precheck`.
No hardware optimization was necessary to achieve the acceptance
criteria. The next proposed milestone is layout-to-netlist equivalence
verification and reproducibility of the complete physical build before
further optimization or submission.

## Layout equivalence and physical-build reproducibility

Starting from `f5415dc` (`cmos5l-current-precheck`), the acceptance
criteria are a unique layout-to-schematic match with zero LVS errors
on the exact prechecked GDS, and an independent RTL-to-GDS build using
the same inputs, toolchain and configuration. Reproduction is assessed
using the synthesized and routed netlists, DEF, GDS geometry, and the
same 50 MHz area and timing metrics. No design or interface changes
are needed.

LibreLane 3.1.0rc1 Docker image ID is
`sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07`.
The merged configuration SHA-256 is
`e3423501c3098cd4c3643d43243d86ce4c6f678bde4497c415f299a444ae8fd9`.
The new build's resolved configuration byte-matches the original
`runs/i2c/resolved.json` (SHA-256
`6bc080ec947541fd34146f6f2795e72f3058f3f203c754c96e37981408ff91a0`).

From the WSL project root, with the CMOS5L virtual environment active,
the following commands use a separate run for layout verification and
a separate independent run starting at RTL. `PDK_ROOT` is the pinned
CMOS5L PDK directory used by the prior physical precheck.

```sh
export PDK_ROOT=/root/.cache/janestreet-pdk/ciel/ihp-sg13/versions/e73adb4045731ddec21634146d536380057f6a26
librelane --container-no-tty --containerized --manual-pdk \
  --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l --run-tag current-lvs \
  --with-initial-state src/runs/i2c-precheck/05-magic-writelef/state_out.json \
  --initial-state-element-override "gds=$PWD/runs/current-checkpoint/artifacts/tt_um_janestreet_wave_engine.gds" \
  --override-config MAGIC_EXT_USE_GDS=true \
  --from Magic.SpiceExtraction --to Checker.LVS src/config_merged.json
librelane --container-no-tty --containerized --manual-pdk \
  --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l --run-tag current-rebuild \
  --to Magic.WriteLEF src/config_merged.json
```

The GDS-based extraction and Netgen LVS completed with exit code 0.
`Checker.IllegalOverlap` and `Checker.LVS` passed. Netgen reported 18,660
devices and 18,544 nets on both sides of the top-level comparison;
all device, net, pin and property mismatch counts were zero, and the
circuits matched uniquely. The exact powered reference netlist
SHA-256 is `6425aa84b764b703e31bfdcba314a77ed2d3008becdcd0d123ed288ee8d506b4`.
The extracted SPICE SHA-256 is
`e58e307bb66621ac03e6df4625eb6c4cf01c9084c917e6dfa01cd6d094e16ee5`.
The output GDS has the original prechecked SHA-256. Evidence is in
`src/runs/current-lvs/03-netgen-lvs/reports/lvs.netgen.rpt`, the
corresponding JSON report, `04-checker-lvs/state_out.json`, and
`runs/current-lvs/lvs.log`.

The independent rebuild completed through Magic.WriteLEF with exit
code 0 in about 23 minutes. The original and rebuilt synthesized and
routed unpowered netlists, powered netlists, final DEF, and LEF
byte-match. The reconstructed GDS SHA-256 is
`1c56febc192afeaf1dbf99231530d53109a093c0c4c320e63721eb1ee738a1c4`.
Only the GDSII library and structure date fields differ from the original
prechecked GDS. `python runs/current-lvs/compare-gds.py` compared both
GDS files record-by-record, replacing only those 24-byte timestamp
payloads (BGNLIB and BGNSTR) with zeros before hashing. The hashes
match at `48607d4016f8e63713c9f3f12bcb4157c39e18c7e517b4f26db066cec3c61f45`.
This confirms identical GDS records for every other field, including
geometry, hierarchy, labels and layer identifiers. The exact original
prechecked GDS is retained in `runs/current-checkpoint/artifacts/`.

| Metric | Original | Rebuild |
| --- | ---: | ---: |
| Routed cell area before filler (µm²) | 392,300 | 392,300 |
| Worst extracted setup slack (ns) | +8.307242 | +8.307242 |
| Worst extracted hold slack (ns) | +0.128958 | +0.128958 |
| Router DRC violations | 0 | 0 |
| Router antenna violations | 0 | 0 |

All six RTL tests passed again in `runs/current-lvs/rtl-results.xml`.
The existing six synthesized and six routed functional results were
checked against the newly rebuilt netlists and current stimuli. Every
previously tested netlist byte-matches the independent rebuild. The
ten-check Tiny Tapeout precheck and GDS-based LVS apply directly to
the preserved original GDS. The matching rebuild provides independent
reproducibility evidence; no second DRC/LVS run on timestamp-only
differences was required. Silicon operation has yet to be measured.
Build logs are in `runs/current-lvs/rebuild.log`, and all regenerated
physical views are in `src/runs/current-rebuild/final/`.

The milestone is saved locally as `cmos5l-lvs-reproducible`. No
optimization attempt or hardware change was necessary. The next
proposed milestone is formal verification and constrained-random
testing of the loader and instruction execution to strengthen confidence
in arbitrary user programs, consistent with the competition's emphasis
on flexibility and verification.

## Formal verification and constrained-random regression

Acceptance criteria for this milestone are two successful temporal
induction proofs (engine and top-level loader), an independently
modeled deterministic random program test through the Tiny Tapeout
host pins, and passing full RTL, synthesis and routed functional
regression on the frozen `96e5708` design.

`test/formal/prove.py` copies the production RTL and inserts local
assertion fragments from `test/formal/engine.vh` and `loader.vh` into
the copies. The Yosys 0.71 SAT solver in LibreLane 3.1.0rc1 passed both
base cases and induction steps at depth two. The initial clock is
assumed reset; subsequent inputs are arbitrary digital values. The
engine proof checks execution, delay countdown, branch and jump
destinations, reset and halt/STOP release, synchronization, and data
and validity preservation at an arbitrary symbolic memory address.
The loader proof checks synchronization, count saturation, frame
shift behavior, reset, header read-address selection, and MISO gating.
The proof runner uses `sat -verify -prove-asserts -set-assumes
-tempinduct -seq 2 -maxsteps 8`. Both proofs completed successfully.

A temporary negative control removed the host-write-while-running
guard from an instrumented source copy. The proof failed and generated
a counterexample as expected. The production source was untouched.
The proof evidence and counterexample are in `runs/formal-verification/`.

The seeded regression (`0x7a11`, `0xbeef`, `0x1234`, `0xc0de`) loads
randomized programs through the actual loader, including every opcode,
all three input selectors, both branch outcomes, timing variation,
result memory writes, and open-drain release. The independent reference
checks each observed pin transition and sample result; randomized
short, overlong and invalid-address frames preserve random sentinels.
The full RTL, post-synthesis, and routed functional regressions passed
7/7 each. The gate tests ran independently, with every test-source and
netlist hash verified against the current test and the original
prechecked and LVS-verified CMOS5L netlists. The
prior layout, area (392,300 µm²), and extracted timing (+8.307 ns setup,
+0.129 ns hold at 50 MHz) continue to apply because there are no
changes to the hardware or physical configuration.

The verified milestone is tagged `formal-random-verified`. No area or
timing optimization was attempted. The next protocol milestone is
DShot transmission and reception at 150, 300 and 600 kbit/s, including
frame checksum validation, using only the current instruction set.

## DShot pulse-width communication

Acceptance requires non-inverted DShot150, DShot300 and DShot600
transmit and receive examples, independent frame/edge verification,
correct decoding of the 11-bit value and telemetry-request bit,
rejection of an incorrect checksum, and the complete RTL and gate
regressions. This protocol uses only SET, WAIT, WAIT_PIN, SAMPLE,
STORE and HALT on the existing WAVE0 and WAVE_IN pins. The host computes
the checksum on transmit and validates it on receive. The receive code
resynchronizes to every bit's rising edge, and captures the two result
words at addresses 126 and 127.

The generator is `tools/dshot.py`. A complete frame needs 35 words for
TX or 52 for RX. Both CLI generation and assembly were checked.
Timing follows the [Betaflight DShot specification](https://betaflight.com/docs/development/API/Dshot),
with 16 payload/checksum bits, low idle, 37.5%/75% high-time encoding,
and 10 µs preamble and post-frame idle. A fractional clock-period
accumulator rounds bit boundaries to the 50 MHz clock. The receive
program samples midway through each bit, permitting the two widths to
be distinguished in the synchronized input.

The new cocotb test independently computes data and checksum bits and
checks the observable TX edges at each rate to within one chip clock.
The RX peer drives each bit with alternating ±20 ns pulse-width
perturbations. It checks all-zero, all-one and mixed frames, the telemetry
request flag, and a deliberately corrupted checksum at 600 kbit/s.
The full RTL, post-synthesis and routed functional regressions passed
8/8 each; both temporal induction proofs passed again. Every staged
gate-level test, DShot generator and netlist hash matched the current
sources and frozen, prechecked and LVS-verified netlists. Reports and
logs are under `runs/dshot-regression/`.
No hardware or configuration changed. Routed area and timing are
392,300 µm², +8.307 ns setup and +0.129 ns hold at 50 MHz.

The DShot protocol checkpoint is `dshot-verified`. The test establishes
timed non-inverted frame transmission, reception and host-side checksum
validation in functional simulation. Bidirectional DShot telemetry and
physical ESC interoperability remain outside the verified behavior.
The next proposed milestone is the competition write-up and a local
reproducible demonstration package covering architecture, instructions,
programming tools, protocol examples, and verification evidence.

## Competition documentation milestone

The README now summarizes verified features and physical measurements;
`docs/info.md` documents architecture, memory organization, execution
timing, all nine opcodes, reset behavior, pin mapping, assembler syntax,
and the complete host frame with a worked WRITE/READ example. The
documentation was checked against `src/project.v`, `src/wave_engine.v`,
`info.yaml`, and the assembler. The example encodings and maximum timed
operand assembled correctly, and README local document links resolve.
The full RTL suite reran successfully (8/8) in
`runs/documentation-milestone/rtl-results.xml`. Hardware, pinout, tools,
tests and physical build configuration match `ca53f79` byte-for-byte.
The previous 8/8 synthesized and 8/8 routed regressions, 10/10 precheck,
zero LVS errors, 392,300 µm² routed area and +8.307/+0.129 ns timing
remain applicable. This milestone is tagged `competition-docs-verified`.
The next milestone is reproducible protocol demonstrations.

## Reproducible program demonstrations

`tools/demo.py` generates 18 assembly and hex images for the previously
verified UART, SPI, I²C, Manchester and DShot cases. A manifest contains
the word counts and both file checksums. The new optional replay path
checks each image against its expected generator output and loads it
through the actual simulated host interface. `docs/demonstrations.md`
describes signals, inputs, results and the reproducible invocation.

`python tools/demo.py runs/demo-repeat` on Windows and
`python tools/demo.py runs/competition-demo --simulate` on WSL produced
identical manifests and all 36 source/image files byte-for-byte. Manifest
SHA-256 is `e08d5eb1d85335365b8d284c79757d50ab29c4c283f30e74d89d7202bac59381`.
The image replay passed all eight RTL tests, with the same simulated
duration (15,368,787.01 ns) as the previous regression. Evidence is in
`runs/competition-demo/rtl-results.xml` and `rtl.log`. Previously verified
gate-level results cover these exact program words and stimuli. No
physical design, instruction encoding or existing protocol generator
changed. The routed area and timing are inherited from `ca53f79`.
The local checkpoint is `competition-demos-verified`. Next is a traceable
verification evidence package and AI-use write-up.

## Verification write-up and evidence package

`docs/verification.md` explains the architecture choices, verification
methodology, measured CMOS5L results, remaining limits, reproduction
directions, and use of AI assistance. It cites the exact prior local
checkpoints. `tools/package_evidence.py` selects only the relevant
physical artifacts, tests, formal results, precheck reports, LVS reports,
reproducibility records and example images, preserving their files and
recording origin, byte count and SHA-256 in a manifest.

`python tools/package_evidence.py runs/competition-evidence` created
101 indexed files (57,351,500 bytes including the manifest). Independent
invocation with `--verify` verified every file and the exact package
file set. Manifest SHA-256 is
`8e546fb479eef66baa61e74dfd4b3d01e57da640381d0d638a8207c691aa668c`.
The physical revision is `ca53f79ecbe93ab850726c63f7c2bc42b96608fd`;
the prior 8/8 gates, 10/10 precheck, and unique LVS match apply to the
preserved artifacts. No physical or protocol RTL changed. The local
checkpoint is `competition-evidence-verified`. Next is the clean-room
submission-readiness audit.

## Local submission-readiness audit

The competition rubric was reviewed again. The required local source,
license, architecture/ISA documentation, programming tools and examples,
testbench, verification write-up and AI-use disclosure, GDS and passing
precheck are mapped in `docs/submission-readiness.md`.

An isolated Git archive of `4d42b18` was extracted under
`runs/competition-release/clean-source/`. The candidate audit script
was copied into the clean source for its validation. The clean source
ran `python tools/demo.py ../fresh-demo --simulate` and both formal
proofs from the pinned LibreLane image, without the working tree's
generated test files. All eight RTL tests and both induction proofs
passed. The 18 images exactly match the original manifest. The gate
test source in the evidence package matches `ca53f79:test/test.py`
after normalizing line endings. RTL, physical configuration and pinout
match the verified design revision.

`tools/audit_package.py` passed its five groups of checks, including
101 evidence file hashes, six fixed physical artifact hashes, all 24
archived functional test results, ten prechecks, three empty DRC
report databases, all seven zero LVS counters, exact routed area and
extracted timing, fresh and archived formal proofs (plus the negative
control), and 18 identical demonstration images. Audit evidence is
under `runs/competition-release/`. The original prechecked GDS remains
the candidate for submission. The package and source archive are for
local review; public CI, repository publication, author/team metadata
approval and the submission form remain entrant actions.

The local checkpoint is `competition-local-ready`. The next proposed
step is Kien's review of the local release and approval of publication
and submission when ready. No changes to hardware or external interfaces
were made during these four milestones.

## CMOS5L signed-off release

The signed-off incremental store uses 357,816 µm² of routed cells
before filler in the existing 8 × 4 allocation. The 50 MHz extracted
setup and hold margins are +5.435077 ns and +0.099608 ns. Slew,
capacitance, fanout, routing and antenna checks have zero violations.
Both power grids are connected. The same GDS passed full transistor
LVS against the unmodified reference and all ten Tiny Tapeout prechecks.
The local signoff included 24 functional results, three formal proofs,
an injected fault control and 18 demo image checksums.

The public custom-GDS workflow packages the original GDS, LEF and
logical Verilog from `release-inputs/`. Their identities are pinned in
`release-inputs/SHA256SUMS`. See the [release audit](docs/submission-readiness.md)
and [physical replay](docs/physical-replay.md).

## P1 I²C to bidirectional PS/2 reconfiguration

The isolated P1 branch starts at public `cmos5l-p0-public`. The 81-word
PS/2 host image replaces an I²C write program on the same two open-drain
pins without reset. The independent peer checks framing, command data,
parity, clock ownership and inhibit timing. The engine captures two
peer response values, rejects missing ACK and a bad start bit on-chip,
and exposes a corrupt parity sample for host validation.

All 9 RTL and 9 routed functional tests passed. `runs/p1-demo/rtl-results.xml`
holds the RTL run. `runs/gate-a/`, `runs/gate-b/`, and
`runs/gate-ps2-final/` hold the three routed runs with 5, 3, and 1 passes.
The 18 earlier demo checksums match `release/demo-manifest.json` and
three formal proofs pass with the expected injected-fault failure in
`runs/formal.log`. The PS/2 reply results and event counts agree between
RTL and gate traces. The GDS, LEF, and netlist hashes in
`release-inputs/SHA256SUMS` still match P0. See the
[simulated switching demo and replay instructions](docs/ps2-switch.md).

Local checkpoint `p1-ps2-verified` points to
`09b19620ecc990021bda704c572aa6209a4527c2`. The next P1 milestone is the
timing-aware compiler.

## P1 timing-aware protocol compiler

The verified software checkpoint `p1-compiler-verified` adds a JSON
compiler with explicit sparse host writes, memory allocation, controlled
cycle bounds and external-wait dependencies. It rejects code and data
overlap, excess memory, invalid operands, undefined or backward targets,
fallthrough beyond code, and unprovable requested cycle constraints.
See the [compiler and replay instructions](docs/protocol-compiler.md).

The PS/2 generator now uses the compiler. All 256 command values produce
the same instruction words as the assembler generator at `p1-ps2-verified`.
The demonstrated Echo uses 81 code words and three result words, with 44
free. Its controlled path to HALT takes 6132–6252 cycles. Its 48 peer-level
checks can add external wait time. SHA-256 of the 243 packed instruction
bytes is `2c744ac19e102f196d3f130dbba422b21649bc5580198d1b28693742f769efbe`.

- `python -m unittest discover -s test -p test_compile_protocol.py` passed
  all nine compiler tests, including malformed inputs and the PS/2 image hash.
- Ten RTL cases passed in `runs/compiler-final-rtl/rtl-results.xml`. The new
  case observes the predicted 12-cycle output transition, a deliberate input
  stall, the four controlled cycles after synchronization and sparse result
  and data readback through the real loader.
- The same compiler case passed against the frozen P0 routed netlist in
  `runs/gate-compiler-final/test/results.xml`. The other nine routed cases
  are the preceding milestone's runs on the same netlist and input images.
- The three formal proofs and the expected injected fault counterexample
  are in `runs/compiler-final-formal.log` (Yosys 0.55). The same RTL and
  proof inputs passed with Yosys 0.63 at the PS/2 checkpoint. The 18 original
  program images and assembly sources reproduce all 36 file hashes in the
  P0 manifest.
- `sha256sum -c release-inputs/SHA256SUMS` from `release-inputs/` verifies the
  frozen GDS, LEF and netlist. The relevant Git trees match `cmos5l-p0-public`.
  P0 extracted setup and hold margins are +5.435077 ns and +0.099608 ns at
  50 MHz, with 357,816 µm² of routed cells before filler. These are the
  existing signoff measurements for the exact release artifacts.

P1 is complete locally. P2 awaits separate direction.

## P3 submission candidate

The candidate starts from the published P0 commit and imports the verified
P1 software, peer tests and documentation. P0, P1, and P2 retain their
original checkpoints. The candidate's RTL, pin metadata, proof inputs,
custom GDS workflow and all three physical artifacts match P0 exactly.

`python tools/replay_submission.py runs/submission-replay` ran from a clean
export. It passed ten RTL cases, produced the annotated I²C-to-PS/2 trace
and reproduced 18 original images and the 81-word PS/2 Echo. The compiler
rejected an impossible cycle deadline. Nine compiler tests passed. Yosys
0.63 proved engine, loader and store properties and detected the injected
write-guard fault. The compiler timing case passed a fresh routed replay.
The eight earlier routed cases and PS/2 routed trace apply to the identical
P1 test, software and gate netlist and are retained in the review package.

Hosted P0 run `52764712449` had five successful jobs, eight passing gate
cases, and ten passing prechecks with zero CMOS5L DRC markers. The three
files from hosted artifact `18245948723` match `release-inputs/SHA256SUMS`.
The local P0 evidence audit also passed all 104 hashed files. Extracted
50 MHz signoff remains +5.435077 ns setup and +0.099608 ns hold with
357,816 µm² routed cell area before filler.

Local candidate tag `p3-submission-ready` identifies the source for
review. The form draft, source archive, immutable P0 bundle and replay
evidence are in the separate local review package. Entrant confirmations,
publication approval and the candidate's own hosted run precede filing.

## P4 firmware-defined SPI trigger and independent timing validation

The isolated P4 branch begins at public P3 commit
`57e6eb5c64195ffbe314ea2f46d1c9574c7157b6`. A one-byte SPI firmware
image branches on a masked live reply. A mismatch enters a timing-balanced
copy of the remaining bus sequence. The full captured byte goes to word
127, the guard at 126 stays intact, and only matches raise WAVE3 for eight
clocks at chip-select release. The same response flips the decision after
a predicate reload at the same clock rate. All four modes work at 25- and
6-cycle half-periods in the pin-level suite.

The [annotated replay](docs/spi-trigger.md) measures 8.50 µs of asserted
chip select at a 500 ns half-period and 2.04 µs at a 120 ns half-period.
The strobe is 160 ns at either rate. The worst case uses 66 code words and
two reserved slots. The first replay exercised 72 transfers. The final
replay added same-rate reprogramming as a separate check. It exercised
108 transfers at each simulation stage, with 26 matches and 82 mismatches.
The routed and RTL pin traces agree from chip-select assertion onward.

The independent decoder and path enumerator checked 15,360 model replies,
all 1,020 mode/mask combinations, and 4,096 branch/stall executions across
128 constrained-random programs. Five deliberately injected errors in
emitted words and timing reports were detected. The checker covers a
bounded test corpus, with synchronizer behavior exercised separately
through the RTL and routed pins.

The clean-source `tools/replay_spi_trigger.py` entry point passed 11 RTL
cases, nine compiler unit tests and seven independent checker tests. All
18 P3 demo image hashes and the PS/2 diagram reproduced. Yosys 0.63 passed
all three RTL induction proofs and detected the injected write-guard
fault. The replay traces do not measure analog I/O.

The full routed replay passed ten prior cases plus the new trigger case
split across four mode runs. The XMLs are in `runs/p4-gate-prior-*/test/`
and `runs/p4-gate-final-*/test/`. The PS/2 results and digital event
sequences agree with the clean RTL replay. The gate runner checked the
artifact hashes for every run. P3 RTL, pinout, physical configuration,
workflows, GDS, LEF and netlist are unchanged. The 50 MHz extracted
setup/hold margins remain +5.435077 ns / +0.099608 ns and the pre-filler
routed cell area remains 357,816 µm², from the original signoff.

Local checkpoint `p4-spi-trigger-verified` records the passing candidate.
The local evidence and form draft accompany it. Published P3 remains the
contest fallback. P4 publication and any subsequent milestone need
separate direction.

## P5 DE10-Standard internal SPI peer and capture

The local FPGA worktree adds a board-only 50 MHz wrapper and USB-Blaster
control. The original ASIC source and physical artifacts match P3/P4.
Quartus Standard required explicit generate syntax in the FPGA-only
copy of the program store. Yosys 0.63 proved equivalence against the
original, with 6,600 proven and zero unproven equivalence points.
An Icarus fixture simulation passed 20 transfers before the board replay.

The default Quartus fit was slow. The retained build used Fast Fit and
four workers, with 50 MHz FPGA setup/hold slack of +6.488 ns / +0.160 ns
across the four reported corners. Quartus Prime Lite 25.1std.0 configured
only volatile FPGA TAP 2, IDCODE `02D020DD`. The compiled SOF SHA-256 was
`c5316267018124e0bd0d07f93553f2980c4ed82809536b056f58e168f30dcd05`.

The board initially exposed a command transfer fault during an image
reload. Settling the JTAG payload before toggling its request and adding
loader word readback resolved the fault. The final hardware capture
passed 20 transactions across four SPI modes, with 12 matching and eight
nonmatching replies. The same peer response flipped the trigger after
reloading firmware at the same rate. The raw FPGA probe measured eight
high trigger samples and identical 25-clock edge schedules; additional
checks used six-clock half-periods. The internal-bus fixture does not
establish external SPI interoperability or ASIC electrical timing.

The [DE10 replay](fpga/README.md) names the evidence and replay inputs.
The public P3 release remains the fallback, and P4/P5 remain local.

## P6 two resident firmware programs

The isolated P6 worktree starts at the verified public P5 submission
commit `03cccb5e449e9530e34c66a2e64d53b7e7153d23`. Its software packer
places the SPI trigger at address 0, UART TX at 80, and guard and result
words at 126 and 127. The default image occupies 80/128 words. The
allocator checker covers all 255 nonzero SPI masks, static branch and
store isolation, relocation of UART TX, and illegal layouts.

A clean export reran the published `tools/replay_resident.py` entry point
and passed the 12-case RTL suite, nine compiler tests, seven independent
ISA timing tests and four new placement tests. The 18 original program
images and their assembly hashes reproduce. A second RTL run used a
different UART byte, SPI command and predicate, and started with SPI.
The engine, loader and store induction proofs passed, and the injected
write-guard control produced its expected counterexample.

The independent pin monitor decodes one 40-bit START frame per launch.
Each 100-launch sequence has 50 UART frames and 50 SPI transfers with
25 matches and 25 mismatches. It sees zero host writes or resets in the
alternating window. The final code and guard readback match the initial
image. A separate unused entry halts after two clocks and makes no pin
transition. Accepted START to the first bus edge takes 52 clocks for
UART or 27 clocks for SPI. The [annotated trace](docs/resident-programs.md)
is from digital simulation.

The new routed case passed on the pinned P5 netlist and reproduced all
100 RTL waveforms relative to accepted START. The public P5 base passed
all five hosted jobs, 10 prechecks with zero DRC markers, and 11 routed
cases in [run 53269656399](https://github.com/KienDepZaiOk/Jane-Street-ASIC/actions/runs/53269656399).

The full local routed regression passed 12/12, including the fresh
P6 launch test and all 11 preceding cases. The RTL, pinout, loader,
physical settings and GDS, LEF and routed Verilog are identical to P4
and public P5. The original 50 MHz signoff remains +5.435077 ns setup
and +0.099608 ns hold with 357,816 µm² of pre-filler routed cells.
The passing local checkpoint is `p6-resident-programs-verified`.
The public P5 submission and its hosted reports are the fallback.
