# Fixed-width, naturally aligned, little-endian request and response.
# Unspecified padding is forbidden. No process-local pointer can be a field.
function bad(msg){print "ABI line " NR ": " msg >"/dev/stderr"; error=1;exit 1}
function finish(){if(size!=pos || align!=maxalign || size%align)bad("Fields must fill the record at its natural alignment.")}
BEGIN {
    widths["u8"]=widths["i8"]=1
    widths["u16"]=widths["i16"]=2
    widths["u32"]=widths["i32"]=widths["f32"]=4
    widths["u64"]=widths["i64"]=widths["f64"]=8
}
NR==1 {
    if($0!="tachyon-v1 little")bad("Use tachyon-v1 little.")
    next
}
$1=="input" || $1=="output" {
    if(($1=="input" && stage!=0) || ($1=="output" && stage!=1))bad("Describe the input before the output.")
    if(stage)finish()
    if(NF!=3 || $2!~/^[1-9][0-9]*$/ || $2>65536 || $3!~/^[1248]$/)bad("Use a size from 1 to 65536 and an alignment of 1, 2, 4 or 8.")
    stage++
    size=$2;align=$3;pos=maxalign=0
    next
}
{
    if(!stage || NF!=4 || $1!="field" || $2!~/^[a-zA-Z_][a-zA-Z_0-9]*$/ || used[stage,$2]++)bad("Give each field a unique name.")
    width=widths[$3]
    if(!width)bad("Choose a fixed-width integer or float. References cannot cross this boundary.")
    if($4!~/^(0|[1-9][0-9]*)$/ || $4!=pos || pos%width || pos+width>size)bad("Check the offset, alignment and size of " $2 ".")
    if(width>maxalign)maxalign=width
    pos+=width
}
END {
    if(error)exit 1
    if(stage!=2)bad("Include both input and output.")
    finish()
}
