//==============================================================
// Project : PTLC (Pedestrian Traffic Light Controller)
// Module  : PTLC
// Course  : CPE 3101L - Introduction to HDL
// Authors : <FamilyName1, FirstName>, <FamilyName2, FirstName>
//
// Function:
//   Moore FSM controlling a vehicle traffic light and a
//   pedestrian signal at a crossing. Vehicle light stays GREEN
//   (pedestrian DON'T WALK) until REQUEST is pressed. The request
//   is registered, and once GREEN_DONE is asserted the sequence
//   runs: YELLOW -> RED + WALK -> RED + DON'T WALK -> GREEN.
//   Each phase ends when its *_DONE timer input is asserted.
//   Requests during a crossing sequence are ignored.
//   CLK is negative-edge triggered; nRESET is asynchronous,
//   active low, and returns the FSM to GREEN_IDLE.
//==============================================================


module PTLC (
    input  wire CLK,          // negative-edge clock
    input  wire nRESET,       // async active-low reset
    input  wire REQUEST,      // pedestrian button (sync, active high)
    input  wire GREEN_DONE,   // min. vehicle green time elapsed
    input  wire YELLOW_DONE,  // yellow time elapsed
    input  wire WALK_DONE,    // pedestrian walk time elapsed
    input  wire CLEAR_DONE,   // crossing clear time elapsed
    output reg  VEHICLE_GREEN,
    output reg  VEHICLE_YELLOW,
    output reg  VEHICLE_RED,
    output reg  WALK,
    output reg  DONT_WALK
);

    // State encoding
    localparam [2:0] GREEN_IDLE = 3'd0,  // green, no request
                     GREEN_PEND = 3'd1,  // green, request registered
                     YELLOW     = 3'd2,  // vehicle yellow
                     WALK_ST    = 3'd3,  // vehicle red, pedestrian walk
                     CLEAR      = 3'd4;  // vehicle red, pedestrian clearing

    reg [2:0] state, next_state;

    // State register: negedge clock, asynchronous active-low reset
    always @(negedge CLK or negedge nRESET) begin
        if (!nRESET)
            state <= GREEN_IDLE;
        else
            state <= next_state;
    end

    // Next-state logic
    always @(*) begin
        next_state = state;
        case (state)
            GREEN_IDLE: if (REQUEST)     next_state = GREEN_PEND;
            GREEN_PEND: if (GREEN_DONE)  next_state = YELLOW;
            YELLOW:     if (YELLOW_DONE) next_state = WALK_ST;
            WALK_ST:    if (WALK_DONE)   next_state = CLEAR;
            CLEAR:      if (CLEAR_DONE)  next_state = GREEN_IDLE;
            default:                     next_state = GREEN_IDLE;
        endcase
    end

    // Output logic (Moore: depends on state only)
    always @(*) begin
        VEHICLE_GREEN  = 1'b0;
        VEHICLE_YELLOW = 1'b0;
        VEHICLE_RED    = 1'b0;
        WALK           = 1'b0;
        DONT_WALK      = 1'b0;
        case (state)
            GREEN_IDLE,
            GREEN_PEND: begin VEHICLE_GREEN  = 1'b1; DONT_WALK = 1'b1; end
            YELLOW:     begin VEHICLE_YELLOW = 1'b1; DONT_WALK = 1'b1; end
            WALK_ST:    begin VEHICLE_RED    = 1'b1; WALK      = 1'b1; end
            CLEAR:      begin VEHICLE_RED    = 1'b1; DONT_WALK = 1'b1; end
            default:    begin VEHICLE_GREEN  = 1'b1; DONT_WALK = 1'b1; end
        endcase
    end

endmodule