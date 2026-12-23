"""Collect the verified local ASIC artifacts and evidence into a hashed package."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil


DESIGN_REVISION = "ca53f79ecbe93ab850726c63f7c2bc42b96608fd"
TOP = "tt_um_janestreet_wave_engine"
CASES = ("dshot", "i2c", "loader", "manchester", "random", "spi", "uart-host", "uart-rx")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def evidence_files(root):
    for suffix in ("gds", "lef", "v"):
        name = f"{TOP}.{suffix}"
        yield f"artifacts/{name}", f"runs/current-checkpoint/artifacts/{name}"
    yield f"artifacts/{TOP}.def", f"runs/i2c/final/def/{TOP}.def"
    yield f"artifacts/{TOP}.pnl.v", f"src/runs/current-lvs/final/pnl/{TOP}.pnl.v"
    yield f"artifacts/{TOP}.synth.v", f"runs/i2c/06-yosys-synthesis/{TOP}.nl.v"
    yield "physical/routed-state.json", "runs/i2c/44-openroad-detailedrouting/state_out.json"
    yield "physical/timing-state.json", "runs/i2c/55-openroad-stapostpnr/state_out.json"
    yield "physical/resolved.json", "runs/i2c/resolved.json"
    yield "physical/rebuild-metrics.json", "src/runs/current-rebuild/final/metrics.json"
    for filename in ("drc_pin_label.xml", "drc_sg13cmos5l.xml", "drc_zero_area.xml", "results.md", "results.xml"):
        yield f"precheck/{filename}", f"runs/current-checkpoint/support/precheck/reports/{filename}"
    yield "precheck/run.log", "runs/current-checkpoint/precheck.log"
    for filename in ("lvs.netgen.json", "lvs.netgen.rpt"):
        yield f"lvs/{filename}", f"src/runs/current-lvs/03-netgen-lvs/reports/{filename}"
    yield "lvs/state.json", "src/runs/current-lvs/04-checker-lvs/state_out.json"
    yield "lvs/run.log", "runs/current-lvs/lvs.log"
    for filename in ("compare-gds.py", "run-lvs.sh", "run-rebuild.sh", "rebuild.log"):
        yield f"reproducibility/{filename}", f"runs/current-lvs/{filename}"
    for filename in ("engine.log", "loader.log"):
        yield f"formal/{filename}", f"runs/dshot-regression/proofs/{filename}"
    yield "formal/negative-control.log", "runs/formal-verification/negative-control/mutant.log"
    for filename in ("rtl-results.xml", "rtl.log"):
        yield f"regression/{filename}", f"runs/dshot-regression/{filename}"
    for stage in ("post-synth", "post-route"):
        for case in CASES:
            source = f"runs/dshot-regression/{stage}/{case}"
            yield f"regression/{stage}/{case}.xml", f"{source}/test/results.xml"
            yield f"regression/{stage}/{case}.log", f"{source}/tests.log"
    yield "regression/gate-test.py", "runs/dshot-regression/post-route/dshot/test/test.py"
    demo_dir = root / "runs/competition-demo"
    manifest = json.loads((demo_dir / "manifest.json").read_text(encoding="utf-8"))
    for example in manifest:
        for filename in example["sha256"]:
            yield f"demonstrations/{filename}", f"runs/competition-demo/{filename}"
    for filename in ("manifest.json", "rtl-results.xml", "rtl.log"):
        yield f"demonstrations/{filename}", f"runs/competition-demo/{filename}"


def package(root, output):
    # Check all inputs before creating a new package; never overwrite one.
    sources = list(evidence_files(root))
    for _, origin in sources:
        if not (root / origin).is_file():
            raise FileNotFoundError(root / origin)
    output.mkdir(parents=True, exist_ok=False)
    entries = []
    for destination, origin in sorted(sources):
        source = root / origin
        target = output / destination
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        checksum = digest(target)
        if checksum != digest(source):
            raise ValueError(f"Copy hash differs: {origin}")
        entries.append({"path": destination, "source": origin,
                        "bytes": target.stat().st_size, "sha256": checksum})
    manifest = {"design_revision": DESIGN_REVISION, "files": entries}
    (output / "manifest.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode("utf-8"))
    return len(entries)


def verify(output):
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    if manifest["design_revision"] != DESIGN_REVISION:
        raise ValueError("Unexpected physical design revision")
    expected = set()
    for entry in manifest["files"]:
        relative = Path(entry["path"])
        if relative.is_absolute() or ".." in relative.parts or relative in expected:
            raise ValueError(f"Invalid manifest path: {relative}")
        expected.add(relative)
        path = output / relative
        if path.stat().st_size != entry["bytes"] or digest(path) != entry["sha256"]:
            raise ValueError(f"Evidence hash mismatch: {relative}")
    actual = {path.relative_to(output) for path in output.rglob("*") if path.is_file()}
    if actual != expected | {Path("manifest.json")}:
        raise ValueError("Evidence package has unexpected or missing files")
    return len(expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    if not args.verify:
        count = package(Path(__file__).resolve().parents[1], output)
        print(f"Packaged {count} files in {output}")
    print(f"Verified {verify(output)} evidence files")


if __name__ == "__main__":
    main()
