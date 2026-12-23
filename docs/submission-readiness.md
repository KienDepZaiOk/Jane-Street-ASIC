# Local submission-readiness audit

This checklist follows the [Jane Street/Tiny Tapeout competition requirements](https://tinytapeout.com/competitions/jane-street-tt-protocol-emulator/).
The original verified physical revision is `ca53f79`; later milestones
add the documentation, example replay and evidence tooling.

| Requirement | Local evidence |
| --- | --- |
| IHP 130 nm CMOS5L and 8 × 4 tiles | `info.yaml`, `src/config.json`, physical resolved configuration |
| Open-source RTL and license | `src/`, Apache 2.0 `LICENSE` |
| General-purpose programmable engine | Architecture and nine-instruction reference in [info.md](info.md) |
| UART, SPI, I²C and further protocol examples | [demonstrations.md](demonstrations.md), `tools/demo.py`, assembler and generators |
| Tests and verification write-up | [verification.md](verification.md), `test/`, formal proof harness |
| Passing GDS and precheck | Exact GDS and 10/10 precheck in `runs/competition-evidence/` |
| Gate-level functional simulation | 8/8 post-synthesis and 8/8 post-route report sets |
| AI-use disclosure | [verification.md](verification.md#ai-use-disclosure) |

The local audit extracts a Git source archive into a clean directory and
generates and replays all 18 examples without relying on the working
tree's generated programs or simulator build. It reruns both formal
proofs and checks frozen source identity. `tools/audit_package.py`
checks the selected evidence manifest, six exact physical artifact
hashes, regression test identities, three DRC report databases, ten
prechecks, LVS error counters, extracted timing, formal proof verdicts
and the independently generated example hashes.

```sh
python tools/audit_package.py runs/competition-evidence \
  runs/competition-release/fresh-demo runs/competition-release/fresh-proofs
```

The local release bundle includes a source archive, indexed physical
artifacts and evidence, clean-room results and a release checksum
manifest. Generated run directories and machine caches are excluded.

## Remaining entrant actions and limitations

- Review the project author/team identity in `info.yaml` and the AI-use
  disclosure. The current author field uses the generic project contributor name.
- Approve the public repository push and confirm the public workflow or
  supported local GDS submission route before providing the repository link.
- Complete the competition submission form once available. The published
  deadline is January 18, 2027.
- Actual silicon and external device interoperability remain unmeasured.
  The local GDS, DRC, LVS, static timing and functional simulations are
  complete evidence for the frozen design. The public CI workflow is
  pending the authorized publication step.
