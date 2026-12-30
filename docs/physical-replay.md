# Physical replay from the routed ECO input

The signed-off store is the single-clock standard-cell implementation.
Its physical ECO began at the targeted repair's detailed-route output,
before filler insertion. Extracted STA from that route supplied the 8
slew, 6 capacitance and 24 fanout pin reports consolidated in
`src/edge-eco-pins.tcl`. The incremental step partitioned 33 affected
nets with 67 non-inverting buffers. Original cells were fixed during
legalization, then the changed nets were incrementally routed. The
prepared DEF preserved 16,374 of 16,407 originally detailed-routed nets.
The final route preserved 15,959. A structural check collapsed the 67
buffers and matched all 16,676 original instances and ports.

| Component | Recorded version |
| --- | --- |
| PDK | IHP `ihp-sg13cmos5l`, `e73adb4045731ddec21634146d536380057f6a26` |
| Physical flow | `ghcr.io/librelane/librelane:3.1.0rc1`, OpenROAD `lln-26.4.post5` |
| Tiny Tapeout | Action tag `ttihp27a`, support-tools `a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd` |
| Precheck | KLayout 0.30.8, full CMOS5L DRC |
| Transistor LVS | Magic 8.3.706, Netgen 1.5.333 |

Extract `eco-input/` from the release bundle into a fresh project
checkout and install the recorded Tiny Tapeout support tools as `tt/`.
Set `PDK_ROOT` to the root of the pinned PDK revision and use the
recorded LibreLane environment. The input package includes portable
state JSON, ODB, DEF, Verilog, constraints and the inherited views the
state references. `prepare_eco_state.py` resolves only these bundled
views into local paths.

```sh
git clone https://github.com/TinyTapeout/tt-support-tools tt
git -C tt checkout --detach a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd
bash tools/replay_eco.sh eco-input/state.json prep
```

Use `route` in place of `prep` in a separate fresh checkout to continue
through detailed routing, fill, extraction and post-route STA. The
replay creates its own run directories. Compare them with the archived
replay and original signoff summaries. This is a replay from a pinned
routed checkpoint. Running the default stock workflow from RTL is a
separate build.

The P0 clean-checkout replay completed through post-route STA. Five
prepared views, four detailed-route views and two post-filler netlists
matched the recorded bytes. Setup, hold, slew, capacitance, fanout,
router DRC and antenna metrics matched exactly. The per-view hashes
and metrics are in `replay/physical-replay.json` in the bundle.

For exact-GDS verification, use the original GDS, LEF and logical
Verilog in `release-inputs/`. Set up Tiny Tapeout precheck dependencies
from the pinned support checkout, provide `info.yaml` and `LICENSE` to
the checker, and run its `precheck.py --gds /absolute/path/to/GDS --tech
ihp-sg13cmos5l`. The original local run streamed the extracted state
with native LibreLane from `OpenROAD.IRDropReport` through `Magic.WriteLEF`.
The strict LVS flow then invoked `Magic.SpiceExtraction` through
`Checker.LVS`, with `MAGIC_EXT_USE_GDS=true` and the exact released GDS
overriding the stream state's GDS. Netgen repeated the generated native
comparison with `-blackbox` removed and the original PDK reference
intact. The archived report and JSON both record a unique match with
zero mismatches. No byte-identity claim is made for a new stream-out.

The released design uses 357,816 µm² of pre-filler routed cells versus
370,622 µm² on `5b3303f`. Setup and hold margins at 50 MHz are
+5.435077 ns and +0.099608 ns across three extracted corners. Slew,
capacitance, fanout, router DRC, antenna and illegal-overlap counts are
zero. PDNSim found both supply grids connected and estimated 0.310 mV
VPWR and 0.214 mV VGND worst drops with modeled sources. No package
source-location model was used.
