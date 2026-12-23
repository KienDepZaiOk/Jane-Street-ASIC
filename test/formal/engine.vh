// Properties inserted in a temporary copy of wave_engine for formal checking.
reg f_past_valid = 0;
(* anyconst *) reg [6:0] f_address;

always @(posedge clk) begin
    f_past_valid <= 1;
    if (!f_past_valid) assume(reset);
    if (f_past_valid) begin
        if ($past(reset)) begin
            assert(!running && od_low == 0 && pins == 1);
            assert(written == 0 && samples == 0 && !execute && delay_left == 0);
            assert(pin_meta == 7 && pin_sync == 7);
        end else begin
            assert(pin_meta == $past(pin_in));
            assert(pin_sync == $past(pin_meta));
        end

        if ($past(reset || stop)) assert(!running && od_low == 0);
        if ($past(!reset && !stop && !running && start)) begin
            assert(running && pc == $past(host_address));
            assert(samples == 0 && !execute && delay_left == 0);
        end
        if ($past(!reset && !running && !start && !stop)) assert(!running);
        if ($past(!reset && !stop && running && delay_left != 0)) begin
            assert(running && pc == $past(pc));
            assert(delay_left == $past(delay_left) - 12'd1);
            assert(pins == $past(pins) && od_low == $past(od_low));
            assert(samples == $past(samples));
        end
        if ($past(!reset && !stop && running && delay_left == 0 && !execute)) begin
            assert(running && execute && pc == $past(pc));
            assert(pins == $past(pins) && od_low == $past(od_low));
        end
        if ($past(!reset && !stop && running && execute && delay_left == 0)) begin
            if ($past(!word_valid || opcode == 0 || opcode > 8)) begin
                assert(!running && od_low == 0);
            end else if ($past(opcode == OP_WAIT_PIN && selected_pin != instruction[0])) begin
                assert(running && execute && pc == $past(pc) && delay_left == 0);
                assert(pins == $past(pins) && od_low == $past(od_low));
            end else begin
                assert(running && !execute && delay_left == $past(instruction[19:8]));
                if ($past(opcode == OP_JUMP || (opcode == OP_BRANCH_SAMPLE && samples[9] == instruction[7])))
                    assert(pc == $past(instruction[6:0]));
                else assert(pc == $past(pc) + 7'd1);
                if ($past(opcode == OP_SET)) assert(pins == $past(instruction[5:0]));
                else assert(pins == $past(pins));
                if ($past(opcode == OP_OD)) assert(od_low == $past(instruction[1:0]));
                else assert(od_low == $past(od_low));
                if ($past(opcode == OP_SAMPLE)) assert(samples == $past({selected_pin, samples[9:1]}));
                else assert(samples == $past(samples));
            end
        end

        // Symbolic address ranges over every one of the 128 memory words.
        if ($past(!reset && accept_write && host_address == f_address)) begin
            assert(written[f_address] && memory[f_address] == $past(write_data));
        end else if ($past(!reset && store && instruction[6:0] == f_address)) begin
            assert(written[f_address] && memory[f_address] == $past({14'b0, samples}));
        end else begin
            assert(memory[f_address] == $past(memory[f_address]));
            if (!$past(reset)) assert(written[f_address] == $past(written[f_address]));
        end
    end
    assert(!running || !accept_write);
    assert(word_valid || read_word == 0);
end
