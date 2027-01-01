from copy import deepcopy
from itertools import product
from pathlib import Path
import random
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from compile_protocol import compile_protocol
from isa_timing_reference import check_translation, execute
from ps2 import ps2_protocol
from spi_trigger import trigger_protocol


class IndependentTimingTests(unittest.TestCase):
    def test_all_spi_response_bytes_for_sixty_firmware_profiles(self):
        profiles = product(range(4), (6, 25, 4097), (1, 0x80, 0x55, 0xa5, 0xff))
        randomization = random.Random(0x6134)
        for mode, half, mask in profiles:
            command, expected = randomization.sample(range(256), 2)
            description = trigger_protocol(command, expected, mask, mode, half)
            image = compile_protocol(description)
            decoded = check_translation(description, image)
            release = 18 * half
            idle = mode & 2
            spi_edges = [(index * half, idle ^ (0 if index & 1 else 2)) for index in range(2, 18)]
            command_bits = [int(bit) for bit in f"{command:08b}"]
            for reply in range(256):
                bits = [int(bit) for bit in f"{reply:08b}"]

                def miso(source, cycle):
                    self.assertEqual(source, 0)
                    return bits[(cycle // half - 2) // 2]

                halt, events, stores = execute(decoded, miso)
                self.assertEqual(halt, release + 10)
                self.assertEqual(stores, {127: int(f"{reply:08b}"[::-1], 2) << 2})
                self.assertEqual([(cycle, bit) for cycle, op, bit in events if op == "capture"],
                                 [((2 + (mode & 1) + 2 * bit) * half + 2, bits[bit]) for bit in range(8)])
                pins = [(cycle, value) for cycle, op, value in events if op == "set"]
                self.assertEqual([cycle for cycle, value in pins if value & 1],
                                 [0, release, release + 8])
                self.assertEqual([(cycle, value & 2) for cycle, value in pins if half < cycle < release],
                                 spi_edges)
                self.assertEqual([int(bool(value & 4)) for cycle, value in pins
                                  if half < cycle < release and ((value & 2) != idle) != bool(mode & 1)],
                                 command_bits)
                match = (reply & mask) == (expected & mask)
                self.assertEqual([cycle for cycle, value in pins if value & 8], [release] if match else [])

    def test_all_nonzero_masks_compile_for_each_spi_mode(self):
        for mode, mask in product(range(4), range(1, 256)):
            description = trigger_protocol(0x96, 0x42, mask, mode)
            image = compile_protocol(description)
            instructions = check_translation(description, image)
            self.assertLessEqual(len(instructions), 66)

    def test_ps2_and_exact_capacity_are_independently_decoded(self):
        for command in (0x00, 0x55, 0xee, 0xff):
            description = ps2_protocol(command)
            self.assertEqual(len(check_translation(description, compile_protocol(description))), 81)
        full = {"steps": [{"op": "delay", "cycles": 127 * 4097}, {"op": "stop"}]}
        self.assertEqual(len(check_translation(full, compile_protocol(full))), 128)

    def test_randomized_controlled_cycles_with_independent_external_stalls(self):
        generator = random.Random(0xA97)
        for trial in range(128):
            drive, wait_a, sample, wait_b, output = [generator.randint(2, 45) for _ in range(5)]
            conditional = generator.choice((2, 17, 4097, 4098, 8200))
            description = {
                "steps": [{"op": "drive", "low": trial % 4, "cycles": drive, "at_cycle": 0},
                          {"op": "await", "input": "uio[0]", "level": 1, "cycles": wait_a},
                          {"op": "capture", "input": "ui[3]", "cycles": sample},
                          {"op": "branch", "level": 1, "target": "second"},
                          {"op": "delay", "cycles": conditional},
                          {"op": "await", "label": "second", "input": "uio[1]", "level": 0, "cycles": wait_b},
                          {"op": "set", "pins": trial % 64, "cycles": output},
                          {"op": "save", "result": "sample"}, {"op": "stop"}],
                "data": {"guard": {"word": 0x543210, "address": 100}},
                "results": {"sample": {"address": 127}},
            }
            image = compile_protocol(description)
            instructions = check_translation(description, image)
            self.assertFalse(image["timing"]["wall_clock_bounded"])
            for bit, stall_a, stall_b in product((0, 1), range(4), range(4)):
                halt, events, stores = execute(instructions, lambda src, _: (bit, 1, 0)[src],
                                               lambda src, _level, _time: (0, stall_a, stall_b)[src])
                set_time = drive + wait_a + sample + 2 + conditional * (1 - bit) + wait_b + stall_a + stall_b
                self.assertEqual(halt, set_time + output + 2)
                self.assertEqual(events, [(0, "drive", trial % 4), (drive + wait_a + stall_a, "capture", bit),
                                          (set_time, "set", trial % 64)])
                self.assertEqual(stores, {127: bit * 512})

    def test_balanced_diamond_and_sparse_report(self):
        description = {"steps": [
            {"op": "capture", "input": "ui[3]", "cycles": 2},
            {"op": "branch", "level": 1, "target": "other"},
            {"op": "delay", "cycles": 2}, {"op": "goto", "target": "join"},
            {"op": "delay", "cycles": 4, "label": "other"},
            {"op": "stop", "label": "join", "at_cycle": 8},
        ]}
        code = check_translation(description, compile_protocol(description))
        self.assertEqual([execute(code, lambda *_: bit)[0] for bit in (0, 1)], [8, 8])

    def test_injected_word_schedule_and_memory_faults_are_detected(self):
        description = trigger_protocol(0x96, 0x42, 0xff)
        image = compile_protocol(description)
        check_translation(description, image)
        for opcode, bit in (("8", 7), ("1", 8), ("6", 0)):
            altered = deepcopy(image)
            record = next(word for word in altered["writes"] if word["word"].startswith(opcode))
            record["word"] = f"{int(record['word'], 16) ^ (1 << bit):06x}"
            with self.assertRaises(AssertionError):
                check_translation(description, altered)
        altered = deepcopy(image)
        altered["timing"]["instructions"][5]["min_controlled_cycle"] += 1
        with self.assertRaises(AssertionError):
            check_translation(description, altered)
        description = ps2_protocol()
        altered = compile_protocol(description)
        stalled = next(op for op in altered["timing"]["instructions"] if op["op"] == "await")
        stalled["external_wait_addresses"].clear()
        with self.assertRaises(AssertionError):
            check_translation(description, altered)

    def test_rejects_illegal_spi_and_compiler_inputs(self):
        for half in (5, 4098):
            with self.assertRaisesRegex(ValueError, "half_cycles"):
                trigger_protocol(0x96, 0x42, 0xff, half_cycles=half)
        for mode in (-1, 4, True):
            with self.assertRaisesRegex(ValueError, "mode"):
                trigger_protocol(0x96, 0x42, 0xff, mode)
        for mask in (0, 256):
            with self.assertRaisesRegex(ValueError, "mask"):
                trigger_protocol(0x96, 0x42, mask)
        for value in (-1, 256):
            with self.assertRaisesRegex(ValueError, "command"):
                trigger_protocol(value, 0x42, 0xff)
            with self.assertRaisesRegex(ValueError, "expected"):
                trigger_protocol(0x96, value, 0xff)
        description = trigger_protocol(0x96, 0x42, 0xff)
        description["results"]["reply"]["address"] = 126
        with self.assertRaisesRegex(ValueError, "overlaps"):
            compile_protocol(description)
        description = trigger_protocol(0x96, 0x42, 0xff)
        description["max_controlled_cycles"] -= 1
        with self.assertRaisesRegex(ValueError, "timing budget"):
            compile_protocol(description)


if __name__ == "__main__":
    unittest.main()
