package Soak;
use strict;
use warnings;
use Fcntl qw(:DEFAULT :flock);
use File::Basename qw(dirname);
use File::Temp qw(tempfile);
use IO::Handle;
use Tasks;

# A zero return is reserved for the explicit, voluntary forever mode.
sub duration {
    my ($arg)=@_;
    return 0 if $arg eq 'forever';
    my %factor=(''=>1,s=>1,m=>60,h=>3600,d=>86400);
    my ($n,$suffix)=$arg=~/\A([1-9][0-9]{0,18})([smhd]?)\z/;
    defined($n) && Tasks::integer($n) or die "Use a positive duration such as 60, 24h, 7d, 30d or forever.\n";
    # Avoid rounding the range check near the largest signed integer.
    use integer;
    $n<=9223372036854775807/$factor{$suffix} or die "Duration exceeds signed seconds.\n";
    return $n*$factor{$suffix};
}

# Seven planned restarts in each day, compressed for shorter checks.
sub faults_due {
    my ($elapsed,$duration)=@_;
    my $period=$duration && $duration<86400 ? $duration : 86400;
    my $cycles=int($elapsed/$period);
    my $part=int(8*($elapsed-$cycles*$period)/$period);
    return 7*$cycles+($part>7 ? 7 : $part);
}

# This private client never exposes a ticket outside the process. Recycle
# only at a completely drained boundary. Leave public Tasks semantics alone.
sub drained {
    my ($pool,$injected)=@_;
    my $s=$pool->{actors}{0};
    die "Outstanding work at request boundary.\n" if keys %{$pool->{pending}} || $s->{active} || @{$s->{queue}};
    die "Unexpected restart count.\n" unless $s->{crashes}==$injected;
    # Only a verified reply after our deliberate kill earns the retry back.
    $s->{crashes}-=$injected;
    $pool->{ticket}=0 if $pool->{ticket}==2147483647;
}

sub default_path {
    my $home=$ENV{HOME};
    defined $home && $home=~m{^/} or die "Pass --output FILE or set HOME.\n";
    my $dir="$home/.tachyon";
    mkdir $dir,0700 unless -e $dir;
    -d $dir && !-l $dir && -O $dir or die "Cannot use $dir. Choose --output FILE.\n";
    return "$dir/soak.status";
}

my $header="started_unix\tupdated_unix\tseconds\treplies\tfaults\tp99_us_at_most\trss_kib\tstress_rounds\n";
sub existing {
    my ($file,$prefix)=@_;
    return 0 unless -e $file || -l $file;
    !-l $file && -f $file && -O $file && (stat $file)[3]==1
        or die "Unsafe progress path $file.\n";
    sysopen(my $fh,$file,O_RDONLY|O_NOFOLLOW) or die "$file: $!\n";
    my $data='';
    read($fh,$data,length($prefix)) && $data eq $prefix
        or die "Refusing to replace an unrelated file at $file.\n";
    close $fh or die "Cannot read $file.\n";
    return 1;
}
sub writer {
    my ($path)=@_;
    length($path) && $path!~/[\x00-\x1f]/ or die "Choose a progress filename.\n";
    my $dir=dirname($path);
    -d $dir && -O $dir && !-l $dir && !((stat $dir)[2] & 0022)
        or die "Use an existing directory you own without group or public write permission.\n";
    my $lock;
    sysopen($lock,"$path.lock",O_WRONLY|O_CREAT|O_NOFOLLOW|O_NONBLOCK,0600)
        && -f $lock && -O $lock && (stat $lock)[3]==1 && -z $lock
        or die "Cannot open a safe progress lock for $path.\n";
    flock($lock,LOCK_EX|LOCK_NB) or die "A test already writes to $path.\n";
    my $marker='tachyon_soak=1 ';
    my $prior=existing($path,$marker);
    existing("$path.previous",$marker);
    existing("$path.minutes",$header);
    existing("$path.minutes.1",$header);
    return bless {path=>$path,dir=>$dir,prior=>$prior,lock=>$lock},__PACKAGE__;
}
sub snapshot {
    my ($self,$line)=@_;
    my $path=$self->{path};
    my ($fh,$tmp)=tempfile('.soak-XXXXXXXX',DIR=>$self->{dir},UNLINK=>0);
    eval {
        print $fh "tachyon_soak=1 $line\n" or die "Write: $!\n";
        $fh->flush && $fh->sync && close($fh) or die "Flush: $!\n";
        if ($self->{prior}) {
            rename($path,"$path.previous") or die "Keep previous run: $!\n";
            $self->{prior}=0;
        }
        rename($tmp,$path) or die "Replace: $!\n";
        1;
    } or do {
        my $error=$@;
        unlink $tmp;
        die "Cannot save $path. $error";
    };
}

# Keep two bounded history segments, even after years or repeated logins.
# The independent atomic status file remains authoritative after a crash.
sub minute {
    my ($self,@fields)=@_;
    my $file="$self->{path}.minutes";
    if (-e $file && -s $file >= 8*1024*1024) {
        rename($file,"$file.1") or die "Cannot rotate minute history: $!\n";
    }
    sysopen(my $fh,$file,O_CREAT|O_WRONLY|O_APPEND|O_NOFOLLOW,0600) or die "Minute history: $!\n";
    -f $fh && -O $fh && (stat $fh)[3]==1 or die "Unsafe minute history.\n";
    my $row=join("\t",@fields)."\n";
    $row=$header.$row if -z $fh;
    print $fh $row or die "Cannot save minute history: $!\n";
    $fh->flush && $fh->sync && close($fh) or die "Cannot flush minute history: $!\n";
}
1;
