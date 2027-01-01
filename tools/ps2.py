"""Build a bounded PS/2 host command/reply program for the Wave Engine."""

import argparse
import json
from pathlib import Path

from compile_protocol import compile_protocol

ACK, START_BIT, REPLY = 125, 126, 127


def ps2_protocol(command=0xEE):
    if not 0 <= command <= 255:
        raise ValueError("command must fit in a byte")
    bits = [(command >> bit) & 1 for bit in range(8)]
    parity = 1 ^ (sum(bits) & 1)
    def drive(low, cycles=2):
        return {"op": "drive", "low": low, "cycles": cycles}

    def clock(level, cycles=2):
        return {"op": "await", "level": level, "cycles": cycles, "input": "uio[1]"}

    data_high = {"op": "await", "level": 1, "cycles": 2, "input": "uio[0]"}
    capture = {"op": "capture", "cycles": 2, "input": "uio[0]"}
    abort_if_high = {"op": "branch", "level": 1, "target": "done"}
    steps = [drive(0), clock(1), data_high, drive(2, 3000), {"op": "delay", "cycles": 3000},
             drive(3, 10), drive(1), clock(1)]
    for bit in [*bits, parity, 1]:
        steps.extend([clock(0, 6), drive(1 - bit), clock(1)])
    steps.extend([clock(0, 6), capture, {"op": "save", "result": "ack"}, abort_if_high,
                  clock(1), data_high])
    for index in range(11):
        steps.extend([clock(0, 6), capture])
        if index == 0:
            steps.extend([{"op": "save", "result": "start"}, abort_if_high])
        steps.append(clock(1))
    steps.extend([{"op": "save", "result": "reply"}, {"op": "stop", "label": "done"}])
    return {"steps": steps, "results": {"ack": {"address": ACK}, "start": {"address": START_BIT},
                                       "reply": {"address": REPLY}}}


def ps2_image(command=0xEE):
    return compile_protocol(ps2_protocol(command))


def decode_reply(word):
    """Check the captured reply in host software after the engine halts."""
    if not 0 <= word < 1024 or not word & 0x200:
        raise ValueError("missing or invalid stop bit")
    if (word & 0x1FF).bit_count() % 2 != 1:
        raise ValueError("invalid odd parity")
    return word & 0xFF


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--command", type=lambda word: int(word, 0), default=0xEE)
    parser.add_argument("--protocol-json", action="store_true", help="write compiler input JSON instead of HEX")
    args = parser.parse_args()
    try:
        if args.protocol_json:
            contents = json.dumps(ps2_protocol(args.command), indent=2) + "\n"
        else:
            contents = "".join(f"{record['word']}\n" for record in ps2_image(args.command)["writes"])
        args.output.write_text(contents, encoding="ascii")
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
