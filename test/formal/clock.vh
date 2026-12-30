// One solver step is half a clock period. Inputs other than clk remain free.
reg f_clock_phase = 0;
always @($global_clock)
    f_clock_phase <= !f_clock_phase;
always @*
    assume(clk == f_clock_phase);
