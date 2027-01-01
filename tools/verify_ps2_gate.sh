#!/usr/bin/env bash
# Use the original P0 gate netlist in a fresh simulator directory.
set -euo pipefail
if [[ $# != 2 ]]; then echo 'Usage: verify_ps2_gate.sh RUN_DIRECTORY TEST_FILTER' >&2; exit 2; fi
: "${PDK_ROOT:?Set PDK_ROOT to the pinned CMOS5L installation}"
project=$(cd "$(dirname "$0")/.." && pwd)
mkdir "$1"
out=$(cd "$1" && pwd)
mkdir "$out/test" "$out/tools"
cp "$project"/test/{Makefile,tb.v,test.py,ps2_peer.py,functional_cells.py} "$out/test/"
cp "$project"/tools/*.py "$out/tools/"
(cd "$project/release-inputs" && sha256sum -c SHA256SUMS)
cp "$project/release-inputs/tt_um_janestreet_wave_engine.v" "$out/test/gate_level_netlist.v"
cd "$out/test"
export WAVE_PS2_TRACE="$out/ps2.json"
printf -v filter '%q' "$2"
make GATES=yes FST=-none COCOTB_TEST_FILTER="$filter" > "$out/tests.log" 2>&1
python -m cocotb_tools.check_results results.xml
python -c 'import xml.etree.ElementTree as e; assert any(t.find("skipped") is None for t in e.parse("results.xml").iter("testcase"))'
