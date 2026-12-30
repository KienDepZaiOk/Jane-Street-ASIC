#!/usr/bin/env bash
# Run the optional ECO from a bundled pre-ECO state. Leave the released GDS untouched.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${PDK_ROOT:?Set PDK_ROOT to the pinned IHP PDK revision directory}"
mode=${2:-prep}
case "$mode" in prep|route) ;; *) echo 'Expected prep or route' >&2; exit 2 ;; esac
python tt/tt_tool.py --pdk ihp-sg13cmos5l --create-user-config
mkdir -p src/runs
python tools/prepare_eco_state.py "$1" src/runs/p0-eco-input.json
flow=(librelane --container-no-tty --containerized --manual-pdk --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l)
"${flow[@]}" --run-tag p0-eco-prep --with-initial-state src/runs/p0-eco-input.json \
    --from Project.EdgeElectricalRepair --to Project.EdgeElectricalRepair \
    --override-config RUN_POST_GRT_DESIGN_REPAIR=true \
    --override-config PL_OPTIMIZE_MIRRORING=false src/config_edge_eco.json
if [[ $mode == route ]]; then
    "${flow[@]}" --run-tag p0-eco-route \
        --with-initial-state src/runs/p0-eco-prep/01-project-edgeelectricalrepair/state_out.json \
        --from OpenROAD.DetailedRouting --to OpenROAD.STAPostPNR \
        --override-config PL_OPTIMIZE_MIRRORING=false \
        --override-config DRT_SAVE_SNAPSHOTS=true src/config_merged.json
fi
