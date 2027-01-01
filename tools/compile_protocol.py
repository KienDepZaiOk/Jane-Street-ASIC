"""Compile bounded, cycle-timed protocols for the 50 MHz Wave Engine."""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re

from assemble import assemble


CLOCK_HZ = 50_000_000
CAPACITY = 128
MAX_DELAY = 4097
INPUTS = {"ui[3]": 0, "uio[0]": 1, "uio[1]": 2}
OPERANDS = {
    "drive": {"low", "cycles"}, "set": {"pins", "cycles"},
    "delay": {"cycles"}, "await": {"input", "level", "cycles"},
    "capture": {"input", "cycles"}, "save": {"result"},
    "branch": {"level", "target"}, "goto": {"target"}, "stop": set(),
}


@dataclass(frozen=True)
class Instruction:
    op: str
    assembly: str
    cycles: int
    label: str | None = None
    at_cycle: int | None = None
    target: str | None = None
    input_name: str | None = None
    level: int | None = None


@dataclass(frozen=True)
class Arrival:
    earliest: int = 0
    latest: int = 0
    waits: frozenset = frozenset()
    sampled: bool = False

    def merge(self, other):
        return Arrival(min(self.earliest, other.earliest), max(self.latest, other.latest),
                       self.waits | other.waits, self.sampled and other.sampled)


def fields(value, required, optional, context):
    if not isinstance(value, dict):
        raise ValueError(f"{context} must be an object")
    missing = required - value.keys()
    extra = value.keys() - required - optional
    if missing or extra:
        raise ValueError(f"{context} has missing fields {sorted(missing)} and unknown fields {sorted(extra)}")


def integer(value, minimum, maximum, context):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{context} must be an integer in {minimum}..{maximum}")
    return value


def identifier(value, context):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", value):
        raise ValueError(f"{context} must be an identifier")
    return value


def memory(description):
    regions = {"data": {}, "results": {}}
    occupied = {}
    writes = {}
    for region, entries in regions.items():
        declarations = description.get(region, {})
        if not isinstance(declarations, dict):
            raise ValueError(f"{region} must be an object")
        for name, entry in declarations.items():
            identifier(name, region)
            context = f"{region}.{name}"
            initial = "word" if region == "data" else "initial"
            required = {"address", initial} if region == "data" else {"address"}
            fields(entry, required, {initial}, context)
            address = integer(entry["address"], 0, CAPACITY - 1, f"{context}.address")
            if address in occupied:
                raise ValueError(f"{context} overlaps {occupied[address]} at address {address}")
            occupied[address] = context
            entries[name] = address
            if initial in entry:
                writes[address] = integer(entry[initial], 0, 0xFFFFFF, f"{context}.{initial}")
    return regions, occupied, writes


def lower_steps(steps, results):
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a nonempty array")
    instructions = []
    labels = {}
    for index, step in enumerate(steps, 1):
        context = f"step {index}"
        op = step.get("op") if isinstance(step, dict) else None
        if not isinstance(op, str) or op not in OPERANDS:
            raise ValueError(f"{context} has an unknown operation {op!r}")
        fields(step, OPERANDS[op] | {"op"}, {"label", "at_cycle"}, context)
        label = None
        if "label" in step:
            label = identifier(step["label"], f"{context}.label")
            if label in labels:
                raise ValueError(f"{context} has a duplicate label {label}")
            labels[label] = len(instructions)
        at_cycle = None
        if "at_cycle" in step:
            at_cycle = integer(step["at_cycle"], 0, CAPACITY * MAX_DELAY, f"{context}.at_cycle")

        cycles = 0 if op == "stop" else 2
        if "cycles" in step:
            limit = (CAPACITY - 1) * MAX_DELAY if op == "delay" else MAX_DELAY
            cycles = integer(step["cycles"], 2, limit, f"{context}.cycles")
        input_name = None
        if "input" in step:
            input_name = step["input"]
            if not isinstance(input_name, str) or input_name not in INPUTS:
                raise ValueError(f"{context}.input must name ui[3], uio[0], or uio[1]")
        level = integer(step["level"], 0, 1, f"{context}.level") if "level" in step else None
        target = identifier(step["target"], f"{context}.target") if "target" in step else None

        if op == "delay":
            while cycles > MAX_DELAY:
                span = min(MAX_DELAY, cycles - 2)
                instructions.append(Instruction(op, f"WAIT {span}", span, label, at_cycle))
                cycles -= span
                label, at_cycle = None, None
            assembly = f"WAIT {cycles}"
        elif op == "drive":
            assembly = f"OD {integer(step['low'], 0, 3, f'{context}.low')}, {cycles}"
        elif op == "set":
            assembly = f"SET {integer(step['pins'], 0, 63, f'{context}.pins')}, {cycles}"
        elif op == "await":
            assembly = f"WAIT_PIN {level}, {cycles}, {INPUTS[input_name]}"
        elif op == "capture":
            assembly = f"SAMPLE {cycles}, {INPUTS[input_name]}"
        elif op == "save":
            name = identifier(step["result"], f"{context}.result")
            if name not in results:
                raise ValueError(f"{context} refers to undeclared result {name}")
            assembly = f"STORE {results[name]}"
        elif op == "branch":
            assembly = f"BRANCH_SAMPLE {level}, {target}"
        elif op == "goto":
            assembly = f"JUMP {target}"
        else:
            assembly = "HALT"

        instructions.append(Instruction(op, assembly, cycles, label, at_cycle, target, input_name, level))
        if len(instructions) > CAPACITY:
            raise ValueError(f"{context} makes the program exceed {CAPACITY} words")
    return instructions, labels


