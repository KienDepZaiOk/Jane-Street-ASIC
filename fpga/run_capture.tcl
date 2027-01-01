# Run with quartus_stp -t run_capture.tcl {DE-SoC [USB-1]} commands.txt
package require ::quartus::insystem_source_probe

proc read_status {} {
    set hex [read_probe_data -instance_index 0 -value_in_hex]
    if {![regexp {^[0-9a-fA-F]+$} $hex]} {error "Unexpected probe representation"}
    set bits [scan $hex %llx]
    if {(($bits >> 56) & 255) != 0xd5} {error "Unexpected FPGA fixture signature"}
    return $bits
}

proc transact {kind payload} {
    global toggle
    # Cross the clock boundary with the payload settled before the request bit.
    set contents [expr {($kind << 40) | $payload}]
    write_source_data -instance_index 0 -value [format %011llx [expr {($toggle << 42) | $contents}]] -value_in_hex
    set toggle [expr {!$toggle}]
    set word [expr {($toggle << 42) | $contents}]
    write_source_data -instance_index 0 -value [format %011llx $word] -value_in_hex
    for {set attempt 0} {$attempt < 100} {incr attempt} {
        set status [read_status]
        if {($status >> 55 & 1) == $toggle} {return [read_status]}
        after 2
    }
    error "FPGA command acknowledgement timed out"
}

proc capture {name mode byte} {
    transact 1 [expr {($mode << 8) | $byte}]
    transact 0 0x0300000000
    # Capture runs on the board without further loader or peer commands.
    for {set attempt 0} {$attempt < 100} {incr attempt} {
        if {([read_status] >> 53 & 3) == 2} {break}
        after 2
    }
    if {$attempt == 100} {error "FPGA capture timed out"}
    set words {}
    for {set index 0} {$index < 128} {incr index} {
        lappend words [format %08llx [expr {[transact 2 $index] & 0xffffffff}]]
    }
    puts "RAW $name [join $words ,]"
    set reply [expr {[transact 0 0x027f000000] & 0xffffff}]
    set guard [expr {[transact 0 0x027e000000] & 0xffffff}]
    puts [format "READ %s %06x %06x" $name $reply $guard]
    flush stdout
}

if {[llength $argv] != 2} {error "Pass the cable name and commands file"}
lassign $argv hardware script
if {$hardware ni [get_hardware_names]} {error "Requested JTAG cable is unavailable"}
set candidates {}
foreach device [get_device_names -hardware_name $hardware] {
    if {[string match -nocase "*02d020dd*" $device]} {lappend candidates $device}
}
if {[llength $candidates] != 1} {error "Expected one DE10-Standard FPGA IDCODE on this cable"}
set device [lindex $candidates 0]
puts "TARGET $hardware $device"
start_insystem_source_probe -hardware_name $hardware -device_name $device
set records [open $script r]
try {
    set toggle [expr {([read_status] >> 55) & 1}]
    puts "IDENTITY d5"
    while {[gets $records row] >= 0} {
        set op [lindex $row 0]
        if {$op eq "frame" && [llength $row] == 2 && [regexp {^[0-9a-f]{10}$} [lindex $row 1]]} {
            set frame [scan [lindex $row 1] %llx]
            transact 0 $frame
            if {($frame >> 32) == 1} {
                set addr [expr {$frame >> 24 & 127}]
                set actual [expr {[transact 0 [expr {0x0200000000 | ($addr << 24)}]] & 0xffffff}]
                if {$actual != ($frame & 0xffffff)} {
                    error [format "Loader readback mismatch at %02x: wrote %06x, read %06x" $addr [expr {$frame & 0xffffff}] $actual]
                }
            }
        } elseif {$op eq "peek" && [llength $row] == 2 && [regexp {^[0-7][0-9a-f]$} [lindex $row 1]]} {
            set addr [scan [lindex $row 1] %x]
            puts [format "PEEK %02x %06x" $addr [expr {[transact 0 [expr {0x0200000000 | ($addr << 24)}]] & 0xffffff}]]
        } elseif {$op eq "capture" && [llength $row] == 4} {
            lassign $row _ name mode byte
            capture $name $mode $byte
        } else {
            error "Unexpected replay command"
        }
    }
} finally {
    close $records
    end_insystem_source_probe
}
