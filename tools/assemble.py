"""Assemble Wave Engine source to one 24-bit hexadecimal word per line."""

import argparse
from pathlib import Path
import re


def number(text, minimum, maximum):
    value = int(text, 0)
    if not minimum <= value <= maximum:
        raise ValueError(f"{text} is outside {minimum}..{maximum}")
    return value


def destination_address(text, labels):
    return labels[text] if text in labels else number(text, 0, 127)


def encode(opcode, args, labels):
    if opcode == "HALT" and not args:
        return 0
    if opcode == "SET" and len(args) == 2:
        pins = number(args[0], 0, 63)
        duration = number(args[1], 2, 4097)
        return 0x100000 | ((duration - 2) << 8) | pins
    if opcode == "WAIT" and len(args) == 1:
        duration = number(args[0], 2, 4097)
        return 0x200000 | ((duration - 2) << 8)
    if opcode == "JUMP" and len(args) == 1:
        destination = destination_address(args[0], labels)
        return 0x300000 | destination
    if opcode == "WAIT_PIN" and len(args) in (2, 3):
        level = number(args[0], 0, 1)
        duration = number(args[1], 2, 4097)
        source = number(args[2], 0, 2) if len(args) == 3 else 0
        return 0x400000 | ((duration - 2) << 8) | (source << 1) | level
    if opcode == "SAMPLE" and len(args) in (1, 2):
        duration = number(args[0], 2, 4097)
        source = number(args[1], 0, 2) if len(args) == 2 else 0
        return 0x500000 | ((duration - 2) << 8) | (source << 1)
    if opcode == "STORE" and len(args) == 1:
        return 0x600000 | number(args[0], 0, 127)
    if opcode == "OD" and len(args) == 2:
        mask = number(args[0], 0, 3)
        duration = number(args[1], 2, 4097)
        return 0x700000 | ((duration - 2) << 8) | mask
    if opcode == "BRANCH_SAMPLE" and len(args) == 2:
        level = number(args[0], 0, 1)
        return 0x800000 | (level << 7) | destination_address(args[1], labels)
    raise ValueError(f"invalid instruction or operand count for {opcode}")


def assemble(source):
    labels = {}
    instructions = []
    for line_number, raw_line in enumerate(source.splitlines(), 1):
        line = raw_line.partition("#")[0].strip()
        label, separator, remainder = line.partition(":")
        if separator:
            label = label.strip()
            if not re.fullmatch(r"[A-Za-z_]\w*", label) or label in labels:
                raise ValueError(f"line {line_number}: invalid or duplicate label {label!r}")
            if len(instructions) == 128:
                raise ValueError(f"line {line_number}: label falls outside program memory")
            labels[label] = len(instructions)
            line = remainder.strip()
        if line:
            if len(instructions) == 128:
                raise ValueError(f"line {line_number}: program exceeds 128 words")
            instructions.append((line_number, line.replace(",", " ").split()))

    words = []
    for line_number, (opcode, *args) in instructions:
        try:
            words.append(encode(opcode.upper(), args, labels))
        except ValueError as error:
            raise ValueError(f"line {line_number}: {error}") from error
    if not words:
        raise ValueError("program is empty")
    return words


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        words = assemble(args.source.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    args.output.write_text("".join(f"{word:06x}\n" for word in words), encoding="ascii")


if __name__ == "__main__":
    main()
