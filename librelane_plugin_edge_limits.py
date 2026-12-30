"""Use extracted STA feedback for a bounded reroute experiment."""

from pathlib import Path

from librelane.steps import Step
from librelane.steps.openroad import RepairDesignPostGRT


@Step.factory.register()
class EdgeElectricalRepair(RepairDesignPostGRT):
    id = "Project.EdgeElectricalRepair"
    name = "Repair extracted slew, capacitance and fanout violations"

    def get_script_path(self):
        return str(Path(__file__).with_name("src") / "edge-eco-repair.tcl")
