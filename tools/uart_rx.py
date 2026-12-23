"""Generate a finite 8N1 UART receive program for the Wave Engine."""

import argparse
from pathlib import Path


def uart_rx_source(frame_count, clock_hz=50_000_000, baud=115_200):
    # Each frame uses thirteen instructions and one result word.
    if not 1 <= frame_count <= 9:
        raise ValueError("program memory supports 1..9 received UART frames")
    if baud <= 0 or not 16 * baud <= clock_hz <= 4097 * baud:
        raise ValueError("clock and baud must give 16..4097 clock cycles per bit")

    centers = [
        ((2 * bit + 1) * clock_hz + baud) // (2 * baud)
        for bit in range(10)
    ]
    lines = [f"# Receive {frame_count} UART 8N1 frames at {baud} baud"]
    for address in range(128 - frame_count, 128):
        # Require idle high before accepting a start.
        lines.extend(["WAIT_PIN 1, 2", f"WAIT_PIN 0, {centers[0]}"])
        for first, second in zip(centers, centers[1:]):
            lines.append(f"SAMPLE {second - first}")
        lines.extend(["SAMPLE 2", f"STORE {address}"])
    return "\n".join([*lines, "HALT", ""])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frames", type=int)
    parser.add_argument("output", type=Path)
    parser.add_argument("--clock-hz", type=int, default=50_000_000)
    parser.add_argument("--baud", type=int, default=115_200)
    args = parser.parse_args()
    try:
        program = uart_rx_source(args.frames, args.clock_hz, args.baud)
    except ValueError as error:
        parser.error(str(error))
    args.output.write_text(program, encoding="ascii")


if __name__ == "__main__":
    main()
