"""Replay P4 firmware, the independent checker and the full P3 protocol suite."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


PROJECT = Path(__file__).resolve().parents[1]


def python(*args, env=None, stdout=None):
    subprocess.run([sys.executable, *map(str, args)], cwd=PROJECT, env=env,
                   stdout=stdout, stderr=subprocess.STDOUT if stdout else None, check=True)


def replay(output):
    output.mkdir(parents=True)
    for name in ("test_compile_protocol", "test_isa_timing_reference"):
        with (output / f"{name}.log").open("w", encoding="utf-8") as log:
            python("-m", "unittest", "discover", "-s", "test", "-p", f"{name}.py", "-v", stdout=log)
    trace = output / "spi-trigger.json"
    env = dict(os.environ, WAVE_SPI_TRIGGER_TRACE=str(trace))
    env.pop("WAVE_SPI_TRIGGER_MODE", None)
    python("tools/replay_submission.py", output / "protocols", env=env)
    python("tools/plot_spi_trigger.py", trace, output / "spi-trigger.svg")

    cases = json.loads(trace.read_text(encoding="utf-8"))
    selected = [next(case for case in cases if case["mode"] == 0 and case["mask"] == mask)
                for mask in (255, 165)]
    for case in selected:
        parameters = ["--command", str(case["command"]), "--expected", str(case["expected"]),
                      "--mask", str(case["mask"]), "--mode", str(case["mode"]),
                      "--half-cycles", str(case["half_cycles"])]
        prefix = f"predicate-{case['mask']:02x}"
        description = output / f"{prefix}.protocol.json"
        image = output / f"{prefix}.compiled.json"
        python("tools/spi_trigger.py", description, *parameters, "--protocol-json")
        python("tools/compile_protocol.py", description, image)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="fresh directory for replay evidence")
    args = parser.parse_args()
    replay(args.output.resolve())


if __name__ == "__main__":
    main()
