"""Prove reset, execution, memory and loader safety properties with Yosys SAT.

Run from any directory with Yosys on PATH. The proof-only assertions are
inserted into temporary copies of the unchanged synthesizable RTL.
"""
import argparse
from pathlib import Path
import subprocess


def instrument(source, properties, output):
    text = source.read_text(encoding="utf-8")
    module_end = text.rindex("endmodule")
    output.write_text(text[:module_end] + properties.read_text(encoding="utf-8")
                      + "\n" + text[module_end:], encoding="utf-8")


def prove(yosys, output, name, top, files):
    command = ("read_verilog -formal " + " ".join(file.name for file in files)
               + f"; prep -top {top} -flatten; memory_map; async2sync; chformal -lower; opt; "
               + "sat -verify -prove-asserts -set-assumes -tempinduct -seq 2 -maxsteps 8 "
               + f"-dump_vcd {name}-counterexample.vcd")
    with (output / f"{name}.log").open("w", encoding="utf-8") as log:
        subprocess.run([yosys, "-p", command], cwd=output, stdout=log,
                       stderr=subprocess.STDOUT, check=True)
    print(f"{name}: induction passed", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yosys", default="yosys")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    formal = Path(__file__).resolve().parent
    src = formal.parents[1] / "src"
    engine = output / "engine_formal.v"
    loader = output / "loader_formal.v"
    raw_engine = output / "wave_engine.v"
    instrument(src / "wave_engine.v", formal / "engine.vh", engine)
    instrument(src / "project.v", formal / "loader.vh", loader)
    raw_engine.write_bytes((src / "wave_engine.v").read_bytes())
    prove(args.yosys, output, "engine", "wave_engine", [engine])
    prove(args.yosys, output, "loader", "tt_um_janestreet_wave_engine", [raw_engine, loader])


if __name__ == "__main__":
    main()
