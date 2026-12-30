BEGIN { imports=ENVIRON["IMPORTS"]; calls=ENVIRON["CALLS"]; result=ENVIRON["DOCS"] }
# Document exported symbols only. A doc example is compiled as an external
# caller with access to this module's public names, never its private ones.
function bad(why){print module ".ty:" FNR ": " why >"/dev/stderr"; failed=1; exit 1}
function emit(text){print text >>result}
/^[ \t]*\/\/\// {
    sub(/^[ \t]*\/\/\/[ \t]?/,"")
    if(sub(/^example[ \t]+/,""))examples[++ex]=$0
    else comment=comment $0 " "
    next
}
/^[ \t]*pub[ \t]+fn[ \t]+/ {
    line=$0
    sub(/^[ \t]*pub[ \t]+fn[ \t]+/,"",line)
    name=line
    sub(/[^a-zA-Z_0-9].*/,"",name)
    if(name !~ /^[a-zA-Z_][a-zA-Z0-9_]*$/)bad("Give this function a name.")
    sub(/[ \t]*\{.*/,"",line)
    if(line !~ /\)/)bad("Keep the public signature on one line for documentation.")
    print "from " module " import " name >>imports
    emit(module "." line "  " comment)
    for(i=1;i<=ex;i++){
        if(examples[i] !~ ("^" name "[ \t]*\\("))bad("Start this example with " name "(...).")
        print "fn docExample" ++count "() { " examples[i] " }" >>calls
        emit("    " examples[i])
    }
    ex=0
    comment=""
    exports++
    next
}
(comment!="" || ex) && NF {bad("Place /// examples directly above a pub fn.")}
END {
    if(failed)exit 1
    if(ex || comment!="")bad("An example has no public function.")
    if(required && !exports)bad("A library module needs a public function.")
    if(!exports)exit 0
    print "fn main() { 0 }" >>calls
}
