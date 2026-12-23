// SPDX-License-Identifier: Apache-2.0
`default_nettype none

module wave_engine (
    input  wire        clk,
    input  wire        reset,
    input  wire [2:0]  pin_in,
    input  wire        write_word,
    input  wire        start,
    input  wire        stop,
    input  wire [6:0]  host_address,
    input  wire [23:0] write_data,
    input  wire [6:0]  read_address,
    output wire [23:0] read_word,
    output reg  [5:0]  pins,
    output reg  [1:0]  od_low,
    output reg         running
);
    localparam [3:0] OP_SET = 4'h1, OP_WAIT = 4'h2, OP_JUMP = 4'h3;
    localparam [3:0] OP_WAIT_PIN = 4'h4, OP_SAMPLE = 4'h5, OP_STORE = 4'h6;
    localparam [3:0] OP_OD = 4'h7, OP_BRANCH_SAMPLE = 4'h8;
    reg [23:0] memory [0:127];
    reg [127:0] written;
    reg [23:0] instruction;
    reg [6:0] pc;
    reg execute;
    reg [11:0] delay_left;
    reg [2:0] pin_meta, pin_sync;
    reg [9:0] samples;
    wire [6:0] memory_address = running ? pc : read_address;
    wire word_valid = written[memory_address];
    wire accept_write = !reset && !running && write_word;
    wire [3:0] opcode = instruction[23:20];
    wire [1:0] input_select = instruction[2:1];
    wire selected_pin = input_select == 2'd3 ? 1'b1 : pin_sync[input_select];
    wire store = !reset && !stop && running && execute && delay_left == 12'd0
               && word_valid && opcode == OP_STORE;
    wire [6:0] write_address = store ? instruction[6:0] : host_address;
    assign read_word = word_valid ? instruction : 24'b0;

    // Registered read port leaves room for a synchronous memory implementation.
    // Reset clears validity while leaving the data array uninitialized.
    always @(posedge clk) begin
        if (accept_write || store)
            memory[write_address] <= store ? {14'b0, samples} : write_data;
        instruction <= memory[memory_address];
        if (reset)
            written <= 128'b0;
        else if (accept_write || store)
            written[write_address] <= 1'b1;
    end

    always @(posedge clk) begin
        if (reset) begin
            pin_meta <= 3'b111;
            pin_sync <= 3'b111;
        end else begin
            pin_meta <= pin_in;
            pin_sync <= pin_meta;
        end
    end

    always @(posedge clk) begin
        if (reset) begin
            pc <= 7'd0;
            running <= 1'b0;
            execute <= 1'b0;
            delay_left <= 12'd0;
            pins <= 6'b000001;
            od_low <= 2'b00;
            samples <= 10'b0;
        end else if (stop) begin
            running <= 1'b0;
            od_low <= 2'b00;
        end else if (!running) begin
            if (start) begin
                pc <= host_address;
                execute <= 1'b0;
                delay_left <= 12'd0;
                running <= 1'b1;
                samples <= 10'b0;
            end
        end else if (delay_left != 12'd0) begin
            delay_left <= delay_left - 12'd1;
        end else if (!execute) begin
            execute <= 1'b1;
        end else if (word_valid && opcode == OP_WAIT_PIN && selected_pin != instruction[0]) begin
            // Keep the current instruction active until the synchronized input matches.
            execute <= 1'b1;
        end else begin
            execute <= 1'b0;
            if (!word_valid) begin
                running <= 1'b0;
                od_low <= 2'b00;
            end else begin
                delay_left <= instruction[19:8];
                case (opcode)
                    OP_SET, OP_WAIT, OP_WAIT_PIN, OP_SAMPLE, OP_STORE, OP_OD: begin
                        if (opcode == OP_SET)
                            pins <= instruction[5:0];
                        if (opcode == OP_SAMPLE)
                            samples <= {selected_pin, samples[9:1]};
                        if (opcode == OP_OD)
                            od_low <= instruction[1:0];
                        pc <= pc + 7'd1;
                    end
                    OP_JUMP: pc <= instruction[6:0];
                    OP_BRANCH_SAMPLE:
                        pc <= samples[9] == instruction[7] ? instruction[6:0] : pc + 7'd1;
                    default: begin // HALT or reserved opcode
                        running <= 1'b0;
                        od_low <= 2'b00;
                    end
                endcase
            end
        end
    end
endmodule
