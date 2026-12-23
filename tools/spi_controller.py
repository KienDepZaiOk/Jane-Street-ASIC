"""Generate a full-duplex, MSB-first SPI controller program."""

import argparse
from pathlib import Path

SPI_CS_N, SPI_SCK, SPI_MOSI = 1, 2, 4
MEMORY_WORDS = 128


def spi_source(payload, mode=0, half_cycles=25):
    # Three instructions per bit, one store and result word per byte,
    # plus four instructions for select setup, release, and halt.
    if not 1 <= len(payload) <= 4:
        raise ValueError("program memory supports 1..4 SPI bytes")
    if not 0 <= mode <= 3:
        raise ValueError("SPI mode must be 0..3")
    if not 6 <= half_cycles <= 4097:
        raise ValueError("SPI half-period must be 6..4097 clock cycles")

    idle = SPI_SCK if mode & 2 else 0
    active = idle ^ SPI_SCK
    cpha = mode & 1
    mosi = [SPI_MOSI if byte & (1 << bit) else 0
            for byte in payload for bit in range(7, -1, -1)]
    first_data = 0 if cpha else mosi[0]
    instructions = [
        f"# SPI mode {mode}, {half_cycles} clocks per half-period",
        f"SET {SPI_CS_N | idle}, {half_cycles}",
        f"SET {idle | first_data}, {half_cycles}",
    ]
    for index, data in enumerate(mosi):
        end_of_byte = index % 8 == 7
        # STORE takes two clocks. Pay for it within the idle half-period.
        tail = half_cycles - (2 if end_of_byte else 0)
        if cpha:
            instructions.extend([
                f"SET {active | data}, {half_cycles}",
                f"SET {idle | data}, 2",
                f"SAMPLE {tail - 2}",
            ])
        else:
            next_data = mosi[index + 1] if index + 1 < len(mosi) else data
            instructions.extend([
                f"SET {active | data}, 2",
                f"SAMPLE {half_cycles - 2}",
                f"SET {idle | next_data}, {tail}",
            ])
        if end_of_byte:
            instructions.append(f"STORE {MEMORY_WORDS - len(payload) + index // 8}")
    instructions.extend([f"SET {SPI_CS_N | idle}, 2", "HALT"])
    return "\n".join([*instructions, ""])


def spi_result_byte(word):
    """Decode a word read from a result slot into an MSB-first SPI byte."""
    sampled = (word >> 2) & 0xFF
    return int(f"{sampled:08b}"[::-1], 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("payload", help="one to four bytes in hexadecimal")
    parser.add_argument("output", type=Path)
    parser.add_argument("--mode", type=int, default=0)
    parser.add_argument("--half-cycles", type=int, default=25)
    args = parser.parse_args()
    try:
        program = spi_source(bytes.fromhex(args.payload), args.mode, args.half_cycles)
    except ValueError as error:
        parser.error(str(error))
    args.output.write_text(program, encoding="ascii")


if __name__ == "__main__":
    main()
