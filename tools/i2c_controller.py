"""Generate single-byte I²C controller transfers using open-drain I/O."""

import argparse
from pathlib import Path

SDA, SCL = 1, 2
SDA_INPUT, SCL_INPUT = 1, 2


def i2c_source(address, operation, data=None, frequency=100_000, clock_hz=50_000_000):
    if not 0x08 <= address <= 0x77:
        raise ValueError("address must be an unreserved 7-bit I2C address")
    if operation not in ("write", "read", "repeated-read"):
        raise ValueError("operation must be write, read, or repeated-read")
    if operation == "write" and (data is None or not 0 <= data <= 255):
        raise ValueError("write requires one data byte")
    if operation != "write" and data is not None:
        raise ValueError("read operations do not accept a data byte")
    if frequency not in (100_000, 400_000) or clock_hz <= 0:
        raise ValueError("use standard-mode (100 kHz) or fast-mode (400 kHz)")

    period = (clock_hz + frequency - 1) // frequency
    # Fast-mode requires a low time of at least 1.3 us; standard-mode 4.7 us.
    low_ns = 4700 if frequency == 100_000 else 1300
    low = max(period // 2, (clock_hz * low_ns + 999_999_999) // 1_000_000_000)
    high = period - low
    if not 2 <= low <= 4097 or not 11 <= high <= 4097:
        raise ValueError("clock frequency cannot represent this I2C timing")

    # Two fetch/execute clocks plus one synchronization clock precede WAIT_PIN's
    # high-time delay after SCL is released. Stretching extends that interval.
    high_delay = high - 3
    midpoint = high_delay // 2
    if high_delay - midpoint - 4 < 2:
        raise ValueError("clock frequency leaves too little time for ACK handling")
    lines = [f"# I2C {operation}, {frequency} Hz, 7-bit address {address:#04x}"]

    def drive(mask, cycles):
        lines.append(f"OD {mask}, {cycles}")

    def wait_high(source, cycles):
        lines.append(f"WAIT_PIN 1, {cycles}, {source}")

    def clock_bit(data_mask, sample=False, ack_address=None):
        drive(SCL | data_mask, low)
        drive(data_mask, 2)
        if sample:
            wait_high(SCL_INPUT, midpoint)
            tail = high_delay - midpoint - (4 if ack_address is not None else 0)
            lines.append(f"SAMPLE {tail}, {SDA_INPUT}")
            if ack_address is not None:
                lines.extend([f"STORE {ack_address}", "BRANCH_SAMPLE 1, stop"])
        else:
            wait_high(SCL_INPUT, high_delay)

    def transmit(byte, ack_address):
        for bit in range(7, -1, -1):
            clock_bit(0 if byte & (1 << bit) else SDA)
        clock_bit(0, sample=True, ack_address=ack_address)

    def receive():
        for _ in range(8):
            clock_bit(0, sample=True)
        clock_bit(0)  # Controller NACK terminates the one-byte read.
        lines.append("STORE 127")

    drive(0, 2)
    wait_high(SCL_INPUT, 2)
    wait_high(SDA_INPUT, low)
    drive(SDA, high)  # START

    if operation == "read":
        transmit((address << 1) | 1, 126)
        receive()
    else:
        transmit(address << 1, 125)
        if operation == "write":
            transmit(data, 126)
        else:
            drive(SCL, low)
            drive(0, 2)
            wait_high(SCL_INPUT, high_delay)
            wait_high(SDA_INPUT, 2)
            drive(SDA, high)  # Repeated START, without an intervening STOP.
            transmit((address << 1) | 1, 126)
            receive()

    lines.append("stop:")
    drive(SCL | SDA, low)
    drive(SDA, 2)
    wait_high(SCL_INPUT, high_delay)
    drive(0, low)  # STOP and bus-free interval.
    lines.append("HALT")
    return "\n".join([*lines, ""])


def i2c_result_byte(word):
    """Decode the eight most recent MSB-first samples in a memory word."""
    return int(f"{(word >> 2) & 0xFF:08b}"[::-1], 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["write", "read", "repeated-read"])
    parser.add_argument("address", type=lambda value: int(value, 0))
    parser.add_argument("output", type=Path)
    parser.add_argument("--data", type=lambda value: int(value, 0))
    parser.add_argument("--frequency", type=int, default=100_000)
    parser.add_argument("--clock-hz", type=int, default=50_000_000)
    args = parser.parse_args()
    try:
        source = i2c_source(args.address, args.operation, args.data,
                            args.frequency, args.clock_hz)
    except ValueError as error:
        parser.error(str(error))
    args.output.write_text(source, encoding="ascii")


if __name__ == "__main__":
    main()
