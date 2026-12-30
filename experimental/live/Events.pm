package Events;
use strict;
use warnings;
use IO::Handle;
use Fcntl qw(:DEFAULT :flock);
use Digest::SHA qw(sha256_hex);

# The caller owns a private directory on a local filesystem. Every record
# carries the previous checksum. Hold the lock until the node goes away.
sub new {
    my ($class,$dir)=@_;
    my @st=lstat $dir;
    die "Use a private state directory owned by your account.\n"
        unless @st && -d _ && !-l _ && $st[4]==$< && !($st[2]&077);
    for (qw(lock log snapshot pending next head)) {
        die "Unexpected state file.\n" if -l "$dir/$_" || (-e _ && !-f _);
    }
    sysopen(my $lock,"$dir/lock",O_RDWR|O_CREAT,0600) or die "Lock: $!\n";
    flock($lock,LOCK_EX|LOCK_NB) or die "This state directory is in use.\n";
    sysopen(my $directory,$dir,O_RDONLY) or die "State directory: $!\n";
    my $self=bless {dir=>$dir,lock=>$lock,handle=>$directory,items=>[],
        ids=>{},state=>0,hash=>('0'x64)},$class;
    unlink "$dir/next" or die "Old temporary file: $!\n" if -e "$dir/next";
    sysopen(my $log,"$dir/log",O_RDWR|O_APPEND|O_CREAT,0600) or die "Event log: $!\n";
    $self->{log}=$log;
    $self->_sync;
    $self->_recover;
    return $self;
}
sub _sync { $_[0]->{handle}->sync or die "State directory sync: $!\n" }
sub _atomic {
    my ($self,$name,$bytes)=@_;
    my $dir=$self->{dir};
    sysopen(my $f,"$dir/next",O_WRONLY|O_CREAT|O_EXCL,0600) or die "Stage state: $!\n";
    print $f $bytes or die "Stage write: $!\n";
    $f->flush && $f->sync && close($f) or die "Stage sync: $!\n";
    rename "$dir/next","$dir/$name" or die "Install $name: $!\n";
    $self->_sync;
}
sub _file {
    my ($self,$name)=@_;
    my $file="$self->{dir}/$name";
    return unless -e $file;
    die "Overlong $name.\n" if -s $file>256;
    open my $f,'<',$file or die "Read $name: $!\n";
    local $/;
    my $v=<$f>;
    die "Empty $name.\n" unless defined $v && length $v;
    return $v;
}
sub checked {
    my ($n)=@_;
    die "Use a signed counter value from -1000000000 to 1000000000.\n"
        unless defined $n && $n =~ /\A(?:0|-?[1-9][0-9]{0,9})\z/ && abs($n)<=1000000000;
    return 0+$n;
}
sub request {
    my ($line)=@_;
    die "Use v1 ID DELTA or v2 ID add DELTA.\n"
        unless $line =~ /\A(?:v1 ([1-9][0-9]{0,8}) |v2 ([1-9][0-9]{0,8}) add )([0-9-]{1,11})\z/;
    return ($1//$2,checked($3));
}
sub count { scalar @{$_[0]->{items}} }
sub next_row {
    my ($self,$id,$delta)=@_;
    die "Archive this counter before adding more records.\n" if $self->count>=100000;
    die "Duplicate in event log.\n" if exists $self->{ids}{$id};
    my $state=checked($self->{state}+$delta);
    my $prefix=join(' ',$self->count+1,$id,$delta,$state,$self->{hash});
    return "$prefix ".sha256_hex($prefix)."\n";
}
sub _apply {
    my ($self,$row)=@_;
    my ($n,$id,$delta,$value,undef,$hash)=split ' ',$row;
    die "Corrupt event row.\n" unless defined($hash) &&
        defined($id) && $id =~ /\A[1-9][0-9]{0,8}\z/ &&
        $row eq $self->next_row($id,checked($delta));
    $self->{state}=0+$value;
    $self->{ids}{$id}=[$delta,$value];
    $self->{hash}=$hash;
    push @{$self->{items}},$row;
}
sub _snapshot {
    my ($self)=@_;
    my $prefix=join(' ',$self->count,$self->{state},$self->{hash});
    return "$prefix ".sha256_hex($prefix)."\n";
}
sub snapshot { $_[0]->_atomic('snapshot',$_[0]->_snapshot) }
sub _clear {
    my ($self)=@_;
    unlink "$self->{dir}/pending" or die "Remove pending event: $!\n";
    $self->_sync;
}
sub _recover {
    my ($self)=@_;
    my $log=$self->{log};
    seek($log,0,0) or die "Cannot read log: $!\n";
    my $pending=$self->_file('pending');
    my $snapshot=$self->_file('snapshot');
    my $head=$self->_file('head');
    my $previous;
    my $fresh=$self->_snapshot;
    my $matched=!defined($snapshot) || $snapshot eq $self->_snapshot;
    # Validate the snapshot prefix before using the saved state. The
    # prefix is also needed to reconstruct the original replies by ID.
    die "Log exceeds the supported size.\n" if -s $log>25600000;
    my $offset=0;
    while (defined(my $row=<$log>)) {
        die "Overlong event row.\n" if length($row)>256;
        if ($row !~ /\n\z/) {
            die "Damaged event tail.\n" unless defined($pending) && index($pending,$row)==0;
            my (undef,$id,$delta)=split ' ',$pending;
            die "Invalid pending event.\n" unless defined($id) && $id =~ /\A[1-9][0-9]{0,8}\z/
                && $pending eq $self->next_row($id,checked($delta));
            truncate($log,$offset) && $log->sync or die "Restore log: $!\n";
            last;
        }
        $previous=$self->_snapshot;
        $self->_apply($row);
        $offset+=length $row;
        if (!$matched && $snapshot eq $self->_snapshot) {
            $self->{state}=0+(split ' ',$snapshot)[1];
            $matched=1;
        }
    }
    die "Event log read error.\n" if $log->error;
    die "Snapshot does not match this log.\n" unless $matched;
    my $now=$self->_snapshot;
    if (($head//$fresh) ne $now) {
        # A complete row can reach disk just before its watermark. Only the
        # staged event permits this one-step difference on recovery.
        die "Missing or altered committed records.\n" unless defined($previous) &&
            ($head//$fresh) eq $previous && defined($pending) && $self->{items}[-1] eq $pending;
        $self->_atomic('head',$now);
    }
    if (defined $pending) {
        if (!$self->count || $self->{items}[-1] ne $pending) {
            my (undef,$id,$delta)=split ' ',$pending;
            die "Pending record does not match this log.\n"
                unless defined($id) && $id =~ /\A[1-9][0-9]{0,8}\z/ && $pending eq $self->next_row($id,checked($delta));
        }
        $log->sync or die "Commit sync: $!\n";
        $self->_clear;
    }
}
sub commit {
    my ($self,$row,$test_hook)=@_;
    die "Restart this node to recover after a write failure.\n" if $self->{uncertain};
    my (undef,$id,$delta)=split ' ',$row;
    die "Invalid event.\n" unless defined($id) && $id =~ /\A[1-9][0-9]{0,8}\z/
        && $row eq $self->next_row($id,checked($delta));
    $self->{uncertain}=1;
    $self->_atomic('pending',$row);
    my $log=$self->{log};
    seek($log,0,2) or die "Cannot seek log: $!\n";
    my $n=length $row;
    if ($test_hook) {
        my $half=int($n/2);
        (syswrite($log,$row,$half)//0)==$half && $log->sync or die "Test interrupted write: $!\n";
        $test_hook->();
        die "Interrupted write.\n";
    }
    (syswrite($log,$row)//0)==$n && $log->sync or die "Commit event: $!\n";
    $self->_apply($row);
    $self->_atomic('head',$self->_snapshot);
    $self->_clear;
    delete $self->{uncertain};
}
1;
