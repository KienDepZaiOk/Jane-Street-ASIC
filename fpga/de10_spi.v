// SPDX-License-Identifier: Apache-2.0
`default_nettype none

module de10_spi(input wire CLOCK_50);
    wire [42:0] source;
    wire [63:0] probe;

    altsource_probe #(
        .instance_id("SPI5"), .source_width(43), .probe_width(64),
        .enable_metastability("YES"), .source_initial_value("0")
    ) jtag (
        .source(source), .probe(probe), .source_clk(CLOCK_50), .source_ena(1'b1)
    );

    spi_fixture fixture(.clk(CLOCK_50), .source(source), .probe(probe));
endmodule

// The JTAG mailbox submits an actual 40-bit serial frame to the ASIC port
// or controls the independent on-FPGA peer and waveform sampler.
module spi_fixture(
    input wire clk,
    input wire [42:0] source,
    output wire [63:0] probe
);
    reg [7:0] reset_pipe = 8'b0;
    always @(posedge clk) reset_pipe <= {reset_pipe[6:0], 1'b1};
    wire rst_n = reset_pipe[7];

    reg [42:0] mailbox;
    always @(posedge clk) mailbox <= source;
    reg acknowledged, active_toggle;
    reg [31:0] response;
    reg [39:0] packet;
    reg [23:0] host_reply;
    reg host_cs, host_sck, host_mosi;
    reg [5:0] host_bit;
    reg [2:0] ticks;
    localparam IDLE = 2'd0, LOW = 2'd1, HIGH = 2'd2, FINISH = 2'd3;
    reg [1:0] host_state;
    wire pending = mailbox[42] != acknowledged;
    wire arm = pending && host_state == IDLE && !pins[7] && mailbox[41:40] == 2'd1;
    wire [7:0] pins;
    wire miso;
    wire [31:0] capture_word;
    wire capture_done;

    assign probe = {8'hd5, acknowledged, capture_done, pins[7], 21'd0,
                    mailbox[41:40] == 2'd2 ? capture_word : response};

    tt_um_janestreet_wave_engine engine(
        .ui_in({4'b0, miso, host_mosi, host_sck, host_cs}), .uo_out(pins),
        .uio_in(8'b0), .uio_out(), .uio_oe(), .ena(1'b1), .clk(clk), .rst_n(rst_n)
    );

    spi_peer_capture peer(
        .clk(clk), .rst_n(rst_n), .arm(arm), .configure(mailbox[9:0]),
        .pins(pins[3:0]), .miso(miso), .address(mailbox[6:0]),
        .capture_word(capture_word), .done(capture_done)
    );

    always @(posedge clk) begin
        if (!rst_n) begin
            acknowledged <= 0;
            active_toggle <= 0;
            response <= 0;
            packet <= 0;
            host_reply <= 0;
            host_cs <= 1;
            host_sck <= 0;
            host_mosi <= 0;
            host_bit <= 0;
            ticks <= 0;
            host_state <= IDLE;
        end else if (host_state == IDLE) begin
            if (pending && !pins[7]) begin
                if (mailbox[41:40] == 0) begin
                    packet <= mailbox[39:0];
                    active_toggle <= mailbox[42];
                    host_cs <= 0;
                    host_mosi <= mailbox[39];
                    host_bit <= 0;
                    host_reply <= 0;
                    ticks <= 0;
                    host_state <= LOW;
                end else begin
                    acknowledged <= mailbox[42];
                end
            end
        end else if (ticks == 5) begin
            ticks <= 0;
            case (host_state)
                LOW: begin
                    host_reply <= {host_reply[22:0], pins[6]};
                    host_sck <= 1;
                    host_state <= HIGH;
                end
                HIGH: begin
                    host_sck <= 0;
                    if (host_bit == 39) begin
                        host_cs <= 1;
                        host_state <= FINISH;
                    end else begin
                        packet <= {packet[38:0], 1'b0};
                        host_mosi <= packet[38];
                        host_bit <= host_bit + 1'b1;
                        host_state <= LOW;
                    end
                end
                FINISH: begin
                    response <= {8'd0, host_reply};
                    acknowledged <= active_toggle;
                    host_state <= IDLE;
                end
                default: host_state <= IDLE;
            endcase
        end else begin
            ticks <= ticks + 1'b1;
        end
    end
endmodule

module spi_peer_capture(
    input wire clk, rst_n, arm,
    input wire [9:0] configure,
    input wire [3:0] pins,
    output reg miso,
    input wire [6:0] address,
    output reg [31:0] capture_word,
    output reg done
);
    reg [31:0] capture [0:127];
    reg [23:0] previous_samples;
    reg [8:0] sample_index;
    reg armed, active;
    reg prev_cs, prev_sck;
    reg [1:0] mode;
    reg [7:0] reply;
    reg [3:0] shifted;
    wire [7:0] sample = {3'd0, miso, pins};
    wire start = armed && prev_cs && !pins[0];

    always @(posedge clk) begin
        capture_word <= capture[address];
        prev_cs <= pins[0];
        prev_sck <= pins[1];
        if (!rst_n) begin
            armed <= 0;
            active <= 0;
            done <= 0;
            mode <= 0;
            reply <= 0;
            miso <= 0;
            shifted <= 0;
            sample_index <= 0;
            previous_samples <= 0;
        end else if (arm) begin
            armed <= 1;
            active <= 0;
            done <= 0;
            mode <= configure[9:8];
            reply <= configure[7:0];
            miso <= 0;
            shifted <= 0;
            sample_index <= 0;
        end else begin
            if (start) begin
                armed <= 0;
                active <= 1;
                if (!mode[0]) begin
                    miso <= reply[7];
                    shifted <= 1;
                end
            end
            if (active && !pins[0] && !prev_cs && pins[1] != prev_sck &&
                (pins[1] != mode[1]) == mode[0] && shifted < 8) begin
                miso <= reply[7 - shifted[2:0]];
                shifted <= shifted + 1'b1;
            end
            if (start || active) begin
                if (sample_index[1:0] == 3)
                    capture[sample_index[8:2]] <= {sample, previous_samples};
                previous_samples <= {sample, previous_samples[23:8]};
                sample_index <= sample_index + 1'b1;
                if (sample_index == 511) begin
                    active <= 0;
                    done <= 1;
                end
            end
        end
    end
endmodule
`default_nettype wire
