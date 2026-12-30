package Tasks;
use strict;
use warnings;
use IO::Select;
use Socket qw(AF_UNIX SOCK_STREAM PF_UNSPEC);
use POSIX qw(_exit);
use Errno qw(EINTR EAGAIN EWOULDBLOCK);
use Time::HiRes qw(clock_gettime CLOCK_MONOTONIC);

# All host counters are bounded. Treat an Int payload as decimal text until
# the native worker decodes it, including -2^63 on a 32-bit Perl build.
sub now { clock_gettime(CLOCK_MONOTONIC) }
sub integer {
    my ($n) = @_;
    return 0 unless defined $n && $n =~ /\A(?:0|-?[1-9][0-9]{0,18})\z/;
    return substr($n,1) le '9223372036854775808' if length($n)==20;
    return $n le '9223372036854775807' if length($n)==19 && substr($n,0,1) ne '-';
    return 1;
}
sub limit {
    my ($n,$min,$max) = @_;
    die "Choose an integer between $min and $max.\n"
        unless integer($n) && $n >= $min && $n <= $max;
    return 0+$n;
}
sub slot { +{kind=>$_[0], queue=>[], state=>'0', crashes=>0} }
sub new {
    my ($class,%opt) = @_;
    my $workers = limit($opt{workers}//2,1,16);
    my $self = bless {
        worker=>$opt{worker}, actor=>$opt{actor},
        budget=>limit($opt{retries}//2,0,10),
        timeout=>limit($opt{deadline_ms}//5000,1,60000)/1000,
        capacity=>limit($opt{capacity}//8,1,128),
        slots=>[map { slot('cpu') } 1..$workers],
        actors=>{}, queues=>{cpu=>[],short=>[],io=>[]},
        ticket=>0, pending=>{}, peak=>0, owner=>$$,
    },$class;
    # A blocked read or a long calculation cannot take the short lane.
    push @{$self->{slots}},slot('short'),slot('io');
    return $self;
}
sub _start {
    my ($self,$s)=@_;
    my $app=$s->{kind} eq 'actor' ? $self->{actor} : $self->{worker};
    die "Choose an executable worker.\n" unless defined $app && -f $app && -x $app;
    socketpair(my $parent,my $child,AF_UNIX,SOCK_STREAM,PF_UNSPEC) or die "socketpair: $!\n";
    my $pid=fork();
    die "fork: $!\n" unless defined $pid;
    if (!$pid) {
        $SIG{INT}=$SIG{TERM}=$SIG{PIPE}=$SIG{HUP}='DEFAULT';
        close $parent;
        open STDIN,'<&',$child or _exit(125);
        open STDOUT,'>&',$child or _exit(125);
        close $child;
        exec {$app} $app or _exit(126);
    }
    close $child;
    $s->{pid}=$pid;
    $s->{socket}=$parent;
    defined $parent->blocking(0) or die "Cannot make worker socket nonblocking.\n";
    my $n=grep { $_->{pid} } @{$self->{slots}};
    $self->{peak}=$n if $n>$self->{peak};
}
sub _stop {
    my ($s)=@_;
    if (my $pid=delete $s->{pid}) {
        kill 'KILL',$pid;
        while (waitpid($pid,0)<0) { last unless $! == EINTR }
        close delete $s->{socket};
    }
    delete @$s{qw(input output deadline active)};
}
sub close {
    my ($self)=@_;
    return if $self->{owner} != $$;
    _stop($_) for @{$self->{slots}};
    $self->{pending}={};
    $self->{queues}={cpu=>[],short=>[],io=>[]};
    $_->{queue}=[] for values %{$self->{actors}};
    $self->{closed}=1;
}
sub DESTROY { $_[0]->close unless $_[0]->{closed} }
sub _ticket {
    my ($self,$job)=@_;
    die "Task group is closed.\n" if $self->{closed};
    die "Await a result before submitting more work.\n" if keys(%{$self->{pending}})>=256;
    die "Task IDs exhausted.\n" if $self->{ticket}>=2147483647;
    my $id=++$self->{ticket};
    $job->{id}=$id;
    $self->{pending}{$id}=$job;
    return $id;
}
sub spawn {
    my ($self,$value,$lane)=@_;
    $lane //= 'cpu';
    die "Expected a signed Int and a valid worker lane.\n"
        unless integer($value) && exists $self->{queues}{$lane};
    die $self->{failure} if $self->{failure};
    my $job={value=>$value,kind=>$lane};
    my $id=$self->_ticket($job);
    push @{$self->{queues}{$lane}},$job;
    $self->_dispatch;
    return $id;
}
sub _actor {
    my ($self,$id)=@_;
    $id=limit($id,0,15);
    if (!exists $self->{actors}{$id}) {
        my $s=slot('actor');
        $self->{actors}{$id}=$s;
        push @{$self->{slots}},$s;
    }
    return $self->{actors}{$id};
}
sub depth {
    my ($self,$id)=@_;
    my $s=$self->_actor($id);
    return @{$s->{queue}}+($s->{active}?1:0);
}
sub send {
    my ($self,$actor,$value,$wait_ms)=@_;
    die "The mailbox accepts Int messages.\n" unless integer($value);
    my $s=$self->_actor($actor);
    my $until=now()+limit($wait_ms,0,60000)/1000;
    while ($self->depth($actor)>=$self->{capacity}) {
        my $left=$until-now();
        die "Mailbox full. The send timed out.\n" if $left<=0;
        $self->poll($left);
    }
    die "Actor $actor exhausted its restart budget.\n" if $s->{failed};
    my $job={kind=>'actor',actor=>$actor,value=>$value};
    my $id=$self->_ticket($job);
    push @{$s->{queue}},$job;
    $self->_dispatch;
    return $id;
}
sub _dispatch {
    my ($self)=@_;
    for my $s (@{$self->{slots}}) {
        next if $s->{active};
        my $actor=$s->{kind} eq 'actor';
        my $q=$actor ? $s->{queue} : $self->{queues}{$s->{kind}};
        next unless @$q;
        $self->_start($s) unless $s->{pid};
        my $job=$s->{active}=shift @$q;
        $s->{input}=($actor ? "$s->{state}\n" : '')."$job->{value}\n";
        $s->{output}='';
        $s->{deadline}=now()+$self->{timeout};
    }
}
sub cancel_group {
    my ($self)=@_;
    _stop($_) for grep { $_->{kind} ne 'actor' } @{$self->{slots}};
    $self->{queues}={cpu=>[],short=>[],io=>[]};
    my @ids=grep { $self->{pending}{$_}{kind} ne 'actor' } keys %{$self->{pending}};
    delete @{$self->{pending}}{@ids};
    delete $self->{failure};
    return scalar @ids;
}
sub cancel_ticket {
    my ($self,$id)=@_;
    my $job=delete $self->{pending}{$id} or return;
    my $q=$job->{kind} eq 'actor' ? $self->{actors}{$job->{actor}}{queue}
                                 : $self->{queues}{$job->{kind}};
    @$q=grep { $_->{id}!=$id } @$q;
    for my $s (@{$self->{slots}}) {
        _stop($s) if $s->{active} && $s->{active}{id}==$id;
    }
    $self->_dispatch;
}
sub _fault {
    my ($self,$s,$why)=@_;
    my $job=$s->{active};
    _stop($s);
    if ($s->{kind} ne 'actor') {
        # Join every sibling before exposing an error to the coordinator.
        $self->cancel_group;
        $self->{failure}="Task $job->{id} failed for item $job->{value} ($why).\n";
    } elsif (++$s->{crashes} <= $self->{budget}) {
        unshift @{$s->{queue}},$job;
    } else {
        $s->{failed}=1;
        for ($job,@{$s->{queue}}) {
            $_->{error}="Actor $job->{actor} exhausted its restart budget ($why).\n";
        }
        $s->{queue}=[];
    }
}
sub _read {
    my ($self,$s)=@_;
    my $n=sysread($s->{socket},my $buf,32);
    return if !defined($n) && ($! == EINTR || $! == EWOULDBLOCK || $! == EAGAIN);
    return $self->_fault($s,'worker exited') unless $n;
    $s->{output}.=$buf;
    return $self->_fault($s,'oversize reply') if length($s->{output})>21;
    return if index($s->{output},"\n")<0;
    my $v=$s->{output};
    chomp $v;
    return $self->_fault($s,'invalid Int reply') if length($s->{input}) || !integer($v);
    $s->{state}=$v if $s->{kind} eq 'actor';
    $s->{active}{result}=$v;
    delete @$s{qw(input output deadline active)};
}
sub _write {
    my ($self,$s)=@_;
    local $SIG{PIPE}='IGNORE';
    my $n=syswrite($s->{socket},$s->{input});
    return if !defined($n) && ($! == EINTR || $! == EWOULDBLOCK || $! == EAGAIN);
    return $self->_fault($s,'closed pipe') unless $n;
    substr($s->{input},0,$n,'');
}
# Wait on workers and external sockets together. All deadlines are monotonic.
sub poll {
    my ($self,$delay,$readers,$writers)=@_;
    my $r=IO::Select->new(@{$readers//[]});
    my $w=IO::Select->new(@{$writers//[]});
    my %slots;
    my $now=now();
    for my $s (@{$self->{slots}}) {
        next unless $s->{active};
        my $file=$s->{socket};
        $slots{fileno($file)}=$s;
        $r->add($file);
        $w->add($file) if length $s->{input};
        my $left=$s->{deadline}-$now;
        $delay=$left if $left<$delay;
    }
    local $!=0;
    my ($rr,$ww)=IO::Select->select($r,$w,undef,$delay>0 ? $delay : 0);
    die "Task poll: $!\n" if !$rr && $! && $! != EINTR;
    my (@ready,@writable);
    # Map descriptors before any calls that could close sibling sockets.
    my @events;
    for my $fh (@{$rr//[]}) {
        my $s=$slots{fileno $fh};
        if ($s) { push @events,[$s,0] } else { push @ready,$fh }
    }
    for my $fh (@{$ww//[]}) {
        my $s=$slots{fileno $fh};
        if ($s) { push @events,[$s,1] } else { push @writable,$fh }
    }
    $now=now();
    for my $s (values %slots) {
        $self->_fault($s,'deadline exceeded') if $s->{active} && $now >= $s->{deadline};
    }
    for (@events) {
        my ($s,$write)=@$_;
        next unless $s->{active};
        if ($write) { $self->_write($s) } else { $self->_read($s) }
    }
    $self->_dispatch;
    return (\@ready,\@writable);
}
sub ready {
    my ($self,$id)=@_;
    my $j=$self->{pending}{$id};
    return !$j || exists $j->{result} || exists $j->{error};
}
sub await {
    my ($self,$id,$want_actor)=@_;
    die "Expected an integer ticket.\n" unless integer($id);
    while (1) {
        die $self->{failure} if !$want_actor && $self->{failure};
        my $j=$self->{pending}{$id};
        die "Unknown ticket or wrong mailbox.\n" unless $j && (($j->{kind} eq 'actor') == !!$want_actor);
        if ($self->ready($id)) {
            delete $self->{pending}{$id};
            die $j->{error} if $j->{error};
            return $j->{result};
        }
        $self->poll(1);
    }
}
sub parallel_map {
    my ($self,@items)=@_;
    die "Split this batch into at most 128 items.\n" if @items>128;
    die "Await a result before submitting more work.\n" if keys(%{$self->{pending}})+@items>256;
    die "Expected a list of integers.\n" if grep { !integer($_) } @items;
    my @ids=map { $self->spawn($_) } @items;
    my @reply;
    for my $i (0..$#ids) {
        my $v=eval { $self->await($ids[$i]) };
        if ($@) {
            my $e=$@;
            for my $j (0..$#ids) {
                die "parallel_map index $j. $e" if index($e,"Task $ids[$j] failed ")==0;
            }
            die $e;
        }
        push @reply,$v;
    }
    return @reply;
}
1;
