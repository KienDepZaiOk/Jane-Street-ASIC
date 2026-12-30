# Local submission package

The physical release is `b7069fe97f3ff15b7526513135ad65589c7c0394`, tagged
`cmos5l-incremental-store-verified`. This package adds verification and
replay instructions. The original GDS, LEF, logical netlist and RTL are
the signed-off deliverables. The package's `release.json` and `SHA256SUMS`
pin their identities.

| Competition requirement | Local evidence |
| --- | --- |
| Open-source CMOS5L design in 8 × 4 tiles | Apache 2.0 license, `info.yaml`, `src/` and the verified layout |
| General-purpose programmable engine and toolchain | [Architecture, ISA and loader](info.md), `tools/assemble.py` and [example programs](demonstrations.md) |
| Publicly reviewable verification and AI-use disclosure | [Verification write-up](verification.md) and machine-readable bundle reports |
| Passing Tiny Tapeout GDS and precheck | Exact original GDS in `signoff/artifacts/` and 10/10 prechecks in `signoff/checks/` |
| Gate-level functional tests | Eight archived post-synthesis and eight archived post-route cases, plus eight RTL cases |

The [competition rules](https://tinytapeout.com/competitions/jane-street-tt-protocol-emulator/) and [organizer announcement](https://blog.janestreet.com/protocol-emulator-asic-competition/) specify a public repository and submission by January 18, 2027 at 11:59 p.m. AoE.

## Audit and replay

From the source checkout, run `python tools/audit_signed_off.py /path/to/bundle`.
It checks the file inventory, signed-off hashes, regression identities,
formal verdicts, image content, extracted timing, strict LVS, DRC and grid
evidence. The `signoff/` directory contains the original reports. The
`replay/` directory contains new clean-source demo and formal results and
the physical replay comparison. The three simulation stages and full
physical signoff refer to the original released netlists and GDS.

With Python 3.14.4, Icarus Verilog 12.0, cocotb 2.1.0 and GNU Make:

```sh
python tools/demo.py /new/path/demo --simulate
cmp /new/path/demo/manifest.json /path/to/bundle/signoff/checks/demo-manifest.json
python test/formal/prove.py --yosys yowasp-yosys --output /new/path/proofs --fault-control
```

The formal replay used Yosys 0.63 (`70a11c6bf`). The eight new RTL tests
use freshly generated images. For an independent rerun on an archived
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

- Confirm the entrant identity. `info.yaml` currently uses a generic contributor name.
- Review the hosted results and complete the contest submission. Silicon and external-device interoperability remain unmeasured.
