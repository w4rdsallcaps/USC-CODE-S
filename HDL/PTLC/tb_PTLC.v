//==============================================================
// Project : PTLC (Pedestrian Traffic Light Controller)
// Module  : tb_PTLC
// Course  : CPE 3101L - Introduction to HDL
// Authors : <FamilyName1, FirstName>, <FamilyName2, FirstName>
//
// Function:
//   Self-checking testbench for the PTLC Moore FSM.
//   Test cases:
//     1. Asynchronous reset at power-up
//     2. Idle: GREEN_DONE without a request has no effect
//     3. Normal crossing, with REQUEST pressed again in
//        PEND/YELLOW/WALK/CLEAR (must be ignored)
//     4. Back-to-back: all *_DONE held high, one state per clock
//     5. Asynchronous reset in the middle of the WALK phase
//   Inputs are driven just after the rising edge of CLK; the DUT
//   samples on the falling edge, so there are no race conditions.
//   A safety monitor flags any illegal output combination.
//==============================================================
`timescale 1ns/1ps

module tb_PTLC;

    // DUT inputs
    reg CLK, nRESET, REQUEST;
    reg GREEN_DONE, YELLOW_DONE, WALK_DONE, CLEAR_DONE;
    // DUT outputs
    wire VEHICLE_GREEN, VEHICLE_YELLOW, VEHICLE_RED, WALK, DONT_WALK;

    integer errors;
    reg [8*30-1:0] TEST;   // text label, shows up in the Wave window

    PTLC dut (
        .CLK(CLK), .nRESET(nRESET), .REQUEST(REQUEST),
        .GREEN_DONE(GREEN_DONE), .YELLOW_DONE(YELLOW_DONE),
        .WALK_DONE(WALK_DONE), .CLEAR_DONE(CLEAR_DONE),
        .VEHICLE_GREEN(VEHICLE_GREEN), .VEHICLE_YELLOW(VEHICLE_YELLOW),
        .VEHICLE_RED(VEHICLE_RED), .WALK(WALK), .DONT_WALK(DONT_WALK)
    );

    // Clock: 10 ns period. DUT acts on the falling edge.
    initial CLK = 1'b1;
    always #5 CLK = ~CLK;

    // Wait for one rising edge, then 1 ns (inputs change here)
    task tick;
        begin
            @(posedge CLK);
            #1;
        end
    endtask

    // Compare outputs to expected values
    task check;
        input g, y, r, w, d;
        input [8*10-1:0] name;
        begin
            if ({VEHICLE_GREEN, VEHICLE_YELLOW, VEHICLE_RED, WALK, DONT_WALK}
                !== {g, y, r, w, d}) begin
                errors = errors + 1;
                $display("[%0t] FAIL: expected %s  G=%b Y=%b R=%b W=%b D=%b, got G=%b Y=%b R=%b W=%b D=%b",
                         $time, name, g, y, r, w, d,
                         VEHICLE_GREEN, VEHICLE_YELLOW, VEHICLE_RED, WALK, DONT_WALK);
            end else
                $display("[%0t] PASS: %s", $time, name);
        end
    endtask

    // One-clock pulse on REQUEST
    task press_request;
        begin
            REQUEST = 1'b1; tick; REQUEST = 1'b0;
        end
    endtask

    // Safety monitor (sampled mid-cycle on the rising edge)
    always @(posedge CLK) begin
        if (VEHICLE_GREEN && VEHICLE_RED) begin
            errors = errors + 1; $display("[%0t] SAFETY FAIL: GREEN and RED both on", $time);
        end
        if (WALK && (VEHICLE_GREEN || VEHICLE_YELLOW)) begin
            errors = errors + 1; $display("[%0t] SAFETY FAIL: WALK while vehicle GREEN/YELLOW", $time);
        end
        if ((VEHICLE_GREEN + VEHICLE_YELLOW + VEHICLE_RED) !== 1) begin
            errors = errors + 1; $display("[%0t] SAFETY FAIL: not exactly one vehicle light on", $time);
        end
        if (WALK === DONT_WALK) begin
            errors = errors + 1; $display("[%0t] SAFETY FAIL: WALK and DONT_WALK not complementary", $time);
        end
    end

    initial begin
        errors = 0;
        nRESET = 1'b0; REQUEST = 1'b0;
        GREEN_DONE = 1'b0; YELLOW_DONE = 1'b0; WALK_DONE = 1'b0; CLEAR_DONE = 1'b0;

        //----------------------------------------------------------
        TEST = "1_RESET";
        tick; tick;
        check(1,0,0,0,1, "RESET_GRN");
        nRESET = 1'b1;
        tick;

        //----------------------------------------------------------
        TEST = "2_IDLE_GREEN_DONE_NO_REQ";
        GREEN_DONE = 1'b1;
        tick; tick;
        check(1,0,0,0,1, "IDLE_HOLD");
        GREEN_DONE = 1'b0;

        //----------------------------------------------------------
        TEST = "3_NORMAL_CROSSING";
        press_request;                         // request registered
        check(1,0,0,0,1, "PEND_GRN");
        tick; tick; tick;                      // GREEN_DONE still low: wait
        check(1,0,0,0,1, "PEND_WAIT");
        press_request;                         // extra request ignored
        GREEN_DONE = 1'b1; tick; GREEN_DONE = 1'b0;
        check(0,1,0,0,1, "YELLOW");
        tick; tick;
        check(0,1,0,0,1, "YEL_HOLD");
        press_request;                         // ignored in YELLOW
        YELLOW_DONE = 1'b1; tick; YELLOW_DONE = 1'b0;
        check(0,0,1,1,0, "RED_WALK");
        tick; tick;
        check(0,0,1,1,0, "WALK_HOLD");
        press_request;                         // ignored in WALK
        WALK_DONE = 1'b1; tick; WALK_DONE = 1'b0;
        check(0,0,1,0,1, "RED_DWALK");
        tick; tick;
        check(0,0,1,0,1, "CLR_HOLD");
        press_request;                         // ignored in CLEAR
        CLEAR_DONE = 1'b1; tick; CLEAR_DONE = 1'b0;
        check(1,0,0,0,1, "BACK_GRN");
        tick; tick; tick;
        check(1,0,0,0,1, "NO_QUEUED");         // ignored requests were not remembered

        //----------------------------------------------------------
        TEST = "4_BACK_TO_BACK_DONE_HIGH";
        GREEN_DONE = 1'b1; YELLOW_DONE = 1'b1; WALK_DONE = 1'b1; CLEAR_DONE = 1'b1;
        tick;
        check(1,0,0,0,1, "B2B_IDLE");
        press_request;
        check(1,0,0,0,1, "B2B_PEND");
        tick; check(0,1,0,0,1, "B2B_YEL");
        tick; check(0,0,1,1,0, "B2B_WALK");
        tick; check(0,0,1,0,1, "B2B_CLR");
        tick; check(1,0,0,0,1, "B2B_GRN");
        GREEN_DONE = 1'b0; YELLOW_DONE = 1'b0; WALK_DONE = 1'b0; CLEAR_DONE = 1'b0;
        tick; tick;

        //----------------------------------------------------------
        TEST = "5_ASYNC_RESET_IN_WALK";
        press_request;
        GREEN_DONE = 1'b1; tick; GREEN_DONE = 1'b0;     // -> YELLOW
        YELLOW_DONE = 1'b1; tick; YELLOW_DONE = 1'b0;   // -> WALK
        tick;
        check(0,0,1,1,0, "WALK_BFR");
        #5;                                // now between clock edges
        nRESET = 1'b0;                     // asynchronous reset
        #1;
        check(1,0,0,0,1, "ASYNC_RST");     // already GREEN, no clock edge needed
        #2 nRESET = 1'b1;
        tick; tick;
        check(1,0,0,0,1, "POST_RST");

        //----------------------------------------------------------
        TEST = "DONE";
        tick; tick;
        if (errors == 0)
            $display("ALL TESTS PASSED");
        else
            $display("TESTS FAILED: %0d error(s)", errors);
        $stop;
    end

endmodule