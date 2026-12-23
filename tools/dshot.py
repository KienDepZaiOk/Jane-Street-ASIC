"""Generate non-inverted DShot150/300/600 programs for the 50 MHz engine."""

import argparse
from fractions import Fraction
from pathlib import Path


CLOCK_HZ = 50_000_000
RATES = (150, 300, 600)


def bit_period(rate):
    if rate not in RATES:
        raise ValueError("DShot rate must be 150, 300 or 600 kbit/s")
    return Fraction(CLOCK_HZ, rate * 1000)


def dshot_frame(value, telemetry=False):
    if not 0 <= value <= 2047:
        raise ValueError("DShot value must be 0..2047")
    payload = (value << 1) | int(bool(telemetry))
    checksum = (payload ^ (payload >> 4) ^ (payload >> 8)) & 15
    return (payload << 4) | checksum


def dshot_tx_source(value, rate=600, telemetry=False):
    period = bit_period(rate)
    packet = dshot_frame(value, telemetry)
    # Establish idle low before sending and hold it after the frame.
    lines = ["SET 0, 500"]
    for index in range(16):
        bit = (packet >> (15 - index)) & 1
        duration = round((index + 1) * period) - round(index * period)
        high = round(period * Fraction(3, 4 if bit else 8))
        lines.extend([f"SET 1, {high}", f"SET 0, {duration - high}"])
    lines.extend(["WAIT 500", "HALT", ""])
    return "\n".join(lines)


def dshot_rx_source(rate=600):
    center = round(bit_period(rate) / 2)
    lines = ["WAIT_PIN 0, 2"]
    for address in (126, 127):
        for _ in range(8):
            # Resynchronize to every rising edge. The midpoint is after a
            # zero pulse and before a one pulse; wait for low before rearming.
            lines.extend([f"WAIT_PIN 1, {center}", "SAMPLE 2", "WAIT_PIN 0, 2"])
        lines.append(f"STORE {address}")
    lines.extend(["HALT", ""])
    return "\n".join(lines)


def dshot_decode(words):
    """Validate a captured non-inverted frame and return (value, telemetry)."""
    if len(words) != 2 or any(not 0 <= word < 1024 for word in words):
        raise ValueError("expected two 10-bit capture words")
    packet = 0
    for word in words:
        for bit in range(2, 10):
            packet = (packet << 1) | ((word >> bit) & 1)
    value, telemetry = packet >> 5, bool(packet & 16)
    if packet != dshot_frame(value, telemetry):
        raise ValueError("DShot checksum mismatch")
    return value, telemetry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    tx = commands.add_parser("tx")
    tx.add_argument("value", type=lambda value: int(value, 0))
    tx.add_argument("--telemetry", action="store_true")
    rx = commands.add_parser("rx")
    for command in (tx, rx):
        command.add_argument("output", type=Path)
        command.add_argument("--rate", type=int, choices=RATES, default=600)
    args = parser.parse_args()
    try:
        source = (dshot_tx_source(args.value, args.rate, args.telemetry)
                  if args.command == "tx" else dshot_rx_source(args.rate))
        args.output.write_text(source, encoding="ascii")
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
