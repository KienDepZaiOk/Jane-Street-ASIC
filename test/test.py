# SPDX-License-Identifier: Apache-2.0

from fractions import Fraction
import json
import os
from pathlib import Path
import random
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge, Timer, with_timeout
from cocotb.utils import get_sim_time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from assemble import assemble
from compile_protocol import compile_protocol
from dshot import dshot_decode, dshot_rx_source, dshot_tx_source
from i2c_controller import i2c_source, i2c_result_byte
from ps2 import ACK, REPLY, START_BIT, decode_reply, ps2_image
from ps2_peer import Peer
from resident_demo import resident_image
from manchester import manchester_decode, manchester_rx_source, manchester_tx_source
from spi_controller import spi_result_byte, spi_source
from spi_trigger import trigger_protocol
from uart_rx import uart_rx_source
from uart_tx import uart_source

CLOCK_NS = 20
CLOCK_HZ = 50_000_000
CS_N, SCK, MOSI = 1, 2, 4
RX = 8
WRITE, READ, START, STOP = range(1, 5)


def program_words(source, demo_name):
    """Optionally replay a generated image, checking it against the generator."""
    expected = assemble(source)
    directory = os.getenv("WAVE_DEMO_DIR")
    if directory:
        image = Path(directory) / f"{demo_name}.hex"
        words = [int(line, 16) for line in image.read_text(encoding="ascii").splitlines()]
        assert words == expected, f"Demo image differs from verified program: {image}"
        return words
    return expected


async def initialize(dut):
    dut.ena.value = 1
    dut.ui_in.value = CS_N
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    cocotb.start_soon(Clock(dut.clk, CLOCK_NS, unit="ns").start())
    await reset(dut)


async def reset(dut):
    dut.rst_n.value = 0
    await Timer(220, unit="ns")
    assert int(dut.uo_out.value) == 1
    assert int(dut.uio_oe.value) == 0
    dut.rst_n.value = 1
    await Timer(220, unit="ns")


async def frame(dut, command, address=0, word=0, bits=40, inputs=0):
    packet = (command << 32) | (address << 24) | word
    reply = 0
    dut.ui_in.value = inputs
    await Timer(137, unit="ns")
    for shift in range(39, 39 - bits, -1):
        mosi = inputs | (MOSI if shift >= 0 and (packet >> shift) & 1 else 0)
        dut.ui_in.value = mosi
        await Timer(137, unit="ns")
        reply = (reply << 1) | int(dut.host_miso.value)
        dut.ui_in.value = mosi | SCK
        await Timer(137, unit="ns")
    dut.ui_in.value = inputs
    await Timer(137, unit="ns")
    dut.ui_in.value = CS_N | inputs
    await Timer(137, unit="ns")
    return reply & 0xFFFFFF


async def load(dut, words, inputs=0):
    for address, word in enumerate(words):
        await frame(dut, WRITE, address, word, inputs=inputs)
        assert await frame(dut, READ, address, inputs=inputs) == word


async def record_uart(dut, edges):
    while True:
        await dut.uart_tx.value_change
        edges.append((get_sim_time(unit="ns"), int(dut.uart_tx.value)))


def expected_uart_edges(payload, baud):
    # Measure edge times relative to the first start bit. Account for the
    # program's one bit idle preamble in the fractional-clock phase.
    period = Fraction(CLOCK_HZ, baud)
    phase = int(period + Fraction(1, 2))
    previous = 1
    edges = []
    for index, level in enumerate(
        level for byte in payload for level in (0, *((byte >> bit) & 1 for bit in range(8)), 1)
    ):
        if level != previous:
            cycle = int((index + 1) * period + Fraction(1, 2)) - phase
            edges.append((cycle * CLOCK_NS, level))
            previous = level
    return edges


@cocotb.test()
async def uart_program_can_be_replaced(dut):
    await initialize(dut)
    for payload, baud in [(b"U\x00", 115_200), (b"\xa6\xff", 57_600)]:
        await load(dut, program_words(uart_source(payload, CLOCK_HZ, baud), f"uart-tx-{baud}"))
        edges = []
        recorder = cocotb.start_soon(record_uart(dut, edges))
        await frame(dut, START)
        assert int(dut.running.value) == 1
        await with_timeout(FallingEdge(dut.running), 1, "ms")
        recorder.cancel()
        first_edge, _ = edges[0]
        measured = [(time - first_edge, level) for time, level in edges]
        assert measured == expected_uart_edges(payload, baud)
        assert int(dut.uart_tx.value) == 1
        # Halt after a full final stop bit.
        duration = get_sim_time(unit="ns") - first_edge
        assert abs(duration - Fraction(10 * len(payload) * 1_000_000_000, baud)) <= CLOCK_NS
        dut._log.info("Verified %s at %d baud, %d TX edges", payload.hex(), baud, len(edges))


