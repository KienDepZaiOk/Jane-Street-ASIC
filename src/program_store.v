// SPDX-License-Identifier: Apache-2.0
`default_nettype none

// A single-clock program store with banked, one-hot read selection.
// A read concurrent with a write returns the old data.
module program_store (
    input  wire        clk,
    input  wire        write_enable,
    input  wire [6:0]  write_address,
    input  wire [23:0] write_data,
    input  wire [6:0]  read_address,
    output reg  [23:0] read_data
);
    wire [7:0] select_bank;
    wire [15:0] select_word;
    wire [23:0] bank_data [0:7];
    reg [23:0] selected_data;

    always @(posedge clk)
        read_data <= selected_data;

    for (genvar word = 0; word < 16; word = word + 1) begin : read_decode
        assign select_word[word] = read_address[3:0] == word;
    end

    for (genvar bank = 0; bank < 8; bank = bank + 1) begin : bank_store
        wire [23:0] words [0:15];
        reg [23:0] selected_word;

        assign select_bank[bank] = read_address[6:4] == bank;
        for (genvar word = 0; word < 16; word = word + 1) begin : word_store
            localparam [6:0] ADDRESS = bank * 16 + word;
            reg [23:0] contents;

            always @(posedge clk)
                if (write_enable && write_address == ADDRESS)
                    contents <= write_data;

            assign words[word] = contents;
        end

        always @* begin
            selected_word = 24'b0;
            for (integer word = 0; word < 16; word = word + 1)
                selected_word = selected_word | (words[word] & {24{select_word[word]}});
        end
        assign bank_data[bank] = selected_word;
    end

    always @* begin
        selected_data = 24'b0;
        for (integer bank = 0; bank < 8; bank = bank + 1)
            selected_data = selected_data | (bank_data[bank] & {24{select_bank[bank]}});
    end
endmodule
