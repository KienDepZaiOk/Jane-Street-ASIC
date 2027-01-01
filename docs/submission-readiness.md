# Submission release and evidence

The signed-off physical checkpoint is
`b7069fe97f3ff15b7526513135ad65589c7c0394`. Its public source snapshot is
[`cmos5l-p0-public`](https://github.com/KienDepZaiOk/Jane-Street-ASIC/tree/cmos5l-p0-public)
(`c993331aa918a1228ceecbc7da0cefe08a65b511`). The submission candidate adds
the P1 compiler and switch demo. It carries the same RTL, GDS, LEF and
logical netlist. Check the three physical artifact identities against
[`release-inputs/SHA256SUMS`](../release-inputs/SHA256SUMS).

| Competition requirement | Local evidence |
| --- | --- |
| Open-source CMOS5L design in 8 × 4 tiles | Apache 2.0 license, `info.yaml`, `src/` and the verified layout |
| General-purpose programmable engine and toolchain | [Architecture, ISA and loader](info.md), [assembler examples](demonstrations.md), [compiler](protocol-compiler.md) and [I²C → PS/2 replay](ps2-switch.md) |
| Publicly reviewable verification and AI-use disclosure | [Verification write-up](verification.md) and machine-readable bundle reports |
| Passing Tiny Tapeout GDS and precheck | Exact GDS in [`release-inputs/`](../release-inputs/) and 10/10 checks in the [hosted P0 run](https://github.com/KienDepZaiOk/Jane-Street-ASIC/actions/runs/52764712449) |
| Gate-level functional tests | Eight original post-synthesis cases; eight original, PS/2 and compiler cases tested with the exact routed netlist |

The [competition rules](https://tinytapeout.com/competitions/jane-street-tt-protocol-emulator/) and [organizer announcement](https://blog.janestreet.com/protocol-emulator-asic-competition/) specify a public repository and submission by January 18, 2027 at 11:59 p.m. AoE.

## Audit and replay

With the separate P0 signoff bundle, run `python tools/audit_signed_off.py /path/to/bundle`.
It checks the file inventory, signed-off hashes, regression identities,
formal verdicts, image content, extracted timing, strict LVS, DRC and grid
evidence. The `signoff/` directory contains the original reports. The
`replay/` directory contains new clean-source demo and formal results and
the physical replay comparison. The three simulation stages and full
physical signoff refer to the original released netlists and GDS.

With Python 3.14.4, Icarus Verilog 12.0, cocotb 2.1.0 and GNU Make:

```sh
python tools/replay_submission.py /new/path/demo
python -m unittest discover -s test -p test_compile_protocol.py
python test/formal/prove.py --yosys yowasp-yosys --output /new/path/proofs --fault-control
```

The formal replay uses Yosys 0.63 (`70a11c6bf`). The ten RTL cases cover
the original generated firmware and the two P1 cases. For a rerun on the archived
gate netlist, copy it to `test/gate_level_netlist.v`, set `PDK_ROOT` to
the pinned CMOS5L installation and run `make -C test GATES=yes FST=-none`.
The archived routed Verilog in `signoff/artifacts/` is the unpowered
logical netlist used for gate simulation. The original synthesized
Verilog is included under `replay/reference/`.

## Physical ECO and custom GDS path

See [the physical replay](physical-replay.md) for the toolchain, starting
database, incremental changes, exact byte comparisons and verification
commands. The stock workflow hardens the base RTL. The released layout
includes the additional physical ECO, so the exact signed-off layout
should be deployed with Tiny Tapeout's custom GDS action.

The [repository workflow](../.github/workflows/gds.yaml) packages the three
files in `release-inputs/`. It tests the downloaded `tt_submission`
artifact against their checksum file and runs Tiny Tapeout precheck and
gate simulation on that submission. Review the workflow run associated
with the exact release commit before submission. The local release
bundle separately preserves the original check reports and portable
physical replay input. [Custom GDS action](https://github.com/TinyTapeout/tt-gds-action/blob/ttihp27a/custom_gds/action.yml)

## Remaining release actions

- Confirm entrant identity and form responses. `info.yaml` uses a generic contributor name.
- After approval to publish, confirm the candidate commit and tag on GitHub,
  all hosted jobs, and all three downloaded artifact hashes. The P0 link above
  identifies prior hosted evidence for the exact hardware. The candidate needs
  its own hosted run before submitting its tag.
