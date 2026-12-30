# Keep the existing detailed geometry outside the measured violating nets.
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
read_current_odb
set_propagated_clock [all_clocks]
source $::env(SCRIPTS_DIR)/openroad/common/set_rc.tcl
source $::env(SCRIPTS_DIR)/openroad/common/set_routing_layers.tcl
source $::env(SCRIPTS_DIR)/openroad/common/set_layer_adjustments.tcl
source [file join [file dirname [info script]] edge-eco-pins.tcl]

set block [ord::get_db_block]
set fixed {}
foreach inst [$block getInsts] {
    if {[$inst getPlacementStatus] eq "PLACED"} {
        lappend fixed $inst
        $inst setPlacementStatus FIRM
    }
}
detailed_placement -max_displacement {30 15}

set measured [dict create]
foreach pin [concat $max_capacitance_pins $max_fanout_pins $max_slew_pins] {
    lassign [split $pin /] instance terminal
    set inst [$block findInst $instance]
    if {$inst eq "NULL"} { error "Cannot find extracted pin $pin" }
    set term [$inst findITerm $terminal]
    if {$term eq "NULL"} { error "Cannot find extracted terminal $pin" }
    set net [$term getNet]
    if {$net eq "NULL" || [$net getSigType] ne "SIGNAL" || [llength [$net getBTerms]]} {
        error "Expected an internal signal at $pin"
    }
    dict set measured [$net getName] [expr {$pin in $max_slew_pins}]
}

global_route -start_incremental
set dbu [$block getDbUnitsPerMicron]
set added 0
dict for {name slew_limited} $measured {
    set net [$block findNet $name]
    set positions {}
    set driver {}
    foreach pin [$net getITerms] {
        set term [$pin getMTerm]
        set inst [$pin getInst]
        lassign [$inst getLocation] x y
        switch [$term getIoType] {
            OUTPUT { lappend driver [list $x $y] }
            INPUT { lappend positions [list $x $y [$inst getName]/[$term getName]] }
        }
    }
    if {[llength $driver] != 1 || ![llength $positions]} { error "Unexpected topology on $name" }
    set wire [$net getWire]
    if {$wire eq "NULL"} { error "Missing pre-existing routed signal $name" }
    odb::dbWire_destroy $wire

    set sorted_x [lsort -integer -index 0 $positions]
    set sorted_y [lsort -integer -index 1 $positions]
    set x_span [expr {[lindex $sorted_x end 0] - [lindex $sorted_x 0 0]}]
    set y_span [expr {[lindex $sorted_y end 1] - [lindex $sorted_y 0 1]}]
    set ordered [expr {$x_span >= $y_span ? $sorted_x : $sorted_y}]
    set buffer sg13cmos5l_buf_4
    set location {}
    if {$slew_limited} {
        lassign [lindex $driver 0] x y
        set buffer sg13cmos5l_buf_2
        set location [list -location [list [expr {double($x) / $dbu}] [expr {double($y) / $dbu}]]]
    }
    for {set index 0} {$index < [llength $ordered]} {incr index 5} {
        set loads [lmap entry [lrange $ordered $index [expr {$index + 4}]] {lindex $entry 2}]
        insert_buffer -buffer_cell $buffer -load_pins $loads {*}$location \
            -buffer_name edge_incremental_buffer -net_name edge_incremental_branch
        incr added
    }
}
detailed_placement -max_displacement {30 15}
global_route -end_incremental -congestion_iterations 50 -verbose
foreach inst $fixed { $inst setPlacementStatus PLACED }
puts "Incrementally buffered [dict size $measured] extracted violation nets using $added cells"
write_views
