"""Generate a finite, idle-high 8N1 UART program for the Wave Engine."""

import argparse
from pathlib import Path


def uart_source(payload, clock_hz=50_000_000, baud=115_200):
    if not 1 <= len(payload) <= 12:
        raise ValueError("program memory supports 1..12 UART bytes")
    if clock_hz <= 0 or baud <= 0 or not 2 * baud <= clock_hz <= 4097 * baud:
        raise ValueError("clock and baud must give 2..4097 clock cycles per bit")
    levels = [1]
    for byte in payload:
        levels.extend([0, *[(byte >> bit) & 1 for bit in range(8)], 1])

    lines = [f"# UART 8N1, {baud} baud at {clock_hz} Hz, TX on WAVE0"]
    previous_boundary = 0
    for index, level in enumerate(levels, 1):
        # Distribute fractional clock cycles across the frame.
        boundary = (index * clock_hz + baud // 2) // baud
        lines.append(f"SET {level}, {boundary - previous_boundary}")
        previous_boundary = boundary
    return "\n".join([*lines, "HALT", ""])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text", help="UTF-8 payload")
    parser.add_argument("output", type=Path)
    parser.add_argument("--clock-hz", type=int, default=50_000_000)
    parser.add_argument("--baud", type=int, default=115_200)
    args = parser.parse_args()
    try:
        program = uart_source(args.text.encode("utf-8"), args.clock_hz, args.baud)
    except ValueError as error:
        parser.error(str(error))
    args.output.write_text(program, encoding="ascii")


if __name__ == "__main__":
    main()
