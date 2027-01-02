"""Build one load image with independently launchable SPI and UART firmware."""

import argparse
import json
from pathlib import Path

from assemble import assemble
from compile_protocol import compile_protocol
from spi_trigger import trigger_protocol
from uart_tx import uart_source


UART_START = 80
UART_BAUD = 1_000_000
SPI_HALF = 25
LAUNCHES = 100


def resident_image(uart_byte=0xa6, command=0x52, expected=0x48, mask=0xff, first="uart", *, uart_address=UART_START):
    if type(uart_byte) is not int or not 0 <= uart_byte <= 255:
        raise ValueError("UART byte must be in 0..255")
    if first not in ("uart", "spi"):
        raise ValueError("first must be uart or spi")
    if type(uart_address) is not int or not 0 <= uart_address < 128:
        raise ValueError("UART entry must be in 0..127")
    spi = compile_protocol(trigger_protocol(command, expected, mask, half_cycles=SPI_HALF))
    code = assemble(uart_source(bytes([uart_byte]), baud=UART_BAUD))
    if code[-1] != 0 or any(word >> 20 != 1 for word in code[:-1]):
        raise ValueError("UART placement requires a straight SET sequence ending in HALT")
    occupied = {record["address"]: record["word"] for record in spi["writes"]}
    uart_slots = range(uart_address, uart_address + len(code))
    if uart_slots.stop > 128 or occupied.keys() & set(uart_slots):
        raise ValueError("UART placement overlaps SPI code or reserved slots, or exceeds memory")
    occupied.update((address, f"{word:06x}") for address, word in zip(uart_slots, code, strict=True))
    order = (first, "spi" if first == "uart" else "uart")
    return {
        "clock_hz": 50_000_000,
        "programs": {
            "uart": {"entry": uart_address, "words": len(code), "byte": uart_byte, "baud": UART_BAUD},
            "spi": {"entry": 0, "words": spi["memory"]["code_words"], "command": command,
                    "expected": expected, "mask": mask, "mode": 0, "half_cycles": SPI_HALF},
        },
        "data": spi["memory"]["data"],
        "results": spi["memory"]["results"],
        "occupied_words": len(occupied),
        "free_words": 128 - len(occupied),
        "plan": list(order) * (LAUNCHES // 2),
        "writes": [{"address": address, "word": word} for address, word in sorted(occupied.items())],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    for option, default in (("uart-byte", 0xa6), ("command", 0x52), ("expected", 0x48), ("mask", 0xff)):
        parser.add_argument(f"--{option}", type=lambda value: int(value, 0), default=default)
    parser.add_argument("--first", choices=("uart", "spi"), default="uart")
    args = parser.parse_args()
    try:
        image = resident_image(args.uart_byte, args.command, args.expected, args.mask, args.first)
        args.output.write_text(json.dumps(image, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
