"""Independent decoder and timing oracle for forward-only compiler images."""

from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class Operation:
    name: str
    clocks: int
    operand: int = 0
    target: int | None = None


def decode(word):
    opcode, body = divmod(word, 0x100000)
    ticks, bits = divmod(body, 256)
    if opcode == 0 and body == 0:
        return Operation("stop", 0)
    if opcode == 1 and bits < 64:
        return Operation("set", ticks + 2, bits)
    if opcode == 2 and bits == 0:
        return Operation("delay", ticks + 2)
    if opcode == 3 and body < 128:
        return Operation("goto", 2, target=bits)
    if opcode == 4 and bits < 6:
        return Operation("await", ticks + 2, bits)
    if opcode == 5 and bits in (0, 2, 4):
        return Operation("capture", ticks + 2, bits // 2)
    if opcode == 6 and body < 128:
        return Operation("save", 2, bits)
    if opcode == 7 and bits < 4:
        return Operation("drive", ticks + 2, bits)
    if opcode == 8 and body < 256:
        return Operation("branch", 2, bits // 128, bits % 128)
    raise AssertionError(f"Unexpected emitted word {word:06x}")


def image_words(image):
    return {record["address"]: int(record["word"], 16) for record in image["writes"]}


def check_translation(description, image):
    """Compare source and decoded words without running the assembler or compiler."""
    writes = image_words(image)
    assert len(writes) == len(image["writes"])
    assert all(0 <= key < 128 for key in writes)
    data = description.get("data", {})
    results = description.get("results", {})
    assembled = []
    labels = {}
    next_pc = 0
    for step in description["steps"]:
        start = next_pc
        if "label" in step:
            labels[step["label"]] = start
        if step["op"] == "delay":
            elapsed = 0
            while elapsed < step["cycles"]:
                instruction = decode(writes[next_pc])
                assert instruction.name == "delay"
                elapsed += instruction.clocks
                next_pc += 1
            assert elapsed == step["cycles"]
        else:
            next_pc += 1
        assembled.append((start, step))

    regions = [set(range(next_pc)), {item["address"] for item in data.values()},
               {item["address"] for item in results.values()}]
    used = set.union(*regions)
    assert len(used) == sum(map(len, regions))
    assert image["entry_address"] == 0 and image["clock_hz"] == 50_000_000
    assert image["memory"] == {"capacity_words": 128, "code_words": next_pc, "free_words": 128 - len(used),
                               "data": {k: v["address"] for k, v in data.items()},
                               "results": {k: v["address"] for k, v in results.items()}}
    non_code = {item["address"]: item["word"] for item in data.values()}
    non_code.update({item["address"]: item["initial"] for item in results.values() if "initial" in item})
    assert {address: word for address, word in writes.items() if address >= next_pc} == non_code
    instructions = [decode(writes[address]) for address in range(next_pc)]
    pins = ("ui[3]", "uio[0]", "uio[1]")
    for address, step in assembled:
        op = step["op"]
        if op == "delay":
            continue
        operand = 0
        if op == "set":
            operand = step["pins"]
        elif op == "drive":
            operand = step["low"]
        elif op == "capture":
            operand = pins.index(step["input"])
        elif op == "await":
            operand = 2 * pins.index(step["input"]) + step["level"]
        elif op == "save":
            operand = results[step["result"]]["address"]
        elif op == "branch":
            operand = step["level"]
        expected = Operation(op, step.get("cycles", 0 if op == "stop" else 2),
                             operand, labels.get(step.get("target")))
        assert instructions[address] == expected, (address, instructions[address], expected)
    check_schedule(image["timing"], instructions, assembled)
    return instructions


def check_schedule(timing, instructions, assembled):
    """Enumerate control-flow paths, treating sample outcomes as unconstrained."""
    pending = [(0, 0, frozenset(), ())]  # PC, controlled cycle, waits, visited PCs
    arrivals = defaultdict(list)
    halted = []
    while pending:
        pc, clock, waits, visited = pending.pop()
        assert len(visited) < len(instructions) and pc not in visited
        instruction = instructions[pc]
        if instruction.name == "await":
            waits |= {pc}
        arrivals[pc].append((clock, waits))
        if instruction.name == "stop":
            halted.append(clock)
            continue
        successors = []
        if instruction.name != "goto":
            successors.append(pc + 1)
        if instruction.target is not None:
            successors.append(instruction.target)
        for target in successors:
            assert pc < target < len(instructions)
            pending.append((target, clock + instruction.clocks, waits, (*visited, pc)))

    assert len(timing["instructions"]) == len(arrivals) == len(instructions)
    assert timing["min_controlled_cycles_to_halt"] == min(halted)
    assert timing["max_controlled_cycles_to_halt"] == max(halted)
    external = []
    labels = {address: step.get("label") for address, step in assembled}
    for pc, instruction in enumerate(instructions):
        clocks, waits = zip(*arrivals[pc])
        dependencies = sorted(set.union(set(), *waits))
        assert timing["instructions"][pc] == {
            "address": pc, "op": instruction.name, "label": labels.get(pc),
            "min_controlled_cycle": min(clocks), "max_controlled_cycle": max(clocks),
            "controlled_cycles_to_successor": instruction.clocks, "external_wait_addresses": dependencies,
        }
        if instruction.name == "await":
            source, level = divmod(instruction.operand, 2)
            external.append({"address": pc, "input": ("ui[3]", "uio[0]", "uio[1]")[source], "level": level})
    assert timing["external_waits"] == external
    assert timing["wall_clock_bounded"] == (not external)
    for address, step in assembled:
        if "at_cycle" in step:
            assert set(arrivals[address]) == {(step["at_cycle"], frozenset())}


def execute(instructions, input_bit, wait_cycles=lambda *_: 0):
    """Interpret decoded actions with inputs defined at the synchronized boundary."""
    pc = clock = sample_register = 0
    events, writes = [], {}
    for _ in instructions:
        item = instructions[pc]
        next_pc = pc + 1
        if item.name == "await":
            source, level = divmod(item.operand, 2)
            clock += wait_cycles(source, level, clock)
            assert input_bit(source, clock) == level
        elif item.name in ("set", "drive"):
            events.append((clock, item.name, item.operand))
        elif item.name == "capture":
            value = input_bit(item.operand, clock)
            sample_register = (sample_register >> 1) | (value << 9)
            events.append((clock, "capture", value))
        elif item.name == "save":
            writes[item.operand] = sample_register
        elif item.name == "goto" or (item.name == "branch" and sample_register >> 9 == item.operand):
            next_pc = item.target
        elif item.name == "stop":
            return clock, events, writes
        clock += item.clocks
        pc = next_pc
    raise AssertionError("Expected a bounded path to HALT")
