# Verification and design write-up

## Architecture and design choices

The Wave Engine separates protocol definition from physical logic. Its
six output bits can be updated together, the open-drain controls let
programs share a pulled-up bus, and the three synchronized input sources
can be sampled or used as wait conditions. A ten-bit shift register and
conditional branch permit capture and input-dependent control. The
host loads 24-bit words into the same 128-word memory used for results.
This keeps the instruction set small and allows future protocols to
be expressed using the generic operations.

The [ISA and host reference](info.md) describes every instruction;
the [examples](demonstrations.md) demonstrate UART, SPI, I²C,
Manchester and conventional DShot frames on the same physical design.
The [PS/2 switching replay](ps2-switch.md) demonstrates a new protocol
on the same open-drain pair using only a new image. The
[compiler](protocol-compiler.md) reports memory and sample timing and
rejects a schedule it cannot prove.
The finite program capacity limits the length of unrolled transfers.
The design currently executes a single stream, and the program and
result storage share the memory. The host performs higher-level
decoding and checksums. Fixed-rate Manchester reception assumes a
matching nominal clock, and no general clock recovery is implemented.

## Evidence and scope

The current physical release is `b7069fe`, with 24 passing functional
tests, three induction proofs and an injected fault counterexample.
The exact GDS passed 10/10 Tiny Tapeout checks and full transistor LVS
using the original foundry reference. The extracted design closes at
50 MHz with zero slew, capacitance and fanout violations. See the
[current release audit](submission-readiness.md) and
[physical replay](physical-replay.md) for evidence and scope.

The table below records earlier verification milestones.

| Check | Result | Local checkpoint |
| --- | --- | --- |
| Pin-level RTL and gate regression | 8/8 at each of RTL, synthesis and routed functional stages | `ca53f79` |
| Two SAT temporal induction proofs | Passed engine and host-loader properties | `367a567`, rerun at `ca53f79` |
| Randomized program execution | Four seeded cases, all instruction types, exact reference trace and malformed host frames | `367a567` |
| Tiny Tapeout precheck | 10/10, zero CMOS5L DRC report items | `f5415dc` |
| GDS-based Magic extraction and Netgen LVS | Unique match, zero unmatched devices, nets and pins | `96e5708` |
| Independent RTL-to-GDS rebuild | Netlists, DEF, LEF byte-identical; GDS differs only in timestamp fields | `96e5708` |
| Generated image replay | 18 reproducible programs, 8/8 RTL tests | `cec3586` |

The testbench drives the public Tiny Tapeout pins, loads the words
through the 40-bit host interface and checks output edges, captured
words and bus transactions against independent peer models. The
randomized tests cover simultaneous pin updates, every instruction,
both branch outcomes, all input selectors and malformed writes.
The proof harness adds assertions only to temporary RTL copies. It
uses Yosys SAT temporal induction with initial reset and arbitrary
subsequent digital inputs. The negative control, which temporarily
removed the host write guard, produced a counterexample. These are
digital safety proofs and functional simulations; electrical I/O
timing, metastability, and operation on fabricated silicon are pending.

## Physical implementation

The design targets IHP SG13CMOS5L at 50 MHz, with an 8 × 4 Tiny Tapeout
allocation. Routed standard-cell area before filler is 357,816 µm²
(0.357816 mm²). Extracted worst setup and hold slack across the three
corners are +5.435077 ns and +0.099608 ns. Routing and antenna error
counts are zero. The cell total excludes the remainder of the macro footprint.

The exact prechecked GDS SHA-256 is
`f391f93b48d5f0172504d83ba545c6c35dbc2a4946b12121b8633238aa0f9f62`.
The immutable PDK revision is `e73adb4045731ddec21634146d536380057f6a26`,
LibreLane is 3.1.0rc1 and Tiny Tapeout support tools are at
`a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd`. Precheck used KLayout 0.30.8.
The [progress log](../PROGRESS.md) records full commands, exact hashes,
the original precheck and LVS evidence, and the comparison of the
independent rebuild. Later protocol examples did not change RTL.

## Reproduce and inspect

From the source repository, install the test requirements and use
`python tools/replay_submission.py runs/submission-replay` for the
full RTL regression and the annotated switch trace. With YoWASP Yosys
0.63 installed, run `python test/formal/prove.py --yosys yowasp-yosys
--output runs/formal-verification/proofs --fault-control`. The three proof
targets cover the engine, loader and store. The [release audit](submission-readiness.md)
links the custom GDS flow and the local physical replay.
The corresponding evidence is indexed by SHA-256 in the local
verification package generated with `tools/package_evidence.py`.
The archived gate-level reports are zero-delay cell-model simulations,
with timing evaluated independently in extracted static timing analysis.

## AI-use disclosure

The project was developed collaboratively with an AI coding agent under
the user's direction. The agent helped interpret the challenge, propose
architecture and milestones, write RTL and software examples, build
testbenches, formulate formal assertions and constrained-random tests,
run and debug open-source EDA flows, evaluate area/timing tradeoffs, and
prepare documentation. The user approved the pinout and instruction-set
extensions and set the milestone and version-control workflow.

For the [firmware-defined SPI trigger](spi-trigger.md), the agent also helped
write the firmware generator, replay and reference checker. The reference
decodes emitted words and enumerates paths independently of the code
generator. It checks bounded cases and has explicit mutation controls.
Pin-level peers and routed simulation provide separate checks on the
branch decision and bus timing.
Measured tool results, independent peer models, counterexamples,
physical report databases and source-controlled checkpoints were used
to evaluate the AI-generated work. The project write-up is a draft for
the entrant's review before public submission.
