// Track one arbitrary address across writes and registered reads.
// A coincident read must return the old word.
(* anyconst *) reg [6:0] f_address;
reg f_known = 0;
reg [23:0] f_value;
reg f_check_read = 0;
reg [23:0] f_expected_read;
always @(posedge clk) begin
    if (f_check_read)
        assert(read_data == f_expected_read);
    f_check_read <= f_known && read_address == f_address;
    f_expected_read <= f_value;
    if (write_enable && write_address == f_address) begin
        f_known <= 1;
        f_value <= write_data;
    end
end
