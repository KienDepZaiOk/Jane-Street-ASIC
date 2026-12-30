"""Prove reset, execution, memory and loader safety properties with Yosys SAT.

Run from any directory with Yosys on PATH. The proof-only assertions are
inserted into temporary copies of the unchanged synthesizable RTL.
"""
import argparse
from pathlib import Path
import shutil
import subprocess


def instrument(source, properties, output, clock=False):
    text = source.read_text(encoding="utf-8")
    module_end = text.rindex("endmodule")
    clock_properties = properties.with_name("clock.vh").read_text(encoding="utf-8") if clock else ""
    output.write_text(text[:module_end] + clock_properties
                      + properties.read_text(encoding="utf-8") + "\n" + text[module_end:],
                      encoding="utf-8")


def prove(yosys, output, name, top, files, fault=False):
    command = ("read_verilog -formal -sv " + " ".join(file.name for file in files)
               + f"; prep -top {top} -flatten; memory_map; clk2fflogic; chformal -lower; opt; "
               + "sat -verify -prove-asserts -set-assumes -tempinduct -seq 4 -maxsteps 12 "
               + f"-dump_vcd {name}-counterexample.vcd")
    log_path = output / f"{name}.log"
    counterexample = output / f"{name}-counterexample.vcd"
    counterexample.unlink(missing_ok=True)
    with log_path.open("w", encoding="utf-8") as log:
        result = subprocess.run([yosys, "-p", command], cwd=output, stdout=log,
                                stderr=subprocess.STDOUT, check=not fault)
    if fault:
        if result.returncode != 1 or not counterexample.is_file() or "proof did fail" not in log_path.read_text():
            raise RuntimeError("The injected write-guard fault did not produce a counterexample")
        print(f"{name}: expected counterexample", flush=True)
    else:
        print(f"{name}: induction passed", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yosys", default="yosys")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fault-control", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    formal = Path(__file__).resolve().parent
    src = formal.parents[1] / "src"
    engine = output / "engine_formal.v"
    loader = output / "loader_formal.v"
    raw_engine = output / "wave_engine.v"
    raw_memory = output / "program_store.v"
    memory = output / "program_store_formal.v"
    instrument(src / "wave_engine.v", formal / "engine.vh", engine, clock=True)
    instrument(src / "project.v", formal / "loader.vh", loader, clock=True)
    instrument(src / "program_store.v", formal / "program_store.vh", memory, clock=True)
    word_scope = "            assign words[word] = contents;"
    word_invariant = (formal / "store_word.vh").read_text(encoding="utf-8")
    memory_source = memory.read_text(encoding="utf-8")
    if memory_source.count(word_scope) != 1:
        raise RuntimeError("Could not bind the per-word storage invariant")
    memory.write_text(memory_source.replace(word_scope, word_invariant + word_scope), encoding="utf-8")
    shutil.copyfile(src / "program_store.v", raw_memory)
    raw_engine.write_bytes((src / "wave_engine.v").read_bytes())
    prove(args.yosys, output, "engine", "wave_engine", [engine, raw_memory])
    prove(args.yosys, output, "loader", "tt_um_janestreet_wave_engine", [raw_engine, loader, raw_memory])
    prove(args.yosys, output, "store", "program_store", [memory])
    if args.fault_control:
        broken = output / "engine_fault.v"
        guard = "!reset && !running && write_word;"
        instrumented = engine.read_text(encoding="utf-8")
        if instrumented.count(guard) != 1:
            raise RuntimeError("Could not bind the write-guard fault")
        broken.write_text(instrumented.replace(guard, "!reset && write_word;"), encoding="utf-8")
        prove(args.yosys, output, "engine-fault", "wave_engine", [broken, raw_memory], fault=True)


if __name__ == "__main__":
    main()
