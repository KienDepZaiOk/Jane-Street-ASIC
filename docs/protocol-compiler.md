# Compile a cycle-timed Wave Engine program

The compiler takes JSON and emits assembly, addressed 24-bit load records,
memory usage and a per-instruction timing report. It targets the released
50 MHz Wave Engine with Python 3.10 or later.

```sh
mkdir -p runs
python tools/ps2.py --protocol-json runs/ps2.protocol.json
python tools/compile_protocol.py runs/ps2.protocol.json runs/ps2.compiled.json
python -m unittest discover -s test -p test_compile_protocol.py
python tools/demo.py runs/compiler-rtl --simulate
bash tools/verify_ps2_gate.sh runs/compiler-gate compiled_program_matches_cycle_schedule_and_sparse_writes
```

The gate replay uses the [pinned P0 PDK](ps2-switch.md) and the original
routed netlist. It measures a fixed output transition, stalls the program
with an external input, then checks resume timing and sparse host readback.

The PS/2 example uses 81 code words and reserves three result words, leaving
44 free. Its compiled words reproduce the verified [I²C to PS/2 replay](ps2-switch.md).
Here is a smaller input with a fixed 12-cycle transition followed by an
external dependency, a sample and a result write.

```json
{
  "clock_hz": 50000000,
  "max_controlled_cycles": 22,
  "data": {"marker": {"address": 63, "word": 1193046}},
  "results": {"capture": {"address": 120, "initial": 16777215}},
  "steps": [
    {"op": "drive", "low": 1, "cycles": 5, "at_cycle": 0},
    {"op": "delay", "cycles": 7},
    {"op": "drive", "low": 2, "cycles": 2, "at_cycle": 12},
    {"op": "await", "input": "ui[3]", "level": 1, "cycles": 4},
    {"op": "capture", "input": "ui[3]", "cycles": 2},
    {"op": "save", "result": "capture"},
    {"op": "stop"}
  ]
}
```

| Operation | Operands and behavior |
| --- | --- |
| `drive` | `low` is a mask from 0 to 3 for driving `uio[1:0]` low. Other open-drain bits release. |
| `set` | `pins` is a mask from 0 to 63 for the six push-pull outputs. |
| `delay` | `cycles` is a controlled delay. The compiler splits long delays into instructions of 2 to 4097 cycles each. |
| `await` | `input` and `level` from 0 to 1 select a synchronized level. The instruction adds `cycles` after observing the level. |
| `capture` | `input` selects a synchronized input. The engine shifts the captured bit into bit 9 of the ten-bit sample register. |
| `save` | `result` names a declared slot where the sample register is stored. |
| `branch` | `level` and `target` select a forward branch based on the last capture. All paths to the branch must have captured a bit. |
| `goto` | `target` names a forward destination. |
| `stop` | Halts execution and releases open-drain outputs. |

`drive`, `set`, `await` and `capture` take `cycles` from 2 to 4097.
`save`, `branch` and `goto` take two cycles. Input names are `ui[3]`,
`uio[0]` and `uio[1]`. A step can declare a `label` for a forward branch.
The compiler rejects backward jumps, unreachable code and paths that run
off the image. Programs with loops can use the existing assembler.

Cycle 0 is execution of the first opcode. The reported controlled arrival
range excludes the loader, start overhead and time waiting for a peer.
An optional `at_cycle` requires the instruction to execute at that exact
cycle on all paths. `max_controlled_cycles` bounds the longest controlled
path to HALT. The small example reaches HALT after 22 controlled cycles
and can wait indefinitely for `ui[3]`.

Each instruction report lists the addresses of waits that can delay it.
An `await` checks a level and can complete immediately when it already
matches. An edge-triggered protocol can first await the opposite level
and then await the desired level. Allow for the two-stage synchronizer,
peer timing and possible external stalls. The compiler cannot prove peer
liveness or physical bus requirements. `wall_clock_bounded` is false when
a reachable `await` can stall. Use host STOP for a bounded session.

Send each `writes` record using the existing host WRITE frame, parse `word`
as six hex digits and START at `entry_address`. Code occupies consecutive
words from address 0. `data` reserves a word and initializes it for host
readback. The engine has no general load instruction. `results` reserves
addresses for `save`; `initial` is optional and emits a WRITE when present.
Initialize result slots again before restarting if stale data would be
ambiguous. The compiler rejects overlaps and accounts for all 128 words.
