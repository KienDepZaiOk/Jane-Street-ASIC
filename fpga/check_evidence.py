"""Verify the published FPGA samples and regenerate the annotated waveform."""

import argparse
import json
from pathlib import Path

from demo import board_figure, decode_case


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--svg", type=Path, help="save a fresh SVG after validation")
    args = parser.parse_args()
    source = args.directory
    cases = json.loads((source / "cases.json").read_text(encoding="utf-8"))
    captures = json.loads((source / "capture.json").read_text(encoding="utf-8"))
    readback = json.loads((source / "readback.json").read_text(encoding="utf-8"))
    if len(cases) != 20 or len(captures) != len(cases) or set(cases) != set(readback):
        raise ValueError("Unexpected FPGA case inventory")
    verified = []
    for (name, case), capture in zip(cases.items(), captures, strict=True):
        packed = bytes(capture["samples"])
        words = [int.from_bytes(packed[i:i + 4], "little") for i in range(0, len(packed), 4)]
        observed = decode_case(case, words, tuple(readback[name]))
        if json.loads(json.dumps(observed)) != capture:
            raise ValueError(f"Recorded fields differ from decoded samples in {name}")
        verified.append(observed)
    svg = board_figure(verified)
    if svg != (source / "capture.svg").read_text(encoding="utf-8"):
        raise ValueError("Annotated waveform does not match the recorded samples")
    if args.svg:
        args.svg.write_bytes(svg.encode("utf-8"))
    print(f"Verified {len(verified)} hardware captures, {sum(case['match'] for case in verified)} matches")


if __name__ == "__main__":
    main()