def timing(instructions, labels):
    arrivals = {0: Arrival()}
    operations = []
    external_waits = []
    halts = []
    for address, instruction in enumerate(instructions):
        if address not in arrivals:
            raise ValueError(f"word {address} is unreachable")
        arrival = arrivals[address]
        op = instruction.op
        waits = arrival.waits
        if op == "await":
            # The input may already match when first checked. Until it matches,
            # this opcode remains active and adds an unbounded number of cycles.
            external_waits.append({"address": address, "input": instruction.input_name,
                                   "level": instruction.level})
            waits = waits | {address}
        if instruction.at_cycle is not None and (waits or
                arrival.earliest != instruction.at_cycle or arrival.latest != instruction.at_cycle):
            raise ValueError(f"word {address} cannot execute exactly at cycle {instruction.at_cycle}")
        operations.append({"address": address, "op": op, "label": instruction.label,
                           "min_controlled_cycle": arrival.earliest,
                           "max_controlled_cycle": arrival.latest,
                           "controlled_cycles_to_successor": instruction.cycles,
                           "external_wait_addresses": sorted(waits)})
        if op == "stop":
            halts.append(arrival)
            continue

        if op == "branch" and not arrival.sampled:
            raise ValueError(f"word {address} branches before a capture on some path")
        successors = [] if op == "goto" else [address + 1]
        if instruction.target is not None:
            destination = labels.get(instruction.target, -1)
            if destination <= address:
                raise ValueError(f"word {address} needs a defined forward target: {instruction.target}")
            successors.append(destination)
        after = Arrival(arrival.earliest + instruction.cycles, arrival.latest + instruction.cycles,
                        waits, arrival.sampled or op == "capture")
        for successor in successors:
            if successor == len(instructions):
                raise ValueError(f"word {address} can run past the program without a stop")
            arrivals[successor] = arrivals[successor].merge(after) if successor in arrivals else after

    return {"min_controlled_cycles_to_halt": min(halt.earliest for halt in halts),
            "max_controlled_cycles_to_halt": max(halt.latest for halt in halts),
            "wall_clock_bounded": not external_waits, "external_waits": external_waits,
            "instructions": operations}


def compile_protocol(description):
    fields(description, {"steps"}, {"clock_hz", "data", "results", "max_controlled_cycles"}, "protocol")
    integer(description.get("clock_hz", CLOCK_HZ), CLOCK_HZ, CLOCK_HZ, "clock_hz")
    regions, occupied, writes = memory(description)
    instructions, labels = lower_steps(description["steps"], regions["results"])
    for address, name in occupied.items():
        if address < len(instructions):
            raise ValueError(f"{name} overlaps code at address {address}")
    report = timing(instructions, labels)
    if "max_controlled_cycles" in description:
        limit = integer(description["max_controlled_cycles"], 0, CAPACITY * MAX_DELAY, "max_controlled_cycles")
        if report["max_controlled_cycles_to_halt"] > limit:
            raise ValueError(f"controlled timing budget of {limit} cycles exceeded")

    source = "\n".join((f"{item.label}: " if item.label else "") + item.assembly for item in instructions) + "\n"
    code = assemble(source)
    writes.update(enumerate(code))
    return {"clock_hz": CLOCK_HZ, "entry_address": 0, "assembly": source,
            "writes": [{"address": address, "word": f"{writes[address]:06x}"} for address in sorted(writes)],
            "memory": {"capacity_words": CAPACITY, "code_words": len(code), **regions,
                       "free_words": CAPACITY - len(code) - len(occupied)},
            "timing": report}


def unique_json_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field {key!r}")
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        description = json.loads(args.source.read_text(encoding="utf-8"), object_pairs_hook=unique_json_fields)
        result = compile_protocol(description)
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