@cocotb.test()
async def loader_rejects_bad_frames_and_resets(dut):
    await initialize(dut)
    await frame(dut, WRITE, 9, 0x123456, bits=39)
    await frame(dut, WRITE, 9, 0x123456, bits=41)
    await frame(dut, WRITE, 137, 0x123456)
    assert await frame(dut, READ, 9) == 0
    await frame(dut, START, 9)
    assert int(dut.running.value) == 0

    # STORE can overwrite the next instruction, its own address, or the
    # wrapped fetch address. All three must observe the new contents.
    for start_address, code, target in (
        (0, "SAMPLE 2\nSTORE 2\nSET 0, 4097\nHALT", 2),
        (0, "SAMPLE 2\nSTORE 1\nJUMP 1", 1),
        (126, "SAMPLE 2\nSTORE 0", 0),
    ):
        await reset(dut)
        await frame(dut, WRITE, 0, assemble("SET 0, 4097")[0], inputs=RX)
        for offset, word in enumerate(assemble(code)):
            await frame(dut, WRITE, start_address + offset, word, inputs=RX)
        await frame(dut, START, start_address, inputs=RX)
        await ClockCycles(dut.clk, 20)
        assert int(dut.running.value) == 0
        assert int(dut.uo_out.value) & 1
        assert await frame(dut, READ, target, inputs=RX) == 0x200
        await reset(dut)
        assert await frame(dut, READ, target) == 0

    words = assemble("loop: SET 0, 4097\nWAIT 2\nJUMP loop")
    await load(dut, words)
    await frame(dut, START)
    assert int(dut.running.value) == 1
    assert int(dut.uart_tx.value) == 0
    await frame(dut, WRITE, 0, 0)
    await frame(dut, STOP)
    assert int(dut.running.value) == 0
    assert await frame(dut, READ, 0) == words[0]
    await frame(dut, START)
    await ClockCycles(dut.clk, 4200)
    assert int(dut.running.value) == 1
    await reset(dut)
    assert await frame(dut, READ, 0) == 0
    await frame(dut, START)
    assert int(dut.running.value) == 0


@cocotb.test()
async def uart_receives_consecutive_frames_and_exposes_framing_error(dut):
    await initialize(dut)
    baud = 115_200
    frames = [(0x96, 1), (0x00, 1), (0xF1, 0)]
    await load(dut, program_words(uart_rx_source(len(frames), CLOCK_HZ, baud), "uart-rx"), inputs=RX)

    # A wait for an idle input can be stopped with the original loader.
    await frame(dut, START, inputs=RX)
    await frame(dut, STOP, inputs=RX)
    assert int(dut.running.value) == 0
    assert await frame(dut, READ, 125, inputs=RX) == 0

    await frame(dut, START, inputs=RX)
    await Timer(113, unit="ns")
    await ClockCycles(dut.clk, 2_000)
    assert int(dut.running.value) == 1

    bit_number = 0
    elapsed_ps = 0
    for payload, stop_bit in frames:
        bits = [0] + [(payload >> bit) & 1 for bit in range(8)] + [stop_bit]
        for level in bits:
            dut.ui_in.value = CS_N | (RX if level else 0)
            bit_number += 1
            boundary_ps = round(Fraction(bit_number * 10**12, baud))
            await Timer(boundary_ps - elapsed_ps, unit="ps")
            elapsed_ps = boundary_ps

    assert int(dut.running.value) == 0
    assert int(dut.uart_tx.value) == 1
    for address, (payload, stop_bit) in enumerate(frames, 128 - len(frames)):
        word = await frame(dut, READ, address, inputs=RX)
        assert word == ((stop_bit << 9) | (payload << 1))


async def spi_peripheral(dut, mode, outgoing):
    """Drive MISO on shift edges and sample MOSI on receive edges."""
    idle = (mode >> 1) & 1
    cpha = mode & 1
    outgoing_bits = [(byte >> bit) & 1 for byte in outgoing for bit in range(7, -1, -1)]
    received, edges = [], []
    selected_at = None
    next_bit = 0
    previous = int(dut.uo_out.value)
    while True:
        await dut.uo_out.value_change
        await ReadOnly()
        pins = int(dut.uo_out.value)
        now = get_sim_time(unit="ns")
        miso = None
        clock = int(bool(pins & 2))
        clock_changed = bool((pins ^ previous) & 2)
        if pins & 1:
            if selected_at is not None:
                assert clock == idle and not clock_changed
                return selected_at, edges, now, received
        elif previous & 1:
            assert clock == idle and not clock_changed
            selected_at = now
            if not cpha:
                miso = outgoing_bits[next_bit]
                next_bit += 1
        elif clock_changed:
            edges.append((now, clock))
            leading = clock != idle
            if leading != bool(cpha):
                assert not ((pins ^ previous) & 4), "MOSI changed on a sampling edge"
                received.append(int(bool(pins & 4)))
            elif next_bit < len(outgoing_bits):
                miso = outgoing_bits[next_bit]
                next_bit += 1
        else:
            assert not ((pins ^ previous) & 4), "MOSI changed away from a shift edge"
        previous = pins
        if miso is not None:
            await Timer(1, unit="ps")
            dut.ui_in.value = CS_N | (RX if miso else 0)


@cocotb.test()
async def spi_controller_transfers_full_duplex_in_all_four_modes(dut):
    await initialize(dut)
    outgoing = bytes([0x96, 0x35])
    incoming = bytes([0xCA, 0x73])
    half_ns = 500
    expected_bits = [(byte >> bit) & 1 for byte in outgoing for bit in range(7, -1, -1)]
    for mode in range(4):
        words = program_words(spi_source(outgoing, mode), f"spi-mode{mode}")
        for address, word in enumerate(words):
            await frame(dut, WRITE, address, word)
        peer = cocotb.start_soon(spi_peripheral(dut, mode, incoming))
        await frame(dut, START)
        selected_at, edges, released_at, received = await with_timeout(peer, 100, "us")
        assert received == expected_bits
        idle = (mode >> 1) & 1
        assert [(time - selected_at, level) for time, level in edges] == [
            (index * half_ns, idle ^ (index & 1))
            for index in range(1, 2 * len(expected_bits) + 1)
        ]
        assert released_at - edges[-1][0] == half_ns
        await with_timeout(FallingEdge(dut.running), 1, "us")
        for address, byte in enumerate(incoming, 128 - len(incoming)):
            result = await frame(dut, READ, address)
            assert spi_result_byte(result) == byte
        dut._log.info("Verified SPI mode %d at 1 MHz", mode)


