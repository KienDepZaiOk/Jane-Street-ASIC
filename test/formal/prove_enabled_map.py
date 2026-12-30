"""Prove the enabled-flop techmap against the CMOS5L Liberty cell function."""

import argparse
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--liberty", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--yosys", default="yosys")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parents[2]
    mapping = (root / "src/dffe_map.v").read_text(encoding="utf-8")
    # Rename the techmap module so Yosys elaborates the real cell instance
    # rather than recognizing its original name as an internal primitive.
    (output / "mapping.v").write_text(mapping.replace("\\$_DFFE_PP_ ", "mapped_ff "), encoding="utf-8")
    (output / "harness.v").write_text("""
module map_check(input clk, enable, data);
    wire q;
    reg reference_value;
    reg valid = 0;
    mapped_ff uut(.C(clk), .E(enable), .D(data), .Q(q));
    always @(posedge clk) begin
        if (enable) begin
            reference_value <= data;
            valid <= 1;
        end
        if (valid) assert(q == reference_value);
    end
endmodule
""", encoding="utf-8")
    command = (f'read_liberty -ignore_miss_func -ignore_miss_dir -ignore_miss_data_latch "{args.liberty.resolve()}"; '
               "read_verilog -formal mapping.v harness.v; prep -top map_check -flatten; "
               "async2sync; chformal -lower; opt; "
               "sat -verify -prove-asserts -tempinduct -seq 2 -maxsteps 8 -dump_vcd counterexample.vcd")
    with (output / "proof.log").open("w", encoding="utf-8") as log:
        subprocess.run([args.yosys, "-p", command], cwd=output, stdout=log,
                       stderr=subprocess.STDOUT, check=True)
    print("Enabled-flop cell mapping: induction passed")


if __name__ == "__main__":
    main()
