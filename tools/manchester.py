"""Generate finite Manchester transmit and receive programs."""

import argparse
from pathlib import Path


def validate_timing(half_cycles):
    if not 8 <= half_cycles <= 1638:
        raise ValueError("half-period must be 8..1638 chip clocks")


def manchester_tx_source(payload, half_cycles=25):
    validate_timing(half_cycles)
    if not 1 <= len(payload) <= 6:
        raise ValueError("payload must contain 1..6 bytes")

    lines = [f"SET 1, {2 * half_cycles}", f"SET 0, {half_cycles}",
             f"SET 1, {half_cycles}"]
    for byte in payload:
        for bit in range(7, -1, -1):
            level = (byte >> bit) & 1
            lines.extend([f"SET {level}, {half_cycles}",
                          f"SET {1 - level}, {half_cycles}"])
    lines.extend([f"SET 1, {half_cycles}", "HALT", ""])
    return "\n".join(lines)


def manchester_rx_source(byte_count, half_cycles=25):
    validate_timing(half_cycles)
    if not 1 <= byte_count <= 6:
        raise ValueError("frame must contain 1..6 bytes")

    # Synchronize to the beginning of the low-high start symbol and
    # sample the center of every subsequent half-symbol.
    lines = ["WAIT_PIN 1, 2", f"WAIT_PIN 0, {2 * half_cycles + half_cycles // 2}"]
    for address in range(128 - 2 * byte_count, 128):
        lines.extend([f"SAMPLE {half_cycles}"] * 7)
        lines.extend([f"SAMPLE {half_cycles - 2}", f"STORE {address}"])
    lines.extend(["HALT", ""])
    return "\n".join(lines)


def manchester_decode(words):
    """Decode two captured words per byte, rejecting invalid symbol pairs."""
    if not 2 <= len(words) <= 12 or len(words) % 2:
        raise ValueError("expected two capture words per byte, for 1..6 bytes")

    bits = []
    for word in words:
        levels = [(word >> bit) & 1 for bit in range(2, 10)]
        for first, second in zip(levels[::2], levels[1::2]):
            if first == second:
                raise ValueError("Manchester symbol has no middle transition")
            bits.append(first)
    return bytes(sum(bit << (7 - index) for index, bit in enumerate(bits[start:start + 8]))
                 for start in range(0, len(bits), 8))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    tx = commands.add_parser("tx")
    tx.add_argument("payload", help="hexadecimal bytes")
    rx = commands.add_parser("rx")
    rx.add_argument("byte_count", type=int)
    for command in (tx, rx):
        command.add_argument("output", type=Path)
        command.add_argument("--half-cycles", type=int, default=25)
    args = parser.parse_args()
    try:
        if args.command == "tx":
            source = manchester_tx_source(bytes.fromhex(args.payload), args.half_cycles)
        else:
            source = manchester_rx_source(args.byte_count, args.half_cycles)
        args.output.write_text(source, encoding="ascii")
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
