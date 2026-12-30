package Batch;
use strict;
use warnings;
use IPC::Open3;
use Digest::SHA qw(sha256_hex);
use IO::Handle;
use File::Temp qw(tempfile);

# Only trusted binaries and private run directories. A packet is under 512 bytes.
sub identity {
    open my $f, '<', $_[0] or die "$!\n";
    return Digest::SHA->new(256)->addfile($f)->hexdigest;
}
sub load {
    my ($path, $id) = @_;
    die "Expected regular checkpoint\n" unless -f $path && !-l $path && -s $path < 1024;
    open my $f, '<', $path or die "$!\n";
    local $/;
    my $packet = <$f>;
    my ($digest, $body) = split /\n/, $packet, 2;
    die "Bad checkpoint digest\n" unless defined $body && sha256_hex($body) eq $digest;
    my ($step, $weights) = $body =~ /\Atiny1 \Q$id\E ([0-9]{1,5})\n((?:-?[0-9]{1,7}\n){12})\z/;
    die "Incompatible checkpoint\n" unless defined $weights;
    for (split /\n/, $weights) { die "Weight out of range\n" if abs($_) > 8000000 }
    return ($step, $weights);
}
sub commit {
    my ($dir, $id, $step, $w) = @_;
    die "Bad weight packet\n" unless $w =~ /\A(?:-?[0-9]{1,7}\n){12}\z/;
    my $body = "tiny1 $id $step\n$w";
    my ($f,$temp) = tempfile('write.XXXXXXXX', DIR => $dir, UNLINK => 1);
    print $f sha256_hex($body), "\n", $body or die "$!\n";
    $f->flush && $f->sync && close($f) or die "$!\n";
    rename $temp, "$dir/checkpoint" or die "$!\n";
}
sub invoke {
    my ($bin, $input) = @_;
    my $pid = open3(my $in, my $out, '>&STDERR', $bin, '--worker');
    print $in $input or die "Could not send model input\n";
    close $in;
    local $/;
    my $result = <$out>;
    waitpid($pid,0) == $pid && $? == 0 or die "Model call failed\n";
    return $result;
}
1;
