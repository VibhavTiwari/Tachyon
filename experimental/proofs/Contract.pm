package Contract;
use strict;
use warnings;
use Digest::SHA qw(sha256_hex);
use Math::BigInt;

# Both the solver and checker trust this restricted parser. No evaluation
# of input as Perl. Only grammar tokens make it into generated source.
sub read_small {
    my ($file)=@_;
    open my $fh,'<:raw',$file or die "Cannot read $file: $!\n";
    -f $fh or die "Use a regular file.\n";
    local $/;
    my $s='';
    while (length($s)<=8192) {
        my $bytes=read($fh,my $chunk,8193-length($s));
        defined $bytes or die "Cannot read $file.\n";
        last unless $bytes;
        $s.=$chunk;
    }
    close $fh or die "Cannot close $file.\n";
    length($s)<=8192 or die "$file exceeds 8192 bytes.\n";
    return $s;
}

sub parse {
    my ($file)=@_;
    my $s=read_small($file);
    my @line=split /\r?\n/,$s,-1;
    pop @line if @line && $line[-1] eq '';
    my $number=qr/(?:0|[1-9][0-9]{0,18})/;
    @line==5 or die "$file: use exactly five lines with one pure slice expression. Loops and side effects are unsupported.\n";
    for (@line) { s/^[ \t]+|[ \t]+$//g }
    $line[0]=~/^fn ([a-z][a-z_0-9]{0,30})\(xs: List\[Int\], n: Int\) -> Slice\[Int\] \{$/
        or die "$file:1: expected fn name(xs: List[Int], n: Int) -> Slice[Int] {\n";
    my $name=$1;
    $line[1]=~/^requires n >= ($number) and n (<|<=) xs\.len\(\)$/
        or die "$file:2: use requires n >= K and n <= xs.len() or the strict < bound.\n";
    my ($min,$strict)=($1,0+($2 eq '<'));
    $line[2]=~/^ensures result\.len\(\) == n(?: ([+-]) ($number))?$/
        or die "$file:3: expected ensures result.len() == n with an optional constant offset.\n";
    my ($op,$k)=($1,$2//0);
    $line[3]=~/^xs\.slice\(($number), n(?: ([+-]) ($number))?\)$/
        or die "$file:4: only xs.slice(A, n), xs.slice(A, n + B) and xs.slice(A, n - B) are pure expressions in this subset.\n";
    my ($a,$sign,$b)=($1,$2,$3//0);
    $line[4] eq '}' or die "$file:5: close the function with }.\n";
    my $max=Math::BigInt->new('9223372036854775807');
    for ($a,$min,$k,$b) {
        Math::BigInt->new($_)<=$max or die "$file: a constant exceeds Int.\n";
    }
    Math::BigInt->new($min)+$strict<=$max or die "$file:2: no input can satisfy these assumptions.\n";
    return { raw=>$s, hash=>sha256_hex($s), name=>$name, min=>Math::BigInt->new($min),
        strict=>$strict, a=>Math::BigInt->new($a),
        b=>Math::BigInt->new($b)*(($sign//'') eq '-' ? -1 : 1),
        k=>Math::BigInt->new($k)*(($op//'') eq '-' ? -1 : 1),
        pre=>substr($line[1],9), post=>substr($line[2],8), body=>$line[3] };
}
1;
