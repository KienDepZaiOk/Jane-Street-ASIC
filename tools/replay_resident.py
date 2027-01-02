"""Generate the resident image and replay it with the prior verification suite."""

import argparse
import os
from pathlib import Path
import subprocess
import sys


PROJECT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    for option, default in (("uart-byte", "0xa6"), ("command", "0x52"), ("expected", "0x48"), ("mask", "0xff")):
        parser.add_argument(f"--{option}", default=default)
    parser.add_argument("--first", choices=("uart", "spi"), default="uart")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True)
    image = output / "resident.json"
    trace = output / "resident.trace.json"
    parameters = ["--uart-byte", args.uart_byte, "--command", args.command,
                  "--expected", args.expected, "--mask", args.mask, "--first", args.first]
    subprocess.run([sys.executable, "tools/resident_demo.py", image, *parameters], cwd=PROJECT, check=True)
    with (output / "resident-unit.log").open("w", encoding="utf-8") as log:
        subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "test", "-p", "test_resident_demo.py", "-v"],
                       cwd=PROJECT, stdout=log, stderr=subprocess.STDOUT, check=True)
    env = dict(os.environ, WAVE_RESIDENT_IMAGE=str(image), WAVE_RESIDENT_TRACE=str(trace))
    subprocess.run([sys.executable, "tools/replay_spi_trigger.py", output / "protocols"], cwd=PROJECT, env=env, check=True)
    subprocess.run([sys.executable, "tools/plot_resident.py", trace, output / "resident.svg"], cwd=PROJECT, check=True)


if __name__ == "__main__":
    main()
