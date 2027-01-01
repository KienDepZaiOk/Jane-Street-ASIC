"""Compile a one-byte, masked SPI trigger for the frozen Wave Engine."""

import argparse
import json
from pathlib import Path

from compile_protocol import compile_protocol
from spi_controller import SPI_CS_N, SPI_MOSI, SPI_SCK


TRIGGER = 8  # WAVE3
RESULT, GUARD = 127, 126


def trigger_protocol(command, expected, mask, mode=0, half_cycles=25):
    for name, value, low, high in (
        ("command", command, 0, 255), ("expected", expected, 0, 255), ("mask", mask, 1, 255),
        ("mode", mode, 0, 3), ("half_cycles", half_cycles, 6, 4097),
    ):
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"{name} must be an integer in {low}..{high}")

    half = half_cycles
    idle = SPI_SCK if mode & 2 else 0
    mosi = [SPI_MOSI if command & (0x80 >> bit) else 0 for bit in range(8)]
    first_checked = next(bit for bit in range(8) if mask & (0x80 >> bit))
    release = 18 * half
    steps = []

    def set_pins(pins, cycles, at, label=None):
        step = {"op": "set", "pins": pins, "cycles": cycles, "at_cycle": at}
        if label:
            step["label"] = label
        steps.append(step)

    def capture(index, at, destination=None):
        steps.append({"op": "capture", "input": "ui[3]", "cycles": half - (4 if destination else 2),
                      "at_cycle": at})
        if destination:
            expected_bit = int(bool(expected & (0x80 >> index)))
            steps.append({"op": "branch", "level": 1 - expected_bit, "target": destination})

    def finish(matched):
        set_pins(SPI_CS_N | idle | (TRIGGER if matched else 0), 2, release,
                 None if matched else "miss_8")
        steps.append({"op": "save", "result": "reply"})
        steps.append({"op": "delay", "cycles": 4})
        set_pins(SPI_CS_N | idle, 2, release + 8)
        steps.append({"op": "stop", "at_cycle": release + 10})

    set_pins(SPI_CS_N | idle, half, 0)
    set_pins(idle | (0 if mode & 1 else mosi[0]), half, half)
    # A mismatch transfers control to a forward copy of the remaining waveform.
    # Both paths still sample all eight bits and store the entire response.
    for matched in (True, False):
        for index, data in enumerate(mosi):
            leading = (2 + 2 * index) * half
            trailing = leading + half
            active = (idle ^ SPI_SCK) | data
            check = matched and bool(mask & (0x80 >> index))
            if mode & 1:
                if not matched and index <= first_checked:
                    continue
                set_pins(active, half, leading, None if matched else f"miss_{index}")
                set_pins(idle | data, 2, trailing)
                capture(index, trailing + 2, f"miss_{index + 1}" if check else None)
            else:
                if not matched and index < first_checked:
                    continue
                if matched or index > first_checked:
                    set_pins(active, 2, leading)
                    capture(index, leading + 2, f"miss_{index}" if check else None)
                next_data = mosi[min(index + 1, 7)]
                set_pins(idle | next_data, half, trailing, None if matched else f"miss_{index}")
        finish(matched)

    return {"steps": steps, "max_controlled_cycles": release + 10,
            "data": {"guard": {"address": GUARD, "word": 0x56A309}},
            "results": {"reply": {"address": RESULT, "initial": 0xFFFFFF}}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    for option in ("command", "expected", "mask"):
        parser.add_argument(f"--{option}", required=True, type=lambda value: int(value, 0))
    parser.add_argument("--mode", type=int, default=0)
    parser.add_argument("--half-cycles", type=int, default=25)
    parser.add_argument("--protocol-json", action="store_true")
    args = parser.parse_args()
    try:
        protocol = trigger_protocol(args.command, args.expected, args.mask, args.mode, args.half_cycles)
        image = protocol if args.protocol_json else compile_protocol(protocol)
        args.output.write_text(json.dumps(image, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
