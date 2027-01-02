import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
from isa_timing_reference import decode, execute, image_words
from resident_demo import resident_image


class ResidentImageTests(unittest.TestCase):
    def test_layout_and_program_isolation_for_every_spi_mask(self):
        for mask in range(1, 256):
            image = resident_image(mask=mask)
            words = image_words(image)
            spi = image["programs"]["spi"]
            uart = image["programs"]["uart"]
            occupied = set(range(spi["words"])) | set(range(uart["entry"], uart["entry"] + uart["words"])) | {126, 127}
            self.assertEqual(set(words), occupied)
            self.assertEqual(image["occupied_words"], len(occupied))
            self.assertLessEqual(len(occupied), 90)
            self.assertEqual(image["free_words"], 128 - len(occupied))
            self.assertEqual(image["data"], {"guard": 126})
            self.assertEqual(image["results"], {"reply": 127})
            for address in range(spi["words"]):
                operation = decode(words[address])
                if operation.target is not None:
                    self.assertLess(address, operation.target)
                    self.assertLess(operation.target, spi["words"])
                if operation.name == "save":
                    self.assertEqual(operation.operand, 127)
            uart_code = [decode(words[address]) for address in range(uart["entry"], uart["entry"] + uart["words"])]
            self.assertEqual([op.name for op in uart_code], ["set"] * 11 + ["stop"])
            self.assertTrue(all(op.target is None for op in uart_code))

    def test_uart_bytes_remain_position_independent(self):
        for byte in (0, 0xff, 0x55, 0xa6):
            for address in (66, 80, 114):
                image = resident_image(uart_byte=byte, uart_address=address)
                words = image_words(image)
                code = [decode(words[pc]) for pc in range(address, address + 12)]
                halt, events, stores = execute(code, lambda *_: self.fail("UART TX sampled an input"))
                levels = [1, 0, *((byte >> bit) & 1 for bit in range(8)), 1]
                self.assertEqual(events, [(index * 50, "set", level) for index, level in enumerate(levels)])
                self.assertEqual(halt, 550)
                self.assertEqual(stores, {})

    def test_rejects_overlap_and_overflow(self):
        for address in (0, 65, 115, 126, 127):
            with self.assertRaisesRegex(ValueError, "overlaps|exceeds"):
                resident_image(uart_address=address)
        with self.assertRaises(ValueError):
            resident_image(first="both")
        with self.assertRaises(ValueError):
            resident_image(uart_byte=256)

    def test_cli_preserves_judge_selections(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "image.json"
            subprocess.run([sys.executable, str(TOOLS / "resident_demo.py"), str(output),
                            "--uart-byte", "0x55", "--command", "0xa5", "--expected", "0x29",
                            "--mask", "0x0f", "--first", "spi"], check=True)
            observed = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(observed, resident_image(0x55, 0xa5, 0x29, 0x0f, "spi"))
            self.assertEqual(observed["plan"], ["spi", "uart"] * 50)


if __name__ == "__main__":
    unittest.main()
