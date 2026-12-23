"""Validate the local release evidence and fresh clean-room verification results."""

import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from package_evidence import digest, verify, TOP, CASES


ARTIFACT_HASHES = {
    f"{TOP}.gds": "55fb92f3678617c6c6994b695da741697a110f664aaa5f0a4ad41b7e2b9d5fe9",
    f"{TOP}.lef": "e1b6b17d7bde8ba4c31c1d4098f0cd6e1df50d224b9b78670d8fe8e269a4941b",
    f"{TOP}.v": "4cffdb343cae9b28c86d96cb21e1b6d2709def0bbd8f3d083d11440fa887e6c5",
    f"{TOP}.def": "7873d2f1238f2f6e10aaf9da3e22a9baaa46995d1e591e1615c7f60bf83fe81b",
    f"{TOP}.pnl.v": "6425aa84b764b703e31bfdcba314a77ed2d3008becdcd0d123ed288ee8d506b4",
    f"{TOP}.synth.v": "d8291edff6006c53feff2fd0e6c371bbf05bb95f2e154c335a1b20b04cc21775",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def passing_tests(report):
    root = ET.parse(report).getroot()
    tests = root.findall(".//testcase")
    require(bool(tests), f"Missing tests: {report}")
    for test in tests:
        require(not any(test.find(kind) is not None for kind in ("error", "failure", "skipped")),
                f"Unsuccessful test: {test.get('name')}")
    names = [test.attrib["name"] for test in tests]
    require(len(names) == len(set(names)), f"Duplicate tests: {report}")
    return set(names)


def check_proofs(directory):
    for name in ("engine", "loader"):
        log = (directory / f"{name}.log").read_text(encoding="utf-8", errors="replace")
        require("Base case for induction length 2 proven." in log and
                "Induction step proven: SUCCESS!" in log, f"Proof failed: {name}")


def audit(evidence, fresh_demo, fresh_proofs):
    count = verify(evidence)
    for filename, expected in ARTIFACT_HASHES.items():
        require(digest(evidence / "artifacts" / filename) == expected, f"Artifact differs: {filename}")
    print(f"PASS: {count} evidence file hashes and six physical artifact hashes")

    tests = passing_tests(evidence / "regression/rtl-results.xml")
    require(len(tests) == 8, "Expected eight RTL tests")
    for stage in ("post-synth", "post-route"):
        names = set()
        for case in CASES:
            result = passing_tests(evidence / f"regression/{stage}/{case}.xml")
            require(len(result) == 1 and not names & result, f"Incomplete or duplicate {stage} case")
            names.update(result)
        require(names == tests, f"Gate test list differs in {stage}")
    require(passing_tests(evidence / "demonstrations/rtl-results.xml") == tests, "Archived replay differs")
    require(passing_tests(fresh_demo / "rtl-results.xml") == tests, "Clean-room RTL replay differs")
    print("PASS: eight tests per archived RTL/gate stage and fresh image replay")

    expected_prechecks = {"KLayout pin label overlapping drawing", "KLayout SG13CMOS5L DRC",
                          "KLayout zero area", "KLayout Checks", "Pin check", "Boundary check",
                          "Layer check", "Cell name check", "Analog pin check", "Verilog syntax check"}
    require(passing_tests(evidence / "precheck/results.xml") == expected_prechecks, "Precheck differs")
    for name in ("drc_pin_label.xml", "drc_sg13cmos5l.xml", "drc_zero_area.xml"):
        require(not ET.parse(evidence / "precheck" / name).findall(".//items/item"), f"DRC markers in {name}")
    lvs = json.loads((evidence / "lvs/state.json").read_text(encoding="utf-8"))["metrics"]
    counters = [value for key, value in lvs.items() if key.startswith("design__lvs_")]
    require(len(counters) == 7 and all(value == 0 for value in counters), "LVS mismatch")
    require("Circuits match uniquely" in (evidence / "lvs/lvs.netgen.rpt").read_text(encoding="utf-8"), "LVS verdict missing")
    print("PASS: ten prechecks, zero DRC markers, unique LVS match")

    route = json.loads((evidence / "physical/routed-state.json").read_text(encoding="utf-8"))["metrics"]
    timing = json.loads((evidence / "physical/timing-state.json").read_text(encoding="utf-8"))["metrics"]
    require(route["design__instance__area"] == 392300 and route["route__drc_errors"] == 0
            and route["route__antenna_violation__count"] == 0, "Routing baseline differs")
    require(abs(timing["timing__setup__ws"] - 8.30724224034575) < 1e-9 and
            abs(timing["timing__hold__ws"] - 0.128958070094821) < 1e-9, "Timing baseline differs")
    print("PASS: routed area and extracted timing match at 50 MHz")

    check_proofs(evidence / "formal")
    check_proofs(fresh_proofs)
    require("proof did fail" in (evidence / "formal/negative-control.log").read_text(encoding="utf-8"),
            "Negative-control counterexample verdict missing")
    manifest = evidence / "demonstrations/manifest.json"
    require(digest(manifest) == digest(fresh_demo / "manifest.json"), "Demo manifest not reproducible")
    examples = json.loads(manifest.read_text(encoding="utf-8"))
    require(len(examples) == 18, "Expected eighteen demo programs")
    for example in examples:
        for filename, checksum in example["sha256"].items():
            require(digest(fresh_demo / filename) == digest(evidence / "demonstrations" / filename) == checksum,
                    f"Demo file differs: {filename}")
    print("PASS: two fresh and two archived induction proofs, negative control, 18 exact demos")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("fresh_demo", type=Path)
    parser.add_argument("fresh_proofs", type=Path)
    args = parser.parse_args()
    audit(args.evidence, args.fresh_demo, args.fresh_proofs)


if __name__ == "__main__":
    main()
