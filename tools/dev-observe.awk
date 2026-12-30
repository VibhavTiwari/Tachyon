# Build a separate compiler for each observation. Match each insertion
# exactly once and stop if compiler sources no longer match the probes.
/^fn runtime_frame_size\(\)/ { sub("runtime_frame_size","probe_base"); frame++ }
/^fn blk_declare\(mut\)/ { print; print "    let probe_position = mem(mem(3)+2)"; head++; next }
/^ +ir\(3, slot, rhs, 0, mut, 0\)$/ {
    print "        probe_decl(ir(3, slot, rhs, 0, mut, 0),id,probe_position)"
    decl++; next
}
/^    var leaf = / {
    print
    print "    if probe_mode() != 1 { leaf = false }"
    leaf++; next
}
/^    let frame = \(mem\(100\)/ {print "    probe_leave()"; leave++}
/^    runtime_print_1\(\)$/ { print "    probe_printer()"; printer++ }
{ print }
/^    r_add_imm\(27, 31, 0\)$/ { print "    probe_start()"; start++ }
/^    r_label\("rt_alloc_ready"\)$/ { print "    probe_count()"; alloc++ }
/^    r_label\("rt_terminate"\)$/ { print "    probe_total()"; stop++ }
/^    poke\(108, 0\)$/ { print "    probe_enter(self)"; enter++ }
/^        cg_release\(0, 0\)$/ { print "        probe_leave()"; tail++ }
/^        cg_bind\(a, b, c, free\)$/ { print "        probe_local(n,a,typ(b))"; watch++ }
END {
    if(frame!=1 || head!=1 || decl!=1 || leaf!=1 || leave!=1 || start!=1 || alloc!=1 || stop!=1 ||
       printer!=1 || enter!=1 || tail!=1 || watch!=1) {
        print "The observer no longer matches the compiler. Update the probe points before continuing." >"/dev/stderr"
        exit 1
    }
}
