# Simulation

From this directory, run `make` and then
`python -m cocotb_tools.check_results results.xml` with the dependencies
in `requirements.txt` installed.

For gate-level simulation, set `PDK_ROOT` to the directory containing
`ihp-sg13cmos5l`, copy the hardened unpowered netlist to
`gate_level_netlist.v`, and run `make GATES=yes`. The same tests exercise
the top-level pins in both modes. For Icarus, Make generates a zero-delay
copy of the CMOS5L standard-cell models with their delayed inputs
connected directly. The PDK files are left intact. Routed timing is
checked separately by static timing analysis.
