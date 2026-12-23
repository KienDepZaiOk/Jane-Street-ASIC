"""Generate deterministic example programs and optionally replay them in RTL."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from assemble import assemble
from dshot import dshot_rx_source, dshot_tx_source
from i2c_controller import i2c_source
from manchester import manchester_rx_source, manchester_tx_source
from spi_controller import spi_source
from uart_rx import uart_rx_source
from uart_tx import uart_source


def examples():
    yield "uart-tx-115200", uart_source(b"U\x00", baud=115200)
    yield "uart-tx-57600", uart_source(b"\xa6\xff", baud=57600)
    yield "uart-rx", uart_rx_source(3)
    for mode in range(4):
        yield f"spi-mode{mode}", spi_source(bytes.fromhex("9635"), mode)
    yield "i2c-write", i2c_source(0x52, "write", 0x96, 100000)
    yield "i2c-read", i2c_source(0x52, "read", None, 400000)
    yield "i2c-repeated-read", i2c_source(0x52, "repeated-read", None, 400000)
    yield "manchester-tx", manchester_tx_source(bytes.fromhex("96a5"))
    yield "manchester-rx", manchester_rx_source(2)
    for rate, value, telemetry in ((150, 0, False), (300, 2047, True), (600, 0x5A3, True)):
        yield f"dshot-tx-{rate}", dshot_tx_source(value, rate, telemetry)
        yield f"dshot-rx-{rate}", dshot_rx_source(rate)


def generate(output):
    output.mkdir(parents=True, exist_ok=True)
    manifest = []
    for name, source in examples():
        words = assemble(source)
        files = {f"{name}.wave": source.encode("ascii"),
                 f"{name}.hex": "".join(f"{word:06x}\n" for word in words).encode("ascii")}
        hashes = {}
        for filename, data in files.items():
            (output / filename).write_bytes(data)
            hashes[filename] = hashlib.sha256(data).hexdigest()
        manifest.append({"name": name, "words": len(words), "sha256": hashes})
    (output / "manifest.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode("utf-8"))
    print(f"Generated {len(manifest)} programs in {output}", flush=True)


def simulate(output):
    test_dir = Path(__file__).resolve().parents[1] / "test"
    env = dict(os.environ, WAVE_DEMO_DIR=str(output), PWD=str(test_dir))
    results = output / "rtl-results.xml"
    with (output / "rtl.log").open("w", encoding="utf-8") as log:
        subprocess.run(["make", "GATES=no", "FST=-none", f"COCOTB_RESULTS_FILE={results}"],
                       cwd=test_dir, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
    subprocess.run([sys.executable, "-m", "cocotb_tools.check_results", str(results)], check=True)
    print(f"RTL replay passed; evidence in {results}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--simulate", action="store_true", help="run the RTL regression against generated images")
    args = parser.parse_args()
    output = args.output.resolve()
    generate(output)
    if args.simulate:
        simulate(output)


if __name__ == "__main__":
    main()
