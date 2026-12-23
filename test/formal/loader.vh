// Properties inserted into a temporary copy of the top-level loader.
reg f_past_valid = 0;
always @(posedge clk) begin
    f_past_valid <= 1;
    if (!f_past_valid) assume(reset);
    if (f_past_valid) begin
        assert(bit_count <= 41);
        if ($past(reset)) begin
            assert(bit_count == 0 && !reading && frame == 0);
            assert(cs_sync == 3 && sck_sync == 0 && mosi_sync == 0);
            assert(!running && uio_oe == 0);
        end else begin
            assert(cs_sync == $past({cs_sync[0], ui_in[0]}));
            assert(sck_sync == $past({sck_sync[0], ui_in[1]}));
            assert(mosi_sync == $past({mosi_sync[0], ui_in[2]}));
            if ($past(cs_sync[1])) begin
                assert(bit_count == 0 && !reading);
            end else if ($past(sck_sync[1] && !last_sck && bit_count < 41)) begin
                assert(bit_count == $past(bit_count) + 6'd1);
                assert(frame == $past({frame[38:0], mosi_sync[1]}));
                if ($past(bit_count == 15)) begin
                    assert(read_address == $past(next_header[6:0]));
                    assert(reading == $past(next_header[15:7] == {HOST_READ, 1'b0} && !running));
                end
            end else begin
                assert(bit_count == $past(bit_count));
                assert(frame == $past(frame));
            end
        end
    end
    assert(uio_out == 0 && uio_oe[7:2] == 0);
    if (frame_complete) assert(cs_sync[1] && !last_cs && bit_count == 40);
    if (running || cs_sync[1] || !reading || bit_count < 16 || bit_count >= 40)
        assert(!host_miso);
end