async def i2c_target(dut, segments, stretch_ticks=0, trace=None):
    """Resolve the pulled-up bus and emulate a target on each transfer edge."""
    sda, scl = 1, 2
    previous = sda | scl
    target_sda = 0
    target_scl = 0
    tick = 0
    segment = -1
    bit_index = 0
    rise_times = []
    stretched_at = None
    stretched_for = 0
    stretch_used = False

    while True:
        await FallingEdge(dut.clk)
        tick += 1
        controller = int(dut.uio_oe.value)
        assert int(dut.uio_out.value) == 0, "Open-drain outputs must only drive low"
        assert controller & ~3 == 0
        if target_scl and not controller & scl:
            if stretched_at is None:
                stretched_at = tick
            stretched_for = tick - stretched_at
            if stretched_for == stretch_ticks:
                target_scl = 0

        bus = ~(controller | target_sda | target_scl) & 3
        if trace is not None and bus != previous:
            trace.append([int(get_sim_time(unit="ns")), "I2C bus edge", bus,
                          controller, target_sda | target_scl])
        clock_high = bool(bus & scl)
        prior_clock_high = bool(previous & scl)
        if clock_high and prior_clock_high and (bus ^ previous) & sda:
            if bus & sda:  # STOP
                assert segment == len(segments) - 1
                assert bit_index == 9 * len(segments[segment])
                dut.uio_in.value = bus
                return rise_times, stretched_for

            if segment >= 0:  # Repeated START
                assert bit_index == 9 * len(segments[segment])
            segment += 1
            assert segment < len(segments)
            assert target_sda == 0
            bit_index = 0
            rise_times.append([])
        elif clock_high and not prior_clock_high and segment >= 0:
            if bit_index < 9 * len(segments[segment]):
                direction, byte, ack = segments[segment][bit_index // 9]
                offset = bit_index % 9
                expected = ack if offset == 8 else (byte >> (7 - offset)) & 1
                assert bool(bus & sda) == bool(expected), (
                    f"I2C segment {segment} bit {bit_index}: expected {expected}"
                )
                if (direction == "write" and offset == 8) or direction == "read":
                    assert not controller & sda, "Controller drove SDA during target data/ACK"
                bit_index += 1
                rise_times[segment].append(tick)
        elif not clock_high and prior_clock_high and segment >= 0:
            target_sda = 0
            if bit_index < 9 * len(segments[segment]):
                direction, byte, ack = segments[segment][bit_index // 9]
                offset = bit_index % 9
                if direction == "write" and offset == 8 and ack == 0:
                    target_sda = sda
                elif direction == "read" and offset < 8 and not (byte & (1 << (7 - offset))):
                    target_sda = sda
            if stretch_ticks and not stretch_used and bit_index == 2:
                target_scl = scl
                stretch_used = True

        previous = ~(controller | target_sda | target_scl) & 3
        dut.uio_in.value = previous


@cocotb.test()
async def firmware_spi_trigger_checks_live_peer_and_preserves_bus_timing(dut):
    await initialize(dut)
    profile_source = random.Random(0x91C3)
    peer_source = random.Random(0x7805)
    selected_mode = os.getenv("WAVE_SPI_TRIGGER_MODE")
    assert selected_mode in (None, "0", "1", "2", "3")
    traces = []
    for mode in range(4):
        command, reference = profile_source.sample(range(1, 255), 2)
        masked_reference = reference ^ 1
        profiles = [(reference, 0xff, 25), (masked_reference, 0xa5, 25), (masked_reference, 0xa5, 6)]
        # The firmware images are fixed before the independent peer selects its bytes.
        images = [compile_protocol(trigger_protocol(command, value, mask, mode, period))
                  for value, mask, period in profiles]
        peer_bytes = list(dict.fromkeys([reference, masked_reference, reference ^ 0x80,
                                        masked_reference ^ 2, 0, 255, *peer_source.sample(range(256), 3)]))
        if selected_mode is not None and mode != int(selected_mode):
            continue
        decisions, loaded = [], {}
        for (value, mask, half), image in zip(profiles, images):
            writes = image["writes"]
            for record in writes:
                address, word = record["address"], int(record["word"], 16)
                if address == 127 or loaded.get(address) != word:
                    await frame(dut, WRITE, address, word)
                    loaded[address] = word
            assert await frame(dut, READ, 127) == 0xffffff
            assert await frame(dut, READ, 126) == 0x56a309
            decisions.append({})
            for response in peer_bytes:
                transitions = []

                async def monitor():
                    previous = int(dut.uo_out.value) & 15
                    while True:
                        await RisingEdge(dut.clk)
                        await ReadOnly()
                        pins = int(dut.uo_out.value) & 15
                        if pins != previous:
                            transitions.append((int(get_sim_time(unit="ps")), pins))
                            previous = pins

                observer = cocotb.start_soon(monitor())
                peer = cocotb.start_soon(spi_peripheral(dut, mode, bytes([response])))
                await frame(dut, START)
                selected, edges, released, mosi = await with_timeout(peer, 20, "us")
                await ClockCycles(dut.clk, 12)
                await ReadOnly()
                observer.cancel()
                assert not int(dut.running.value)
                assert mosi == [int(bit) for bit in f"{command:08b}"]
                idle = mode >> 1
                assert [(time - selected, level) for time, level in edges] == [
                    (i * half * CLOCK_NS, idle ^ (i & 1)) for i in range(1, 17)]
                assert released - selected == 17 * half * CLOCK_NS
                selected_ps = round(selected * 1000)
                strobe = []
                previous = False
                for now, pins in transitions:
                    current = bool(pins & 8)
                    if current != previous:
                        strobe.append((now - selected_ps, current))
                    previous = current
                match = (response & mask) == (value & mask)
                release_ps = 17 * half * CLOCK_NS * 1000
                assert strobe == ([(release_ps, True), (release_ps + 160000, False)] if match else []), (
                    mode, value, mask, response, strobe)
                await Timer(1, unit="ps")
                assert await frame(dut, READ, 127) == int(f"{response:08b}"[::-1], 2) << 2
                decisions[-1][response] = bool(strobe)
                traces.append({"mode": mode, "command": command, "expected": value, "mask": mask,
                               "response": response, "half_cycles": half, "match": match,
                               "selected_to_release_ps": release_ps,
                               "transitions_ps": [(now - selected_ps, pins) for now, pins in transitions]})
            assert await frame(dut, READ, 126) == 0x56a309
            for address in (0, image["memory"]["code_words"] - 1):
                assert await frame(dut, READ, address) == int(writes[address]["word"], 16)
        assert decisions[0][reference] and not decisions[1][reference]
        assert not decisions[0][masked_reference] and decisions[1][masked_reference]
        assert decisions[1] == decisions[2]
        dut._log.info("SPI trigger mode %d passed %d transfers at half-periods 25 and 6", mode, 3 * len(peer_bytes))

    if filename := os.getenv("WAVE_SPI_TRIGGER_TRACE"):
        Path(filename).write_text(json.dumps(traces, indent=2) + "\n", encoding="utf-8")


@cocotb.test()
async def resident_programs_alternate_without_writes_or_reset(dut):
    await initialize(dut)
    image = resident_image()
    if filename := os.getenv("WAVE_RESIDENT_IMAGE"):
        image = json.loads(Path(filename).read_text(encoding="utf-8"))
        uart, spi = image["programs"]["uart"], image["programs"]["spi"]
        assert image == resident_image(uart["byte"], spi["command"], spi["expected"], spi["mask"], image["plan"][0])
    programs = image["programs"]
    words = {record["address"]: int(record["word"], 16) for record in image["writes"]}
    for address, word in words.items():
        await frame(dut, WRITE, address, word)
    for address, word in words.items():
        assert await frame(dut, READ, address) == word

    frames, output, resets, launches = [], [], [], []

    async def observe_host():
        previous = int(dut.ui_in.value)
        bits = []
        while True:
            await dut.ui_in.value_change
            await ReadOnly()
            current = int(dut.ui_in.value)
            if not (previous & 1) and current & 1:
                frames.append((int(get_sim_time(unit="ps")), tuple(bits)))
                bits.clear()
            if not (current & 1) and current & 2 and not (previous & 2):
                bits.append(int(bool(current & 4)))
            previous = current

    async def observe_output():
        while True:
            await dut.uo_out.value_change
            await ReadOnly()
            output.append((int(get_sim_time(unit="ps")), int(dut.uo_out.value) & 0x8f))

    async def observe_reset():
        await FallingEdge(dut.rst_n)
        resets.append(int(get_sim_time(unit="ps")))

    async def running_interval():
        await RisingEdge(dut.running)
        accepted = int(get_sim_time(unit="ps"))
        await FallingEdge(dut.running)
        return accepted, int(get_sim_time(unit="ps"))

    monitors = [cocotb.start_soon(fn()) for fn in (observe_host, observe_output, observe_reset)]
    peer_values = random.Random(0x6295)
    spi_count = 0
    spi_matches = 0
    last_reply = None
    ps_per_clock = CLOCK_NS * 1000
    for kind in image["plan"]:
        profile = programs[kind]
        previous = int(dut.uo_out.value) & 15
        cursor = len(output)
        peer = None
        match = None
        if kind == "spi":
            mask = profile["mask"]
            last_reply = (peer_values.randrange(256) & ~mask) | (profile["expected"] & mask)
            if spi_count % 2:
                last_reply ^= mask & -mask
            match = (last_reply & mask) == (profile["expected"] & mask)
            spi_matches += int(match)
            spi_count += 1
            peer = cocotb.start_soon(spi_peripheral(dut, profile["mode"], bytes([last_reply])))
        interval = cocotb.start_soon(running_interval())
        await frame(dut, START, profile["entry"])
        accepted, halted = await with_timeout(interval, 30, "us")
        await Timer(1, unit="ps")

        events = []
        for now, pins in output[cursor:]:
            if (pins & 15) != previous:
                previous = pins & 15
                events.append((now - accepted, previous))
        if kind == "uart":
            bits = [0, *((profile["byte"] >> bit) & 1 for bit in range(8)), 1]
            period = CLOCK_HZ // profile["baud"]
            expected_edges = [((2 + (index + 1) * period) * ps_per_clock, level)
                              for index, (prior, level) in enumerate(zip([1, *bits], bits)) if level != prior]
            assert events == expected_edges
            assert halted - accepted == (2 + 11 * period) * ps_per_clock
        else:
            selected, edges, released, mosi = await with_timeout(peer, 1, "us")
            half = profile["half_cycles"]
            assert mosi == [int(bit) for bit in f"{profile['command']:08b}"]
            assert [(round((at - selected) * 1000), level) for at, level in edges] == [
                (index * half * ps_per_clock, index & 1) for index in range(1, 17)]
            assert round((released - selected) * 1000) == 17 * half * ps_per_clock
            assert events[0][0] == (2 + half) * ps_per_clock
            trigger = [(at, bool(pins & 8)) for at, pins in events if pins & 8]
            release_cycle = 2 + 18 * half
            assert trigger == ([(release_cycle * ps_per_clock, True)] if match else [])
            if match:
                assert events[-1][0] == (release_cycle + 8) * ps_per_clock and not events[-1][1] & 8
            assert halted - accepted == (release_cycle + 10) * ps_per_clock
        host_end, serial_bits = frames[len(launches)]
        assert len(serial_bits) == 40
        assert int("".join(map(str, serial_bits)), 2) == (START << 32) | (profile["entry"] << 24)
        launches.append({"program": kind, "start": profile["entry"], "host_end_ps": host_end,
                         "accepted_ps": accepted, "halted_ps": halted, "edges_ps": events,
                         "peer_byte": last_reply if kind == "spi" else None, "matched": match})

    assert len(frames) == len(launches) == 100 and spi_count == 50 and spi_matches == 25
    assert not resets
    # An unused address may pulse RUNNING but must halt without changing any bus pin.
    cursor = len(output)
    before = int(dut.uo_out.value) & 15
    interval = cocotb.start_soon(running_interval())
    await frame(dut, START, 100)
    accepted, halted = await with_timeout(interval, 5, "us")
    assert halted - accepted == 2 * ps_per_clock
    assert all(pins & 15 == before for _, pins in output[cursor:])
    assert len(frames) == 101 and len(frames[-1][1]) == 40 and not resets
    assert int("".join(map(str, frames[-1][1])), 2) == (START << 32) | (100 << 24)
    for monitor in monitors:
        monitor.cancel()
    for address, word in words.items():
        expected_word = (int(f"{last_reply:08b}"[::-1], 2) << 2) if address == image["results"]["reply"] else word
        assert await frame(dut, READ, address) == expected_word
    if filename := os.getenv("WAVE_RESIDENT_TRACE"):
        Path(filename).write_text(json.dumps({"launches": launches, "unused_entry": 100,
                                              "empty_entry_run_cycles": 2, "loader_frames": len(frames),
                                              "resets": len(resets)}, indent=2) + "\n", encoding="utf-8")


@cocotb.test()
async def i2c_controller_checks_ack_nack_repeated_start_and_clock_stretch(dut):
    await initialize(dut)
    cases = [
        ("write", 100_000, 0x96, [[("write", 0xA4, 0), ("write", 0x96, 0)]], 0),
        ("write", 100_000, 0x96, [[("write", 0xA4, 1)]], 0),
        ("repeated-read", 400_000, None,
         [[("write", 0xA4, 0)], [("write", 0xA5, 0), ("read", 0xA7, 1)]], 20),
        ("read", 400_000, None, [[("write", 0xA5, 0), ("read", 0x3C, 1)]], 0),
    ]
    previous_words = None
    for operation, frequency, data, segments, stretch_ticks in cases:
        dut.uio_in.value = 3
        words = program_words(i2c_source(0x52, operation, data, frequency), f"i2c-{operation}")
        if words != previous_words:
            for address, word in enumerate(words):
                await frame(dut, WRITE, address, word)
            previous_words = words
        # Clear old result slots so an aborted program cannot inherit a success.
        for address in (125, 126, 127):
            await frame(dut, WRITE, address, 0xFFFFFF)

        peer = cocotb.start_soon(i2c_target(dut, segments, stretch_ticks))
        await frame(dut, START)
        rises, stretched_for = await with_timeout(peer, 2, "ms")
        await with_timeout(FallingEdge(dut.running), 100, "us")
        assert int(dut.uio_oe.value) == 0
        assert stretched_for == stretch_ticks

        period = CLOCK_HZ // frequency
        for number, times in enumerate(rises):
            assert len(times) == 9 * len(segments[number])
            intervals = [right - left for left, right in zip(times, times[1:])]
            expected = [period] * len(intervals)
            if number == 0 and stretch_ticks:
                expected[1] += stretch_ticks
            assert intervals == expected

        first_ack = await frame(dut, READ, 125)
        second_ack = await frame(dut, READ, 126)
        if operation == "read":
            assert first_ack == 0xFFFFFF
            assert (second_ack >> 9) & 1 == 0
        elif segments[0][0][2]:
            assert (first_ack >> 9) & 1 == 1
            assert second_ack == 0xFFFFFF, "The controller continued after NACK"
        else:
            assert (first_ack >> 9) & 1 == 0
            assert (second_ack >> 9) & 1 == 0
        if operation in ("read", "repeated-read"):
            result = await frame(dut, READ, 127)
            assert i2c_result_byte(result) == segments[-1][-1][1]
        dut._log.info("Verified %s at %d kHz, stretch %d clocks",
                      operation, frequency // 1000, stretch_ticks)

    await load(dut, assemble("OD 3, 4097\nJUMP 0"))
    await frame(dut, START)
    assert int(dut.uio_oe.value) == 3
    await frame(dut, STOP)
    assert int(dut.uio_oe.value) == 0
    await frame(dut, START)
    assert int(dut.uio_oe.value) == 3
    await reset(dut)


@cocotb.test()
async def same_pins_i2c_then_bidirectional_ps2(dut):
    await initialize(dut)
    dut.uio_in.value = 3
    i2c_trace = []
    await load(dut, assemble(i2c_source(0x52, "write", 0x96)))
    i2c = cocotb.start_soon(i2c_target(dut, [[("write", 0xA4, 0), ("write", 0x96, 0)]], trace=i2c_trace))
    await frame(dut, START)
    await with_timeout(i2c, 2, "ms")
    await with_timeout(FallingEdge(dut.running), 100, "us")
    assert not (await frame(dut, READ, 126)) & 512

    ps2_traces = []
    command = 0xEE
    words = [int(record["word"], 16) for record in ps2_image(command)["writes"]]
    await load(dut, words)  # No reset or pin change.
    for response, fault in [(0xEE, None), (0xA7, None), (0x35, "parity"), (0xEE, "ack"), (0xEE, "start")]:
        for slot in (ACK, START_BIT, REPLY):
            await frame(dut, WRITE, slot, 0xFFFFFF)
        edges = []
        peer = cocotb.start_soon(Peer(dut, edges).exchange(command, response, fault))
        await frame(dut, START)
        await with_timeout(peer, 4, "ms")
        assert not int(dut.running.value) and not int(dut.uio_oe.value)
        ack, start, reply = [await frame(dut, READ, slot) for slot in (ACK, START_BIT, REPLY)]
        assert (ack >> 9) & 1 == int(fault == "ack")
        if fault in ("ack", "start"):
            assert reply == 0xFFFFFF
            assert start == 0xFFFFFF if fault == "ack" else start & 512
        else:
            assert start & 512 == 0
            if fault == "parity":
                try:
                    decode_reply(reply)
                except ValueError as error:
                    assert "parity" in str(error)
                else:
                    raise AssertionError("Host accepted a corrupt reply")
            else:
                assert decode_reply(reply) == response
        ps2_traces.append({"command": command, "peer_response": response, "fault": fault,
                           "ack_word": ack, "start_word": start, "reply_word": reply, "edges": edges})

    if filename := os.getenv("WAVE_PS2_TRACE"):
        Path(filename).write_text(json.dumps({"columns": ["ns", "event", "bus", "host_low", "peer_low"],
                                             "i2c": i2c_trace, "ps2": ps2_traces}, indent=2) + "\n")


@cocotb.test()
async def compiled_program_matches_cycle_schedule_and_sparse_writes(dut):
    await initialize(dut)
    image = compile_protocol({
        "steps": [{"op": "drive", "low": 1, "cycles": 5, "at_cycle": 0},
                  {"op": "delay", "cycles": 7},
                  {"op": "drive", "low": 2, "cycles": 2, "at_cycle": 12},
                  {"op": "await", "input": "ui[3]", "level": 1, "cycles": 4},
                  {"op": "drive", "low": 1, "cycles": 2},
                  {"op": "capture", "input": "ui[3]", "cycles": 2},
                  {"op": "save", "result": "capture"}, {"op": "stop"}],
        "data": {"marker": {"address": 63, "word": 0x123456}},
        "results": {"capture": {"address": 120, "initial": 0xffffff}},
    })
    for record in image["writes"]:
        await frame(dut, WRITE, record["address"], int(record["word"], 16))
    assert await frame(dut, READ, 120) == 0xffffff

    async def observe_start():
        transitions = []
        for mask in (1, 2):
            while True:
                await RisingEdge(dut.clk)
                await ReadOnly()
                if int(dut.uio_oe.value) == mask:
                    transitions.append(get_sim_time(unit="ns"))
                    break
        return transitions

    observer = cocotb.start_soon(observe_start())
    await frame(dut, START, image["entry_address"])
    first, second = await with_timeout(observer, 20, "us")
    assert second - first == image["timing"]["instructions"][2]["min_controlled_cycle"] * CLOCK_NS
    await ClockCycles(dut.clk, 30)
    await FallingEdge(dut.clk)
    assert int(dut.running.value) == 1 and int(dut.uio_oe.value) == 2
    dut.ui_in.value = CS_N | RX
    release = get_sim_time(unit="ns")
    # The external change precedes the first synchronizer edge by half a cycle.
    # The engine observes the synchronized result two rising edges later.
    wait_cycles = image["timing"]["instructions"][3]["controlled_cycles_to_successor"]
    for cycle in range(wait_cycles + 3):
        await RisingEdge(dut.clk)
        await ReadOnly()
        assert int(dut.uio_oe.value) == (1 if cycle == wait_cycles + 2 else 2)
    assert get_sim_time(unit="ns") - release == (wait_cycles + 2) * CLOCK_NS + CLOCK_NS // 2
    await with_timeout(FallingEdge(dut.running), 2, "us")
    assert await frame(dut, READ, 120, inputs=RX) == 0x200
    assert await frame(dut, READ, 63, inputs=RX) == 0x123456


@cocotb.test()
async def manchester_transmits_and_receives_with_symbol_validation(dut):
    await initialize(dut)
    payload = bytes([0x96, 0xA5])
    half_ns = 500
    levels = [0, 1]
    for byte in payload:
        for index in range(7, -1, -1):
            levels.extend([1, 0] if byte & (1 << index) else [0, 1])

    # Check the longest supported programs fit without overwriting code.
    assert len(assemble(manchester_tx_source(bytes(6)))) <= 128
    assert len(assemble(manchester_rx_source(6))) <= 128 - 12

    for address, word in enumerate(program_words(manchester_tx_source(payload), "manchester-tx")):
        await frame(dut, WRITE, address, word)
    edges = []
    recorder = cocotb.start_soon(record_uart(dut, edges))
    await frame(dut, START)
    await with_timeout(FallingEdge(dut.running), 100, "us")
    recorder.cancel()
    expected = []
    previous = 1
    for index, level in enumerate([*levels, 1]):
        if level != previous:
            expected.append((index * half_ns, level))
            previous = level
    assert [(time - edges[0][0], level) for time, level in edges] == expected
    assert int(dut.uart_tx.value) == 1

    for address, word in enumerate(program_words(manchester_rx_source(len(payload)), "manchester-rx")):
        await frame(dut, WRITE, address, word, inputs=RX)
    for invalid in (False, True):
        await frame(dut, START, inputs=RX)
        await Timer(113, unit="ns")
        received_levels = levels.copy()
        if invalid:
            received_levels[9] = received_levels[8]
        for level in received_levels:
            dut.ui_in.value = CS_N | (RX if level else 0)
            await Timer(half_ns, unit="ns")
        dut.ui_in.value = CS_N | RX
        if int(dut.running.value):
            await with_timeout(FallingEdge(dut.running), 100, "us")
        words = [await frame(dut, READ, address, inputs=RX)
                 for address in range(128 - 2 * len(payload), 128)]
        captured = [(word >> bit) & 1 for word in words for bit in range(2, 10)]
        assert captured == received_levels[2:]
        if invalid:
            try:
                manchester_decode(words)
            except ValueError:
                pass
            else:
                assert False, "Invalid Manchester symbol was accepted"
        else:
            assert manchester_decode(words) == payload
    dut._log.info("Verified 1 Mbit/s Manchester transmission, reception and invalid symbol")


async def record_engine_outputs(dut, changes):
    previous = (int(dut.uo_out.value) & 63, int(dut.uio_oe.value))
    while True:
        await RisingEdge(dut.clk)
        await ReadOnly()
        current = (int(dut.uo_out.value) & 63, int(dut.uio_oe.value))
        if current != previous:
            changes.append((get_sim_time(unit="ns"), *current))
            previous = current


def random_engine_program(rng, levels, initial_pins, take_branch):
    """Generate legal code and its independent instruction-level trace."""
    lines, trace = [], []
    cycles, pins, od, samples = 0, initial_pins, 0, 0

    def emit(instruction, duration=2, new_pins=None, new_od=None):
        nonlocal cycles, pins, od
        lines.append(instruction)
        next_pins = pins if new_pins is None else new_pins
        next_od = od if new_od is None else new_od
        if (next_pins, next_od) != (pins, od):
            trace.append((cycles * CLOCK_NS, next_pins, next_od))
        pins, od = next_pins, next_od
        cycles += duration

    first_pins = (initial_pins + rng.randrange(1, 64)) % 64
    duration = rng.randrange(8, 32)
    emit(f"SET {first_pins}, {duration}", duration, new_pins=first_pins)
    operations = [("SAMPLE", source) for source in range(3)]
    operations.extend(("WAIT_PIN", source) for source in range(3))
    operations.extend([("SET", 0), ("WAIT", 0), ("SAMPLE", rng.randrange(3))])
    rng.shuffle(operations)
    for opcode, source in operations:
        duration = rng.choice([2, 3, 17, 63, 128])
        if opcode == "SAMPLE":
            emit(f"SAMPLE {duration}, {source}", duration)
            samples = (samples >> 1) | (levels[source] << 9)
        elif opcode == "WAIT_PIN":
            emit(f"WAIT_PIN {levels[source]}, {duration}, {source}", duration)
        elif opcode == "SET":
            next_pins = rng.randrange(64)
            emit(f"SET {next_pins}, {duration}", duration, new_pins=next_pins)
        else:
            emit(f"WAIT {duration}", duration)

    branch_level = (samples >> 9) if take_branch else 1 - (samples >> 9)
    emit(f"BRANCH_SAMPLE {branch_level}, join")
    branch_pins = (pins + rng.randrange(1, 64)) % 64
    if take_branch:
        lines.append(f"SET {branch_pins}, 11")
    else:
        emit(f"SET {branch_pins}, 11", 11, new_pins=branch_pins)
    lines.append("join:")
    emit("JUMP result")
    lines.extend(["SET 0, 4097", "result:"])
    emit("STORE 127")
    mask = rng.randrange(1, 4)
    emit(f"OD {mask}, 19", 19, new_od=mask)
    final_pins = (pins + rng.randrange(1, 64)) % 64
    emit(f"SET {final_pins}, 13", 13, new_pins=final_pins)
    emit("HALT", new_od=0)
    return assemble("\n".join(lines)), trace, samples, final_pins


@cocotb.test()
async def randomized_programs_and_loader_against_reference(dut):
    await initialize(dut)
    pins = 1
    for index, seed in enumerate((0x7A11, 0xBEEF, 0x1234, 0xC0DE)):
        rng = random.Random(seed)
        levels = [rng.randrange(2) for _ in range(3)]
        inputs = RX if levels[0] else 0
        dut.uio_in.value = levels[1] | (levels[2] << 1)
        words, expected, samples, final_pins = random_engine_program(rng, levels, pins, index % 2 == 0)

        # Random data survives malformed frames and out-of-range writes.
        sentinel = rng.randrange(1 << 24)
        await frame(dut, WRITE, 126, sentinel, inputs=inputs)
        for length in (rng.randrange(16, 40), rng.randrange(41, 48)):
            await frame(dut, WRITE, 126, sentinel ^ 0xFFFFFF, bits=length, inputs=inputs)
        await frame(dut, WRITE, 254, sentinel ^ 0xFFFFFF, inputs=inputs)
        assert await frame(dut, READ, 126, inputs=inputs) == sentinel
        for address, word in enumerate(words):
            await frame(dut, WRITE, address, word, inputs=inputs)

        changes = []
        monitor = cocotb.start_soon(record_engine_outputs(dut, changes))
        await frame(dut, START, inputs=inputs)
        if int(dut.running.value):
            await with_timeout(FallingEdge(dut.running), 100, "us")
        # Let the clock monitor observe the final HALT/release edge.
        await ClockCycles(dut.clk, 2)
        monitor.cancel()
        assert changes
        observed = [(time - changes[0][0], value, od) for time, value, od in changes]
        assert observed == expected, f"seed={seed:#x} expected={expected} observed={observed}"
        assert await frame(dut, READ, 127, inputs=inputs) == samples
        assert await frame(dut, READ, 126, inputs=inputs) == sentinel
        assert int(dut.uio_oe.value) == 0
        pins = final_pins
        dut._log.info("Seed %#x verified all instructions, %d pin transitions and malformed frames", seed, len(changes))


def dshot_reference_bits(value, telemetry):
    payload = [(value >> bit) & 1 for bit in range(10, -1, -1)] + [int(telemetry)]
    # Independent parity computation over each column of the three nibbles.
    return payload + [sum(payload[column::4]) % 2 for column in range(4)]


async def drive_dshot_frame(dut, bits, rate):
    period_ps = Fraction(10**12, rate * 1000)
    for index, bit in enumerate(bits):
        period = round((index + 1) * period_ps) - round(index * period_ps)
        high = round(period_ps * (Fraction(3, 4) if bit else Fraction(3, 8)))
        # Add a little alternating pulse-width perturbation, preserving period.
        high += 20_000 if index % 2 else -20_000
        dut.ui_in.value = CS_N | RX
        await Timer(high, unit="ps")
        dut.ui_in.value = CS_N
        await Timer(period - high, unit="ps")


@cocotb.test()
async def dshot_transmits_receives_and_checks_checksum(dut):
    await initialize(dut)
    for rate, value, telemetry in ((150, 0, False), (300, 2047, True), (600, 0x5A3, True)):
        bits = dshot_reference_bits(value, telemetry)
        period_ns = Fraction(10**6, rate)
        for address, word in enumerate(program_words(dshot_tx_source(value, rate, telemetry), f"dshot-tx-{rate}")):
            await frame(dut, WRITE, address, word)
        edges = []
        monitor = cocotb.start_soon(record_uart(dut, edges))
        await frame(dut, START)
        await with_timeout(FallingEdge(dut.running), 500, "us")
        monitor.cancel()

        # The reset idle is high, so the first program may first drive low.
        first_high = next(index for index, (_, level) in enumerate(edges) if level == 1)
        pulses = edges[first_high:]
        assert len(pulses) == 32
        first_rise = pulses[0][0]
        decoded = []
        for index in range(16):
            rise, rise_level = pulses[2 * index]
            fall, fall_level = pulses[2 * index + 1]
            assert (rise_level, fall_level) == (1, 0)
            assert abs(rise - first_rise - index * period_ns) <= CLOCK_NS
            high = fall - rise
            bit = int(high > period_ns / 2)
            nominal = period_ns * (Fraction(3, 4) if bit else Fraction(3, 8))
            assert abs(high - nominal) <= CLOCK_NS
            decoded.append(bit)
        assert decoded == bits
        assert get_sim_time(unit="ns") - pulses[-1][0] >= 10_000
        assert int(dut.uart_tx.value) == 0

        words = program_words(dshot_rx_source(rate), f"dshot-rx-{rate}")
        assert len(words) <= 126
        for address, word in enumerate(words):
            await frame(dut, WRITE, address, word)
        for corrupt in ((False, True) if rate == 600 else (False,)):
            await frame(dut, START)
            await Timer(113, unit="ns")
            received = bits.copy()
            if corrupt:
                received[-1] ^= 1
            await drive_dshot_frame(dut, received, rate)
            if int(dut.running.value):
                await with_timeout(FallingEdge(dut.running), 100, "us")
            capture = [await frame(dut, READ, address) for address in (126, 127)]
            captured = [(word >> bit) & 1 for word in capture for bit in range(2, 10)]
            assert captured == received
            if corrupt:
                try:
                    dshot_decode(capture)
                except ValueError:
                    pass
                else:
                    assert False, "Invalid DShot checksum was accepted"
            else:
                assert dshot_decode(capture) == (value, telemetry)
        dut._log.info("Verified DShot%d TX/RX, value %#x, telemetry %d", rate, value, telemetry)
