// SPDX-License-Identifier: Apache-2.0
`default_nettype none

module tt_um_janestreet_wave_engine (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
    wire reset = !rst_n || !ena;
    wire [5:0] pins;
    wire [1:0] od_low;
    wire running;
    wire host_miso;
    assign uo_out = {running, host_miso, pins};
    assign uio_out = 8'b0;
    assign uio_oe = {6'b0, od_low};
    wire _unused = &{ui_in[7:4], uio_in[7:2], 1'b0};

    localparam [7:0] HOST_WRITE = 8'h01, HOST_READ = 8'h02,
                     HOST_START = 8'h03, HOST_STOP = 8'h04;

    // Oversample the host interface in the ASIC clock domain.
    reg [1:0] cs_sync, sck_sync, mosi_sync;
    reg last_cs, last_sck;
    reg [39:0] frame;
    reg [5:0] bit_count;
    reg [6:0] read_address;
    reg reading;
    wire [15:0] next_header = {frame[14:0], mosi_sync[1]};
    wire frame_complete = cs_sync[1] && !last_cs && bit_count == 6'd40;
    wire [7:0] command = frame[39:32];
    wire [6:0] address = frame[30:24];
    wire address_ok = !frame[31];
    wire [23:0] read_word;
    wire [4:0] read_bit = 5'd7 - bit_count[4:0]; // (39 - count) modulo 32
    assign host_miso = reading && !running && !cs_sync[1]
                     && bit_count >= 6'd16 && bit_count < 6'd40
                     ? read_word[read_bit] : 1'b0;

    always @(posedge clk) begin
        if (reset) begin
            cs_sync <= 2'b11;
            sck_sync <= 2'b00;
            mosi_sync <= 2'b00;
            last_cs <= 1'b1;
            last_sck <= 1'b0;
            frame <= 40'b0;
            bit_count <= 6'd0;
            read_address <= 7'd0;
            reading <= 1'b0;
        end else begin
            cs_sync <= {cs_sync[0], ui_in[0]};
            sck_sync <= {sck_sync[0], ui_in[1]};
            mosi_sync <= {mosi_sync[0], ui_in[2]};
            last_cs <= cs_sync[1];
            last_sck <= sck_sync[1];
            if (cs_sync[1]) begin
                bit_count <= 6'd0;
                reading <= 1'b0;
            end else if (sck_sync[1] && !last_sck && bit_count < 6'd41) begin
                frame <= {frame[38:0], mosi_sync[1]};
                bit_count <= bit_count + 6'd1;
                if (bit_count == 6'd15) begin
                    read_address <= next_header[6:0];
                    reading <= next_header[15:7] == {HOST_READ, 1'b0} && !running;
                end
            end
        end
    end

    wave_engine engine (
        .clk(clk), .reset(reset), .pins(pins), .running(running),
        .pin_in({uio_in[1:0], ui_in[3]}), .od_low(od_low),
        .write_word(frame_complete && address_ok && command == HOST_WRITE),
        .start(frame_complete && address_ok && command == HOST_START),
        .stop(frame_complete && command == HOST_STOP),
        .host_address(address), .write_data(frame[23:0]),
        .read_address(read_address), .read_word(read_word)
    );
endmodule
