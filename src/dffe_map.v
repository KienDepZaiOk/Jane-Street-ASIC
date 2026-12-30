// SPDX-License-Identifier: Apache-2.0
// Map a positive-edge, active-high enabled flop to the CMOS5L scan flop.
// SCE selects new data; the normal D input feeds back Q to retain state.
// The asynchronous reset pin is held inactive, matching $_DFFE_PP_.
module \$_DFFE_PP_ (input C, E, D, output Q);
    sg13cmos5l_sdfrbpq_1 _TECHMAP_REPLACE_ (
        .CLK(C),
        .RESET_B(1'b1),
        .D(Q),
        .SCD(D),
        .SCE(E),
        .Q(Q)
    );
endmodule
