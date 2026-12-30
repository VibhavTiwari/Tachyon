# Indent one physical line at a time. Keep line boundaries, source tokens,
# string contents and comment text. Never treat a quoted brace as a block.
function fail(message) { print "Line " FNR ": " message >"/dev/stderr"; bad=1; exit 1 }
{
    line=$0
    sub(/\r$/, "", line)
    sub(/^[ \t]+/, "", line)
    quoted=comment=0
    old=depth
    if (line ~ /^}/) old--
    for(i=1;i<=length(line);i++){
        c=substr(line,i,1)
        if(quoted && c=="\\"){i++;continue}
        if(c=="\""){quoted=!quoted;continue}
        if(quoted)continue
        if(substr(line,i,2)=="//"){comment=1;break}
        if(c=="{")depth++
        if(c=="}" && --depth<0)fail("Extra closing brace.")
    }
    if(quoted)fail("Close the string before formatting.")
    if(!comment)sub(/[ \t]+$/, "", line)
    if(length(line))for(i=0;i<old;i++)printf "    "
    print line
}
END { if(!bad && depth)fail("Add the missing closing brace.") }
