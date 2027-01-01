import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
from compile_protocol import compile_protocol
from ps2 import ps2_image


STOP = {"op": "stop"}


class CompilerTests(unittest.TestCase):
    def test_timed_output_and_sparse_load(self):
        result = compile_protocol({
            "clock_hz": 50_000_000,
            "steps": [{"op": "set", "pins": 1, "cycles": 7, "at_cycle": 0},
                      {"op": "drive", "low": 2, "cycles": 2, "at_cycle": 7},
                      {"op": "capture", "input": "uio[0]", "cycles": 2, "at_cycle": 9},
                      {"op": "save", "result": "sample", "at_cycle": 11},
                      {"op": "stop", "at_cycle": 13}],
            "data": {"marker": {"address": 63, "word": 0x123456}},
            "results": {"sample": {"address": 125, "initial": 0xffffff}, "unused": {"address": 127}},
            "max_controlled_cycles": 13,
        })
        self.assertEqual(result["memory"], {"capacity_words": 128, "code_words": 5,
                                           "data": {"marker": 63}, "results": {"sample": 125, "unused": 127},
                                           "free_words": 120})
        self.assertEqual([(entry["address"], entry["word"]) for entry in result["writes"]],
                         [(0, "100501"), (1, "700002"), (2, "500002"), (3, "60007d"),
                          (4, "000000"), (63, "123456"), (125, "ffffff")])
        self.assertEqual(result["entry_address"], 0)
        self.assertTrue(result["timing"]["wall_clock_bounded"])

    def test_delay_split_preserves_cycle_and_label(self):
        result = compile_protocol({"steps": [{"op": "goto", "target": "pulse"},
                                             {"op": "delay", "label": "pulse", "cycles": 4098, "at_cycle": 2},
                                             {"op": "stop", "at_cycle": 4100}]})
        self.assertEqual([entry["word"] for entry in result["writes"]],
                         ["300001", "2ffe00", "200000", "000000"])

    def test_branch_tracks_timing_and_external_dependencies(self):
        steps = [{"op": "capture", "input": "ui[3]", "cycles": 2},
                 {"op": "branch", "level": 1, "target": "end"},
                 {"op": "await", "input": "uio[1]", "level": 0, "cycles": 7},
                 {"op": "stop", "label": "end"}]
        timing = compile_protocol({"steps": steps, "max_controlled_cycles": 11})["timing"]
        self.assertEqual(timing["min_controlled_cycles_to_halt"], 4)
        self.assertEqual(timing["max_controlled_cycles_to_halt"], 11)
        self.assertFalse(timing["wall_clock_bounded"])
        self.assertEqual(timing["external_waits"], [{"address": 2, "input": "uio[1]", "level": 0}])
        self.assertEqual(timing["instructions"][1]["external_wait_addresses"], [])
        self.assertEqual(timing["instructions"][2]["external_wait_addresses"], [2])
        self.assertEqual(timing["instructions"][3]["external_wait_addresses"], [2])

    def test_ps2_words_match_the_verified_gate_image(self):
        result = ps2_image()
        image = bytes.fromhex("".join(entry["word"] for entry in result["writes"]))
        self.assertEqual(hashlib.sha256(image).hexdigest(),
                         "2c744ac19e102f196d3f130dbba422b21649bc5580198d1b28693742f769efbe")
        self.assertEqual(result["memory"]["code_words"], 81)
        self.assertEqual(result["memory"]["results"], {"ack": 125, "start": 126, "reply": 127})
        self.assertEqual(result["memory"]["free_words"], 44)
        self.assertFalse(result["timing"]["wall_clock_bounded"])

    def test_exact_store_capacity(self):
        delay = {"op": "delay", "cycles": 127 * 4097}
        result = compile_protocol({"steps": [delay, STOP]})
        self.assertEqual(result["memory"]["free_words"], 0)
        self.assertEqual(result["writes"][-1], {"address": 127, "word": "000000"})

    def test_invalid_schema_and_operands(self):
        examples = [
            ({"clock_hz": 49_000_000, "steps": [STOP]}, "clock_hz"),
            ({"steps": [{"op": []}]}, "unknown operation"),
            ({"steps": [{"op": "drive", "low": 4, "cycles": 5}, STOP]}, "low"),
            ({"steps": [{"op": "delay", "cycles": True}, STOP]}, "cycles"),
            ({"steps": [{"op": "delay", "cycles": 1}, STOP]}, "cycles"),
            ({"steps": [{"op": "capture", "input": "sda", "cycles": 2}, STOP]}, "input"),
            ({"steps": [{**STOP, "cycles": 2}]}, "unknown fields"),
        ]
        for description, error in examples:
            with self.subTest(description=description), self.assertRaisesRegex(ValueError, error):
                compile_protocol(description)

    def test_invalid_memory(self):
        examples = [
            ({"steps": [{"op": "save", "result": "unknown"}, STOP]}, "undeclared result"),
            ({"steps": [STOP], "results": {"value": {"address": 0}}}, "overlaps code"),
            ({"steps": [STOP], "results": {"x": {"address": 99}, "y": {"address": 99}}}, "overlaps"),
            ({"steps": [STOP], "data": {"x": {"address": 1, "word": 0x1000000}}}, "word"),
            ({"steps": [STOP], "results": {"x": {"address": 128}}}, "address"),
            ({"steps": [{"op": "delay", "cycles": 2}] * 128 + [STOP]}, "exceed 128"),
        ]
        for description, error in examples:
            with self.subTest(description=description), self.assertRaisesRegex(ValueError, error):
                compile_protocol(description)

    def test_invalid_control_flow_and_deadlines(self):
        delay = {"op": "delay", "cycles": 2}
        wait = {"op": "await", "input": "uio[1]", "level": 1, "cycles": 2}
        capture = {"op": "capture", "input": "ui[3]", "cycles": 2}
        branch = {"op": "branch", "level": 1, "target": "end"}
        end = {"op": "stop", "label": "end"}
        examples = [
            ({"steps": [delay]}, "without a stop"),
            ({"steps": [{"op": "goto", "target": "void"}, STOP]}, "defined forward target"),
            ({"steps": [{**delay, "label": "again"}, {"op": "goto", "target": "again"}]}, "forward target"),
            ({"steps": [branch, end]}, "before a capture"),
            ({"steps": [{"op": "goto", "target": "end"}, STOP, end]}, "unreachable"),
            ({"steps": [{**delay, "label": "end"}, end]}, "duplicate label"),
            ({"steps": [delay, {**STOP, "at_cycle": 3}]}, "exactly at cycle"),
            ({"steps": [wait, {**STOP, "at_cycle": 2}]}, "exactly at cycle"),
            ({"steps": [{**wait, "at_cycle": 0}, STOP]}, "exactly at cycle"),
            ({"steps": [capture, branch, delay, {**end, "at_cycle": 4}]}, "exactly at cycle"),
            ({"steps": [delay, STOP], "max_controlled_cycles": 1}, "budget"),
        ]
        for description, error in examples:
            with self.subTest(description=description), self.assertRaisesRegex(ValueError, error):
                compile_protocol(description)

    def test_cli_accepts_json_and_rejects_duplicate_fields(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "input.json"
            output = Path(temporary) / "output.json"
            command = [sys.executable, str(TOOLS / "compile_protocol.py"), str(source), str(output)]
            source.write_text('{"steps": [{"op": "stop"}]}', encoding="ascii")
            subprocess.run(command, check=True)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["writes"],
                             [{"address": 0, "word": "000000"}])
            output.unlink()
            source.write_text('{"steps": [], "steps": [{"op": "stop"}]}', encoding="ascii")
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("duplicate JSON field", result.stderr)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
