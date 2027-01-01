"""Regenerate the submission firmware and replay it through the DUT pins."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


PROJECT = Path(__file__).resolve().parents[1]
PS2_SHA256 = "2c744ac19e102f196d3f130dbba422b21649bc5580198d1b28693742f769efbe"


def run(script, *args, env=None):
    return subprocess.run([sys.executable, str(PROJECT / "tools" / script), *map(str, args)],
                          cwd=PROJECT, env=env, check=True)


def replay(output):
    output.mkdir(parents=True)
    protocol = output / "ps2.protocol.json"
    compiled = output / "ps2.compiled.json"
    run("ps2.py", "--protocol-json", protocol)
    run("compile_protocol.py", protocol, compiled)
    records = json.loads(compiled.read_text(encoding="utf-8"))["writes"]
    words = [record["word"] for record in records]
    if len(words) != 81 or hashlib.sha256(bytes.fromhex("".join(words))).hexdigest() != PS2_SHA256:
        raise ValueError("PS/2 image differs from the verified instruction stream")
    (output / "ps2.hex").write_bytes(("\n".join(words) + "\n").encode("ascii"))

    invalid = output / "rejected.protocol.json"
    invalid.write_text(json.dumps({"steps": [{"op": "delay", "cycles": 2},
                                            {"op": "stop", "at_cycle": 1}]}), encoding="utf-8")
    invalid_output = output / "rejected.compiled.json"
    failed = subprocess.run([sys.executable, str(PROJECT / "tools/compile_protocol.py"),
                             str(invalid), str(invalid_output)], capture_output=True, text=True)
    if failed.returncode != 2 or "cannot execute exactly at cycle 1" not in failed.stderr or invalid_output.exists():
        raise RuntimeError("Compiler failed to reject the impossible one-cycle deadline")
    (output / "compiler-rejection.txt").write_text(failed.stderr, encoding="utf-8")

    trace = output / "ps2.trace.json"
    demos = output / "demos"
    run("demo.py", demos, "--simulate", env=dict(os.environ, WAVE_PS2_TRACE=str(trace)))
    generated = json.loads((demos / "manifest.json").read_text(encoding="utf-8"))
    expected = json.loads((PROJECT / "release/demo-manifest.json").read_text(encoding="utf-8"))
    if len(generated) != 18 or generated != expected:
        raise ValueError("Demo image manifest differs from the signed-off release")
    run("plot_ps2_trace.py", trace, output / "ps2-switch.svg")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="fresh directory for replay evidence")
    args = parser.parse_args()
    replay(args.output.resolve())


if __name__ == "__main__":
    main()
