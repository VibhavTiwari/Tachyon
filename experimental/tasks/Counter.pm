package Counter;
use strict;
use warnings;
use Tasks;
use IO::Socket::INET;
use Errno qw(EINTR EAGAIN EWOULDBLOCK);

# One outstanding request per connection. Additional bytes are bounded and
# parsed only after the previous reply has been sent. No public bind option.
sub new {
    my ($class,%args)=@_;
    my $server=IO::Socket::INET->new(LocalAddr=>'127.0.0.1',Proto=>'tcp',
        LocalPort=>0,Listen=>16,Blocking=>0) or die "Loopback server: $!\n";
    return bless {socket=>$server,pool=>$args{pool},clients=>{},
        limit=>Tasks::limit($args{timeout_ms}//1000,1,60000)/1000,
        accepted=>0,expired=>0,disconnected=>0,peak=>0},$class;
}
sub port { $_[0]->{socket}->sockport }
sub _drop {
    my ($self,$id)=@_;
    my $c=delete $self->{clients}{$id} or return;
    $self->{pool}->cancel_ticket($c->{job}) if $c->{job};
    close $c->{socket};
    ++$self->{disconnected};
}
sub close {
    my ($self)=@_;
    $self->_drop($_) for keys %{$self->{clients}};
    close delete $self->{socket} if $self->{socket};
}
sub DESTROY { $_[0]->close }
sub _update {
    my ($self,$id)=@_;
    my $pool=$self->{pool};
    my $c=$self->{clients}{$id};
    if (Tasks::now()>=$c->{deadline}) { ++$self->{expired}; return $self->_drop($id) }
    if ($c->{job} && $pool->ready($c->{job})) {
        my $v=eval { $pool->await(delete $c->{job},1) };
        $c->{out}=$@ ? "error\n" : "$v\n";
    }
    return if $c->{job} || length $c->{out};
    my $n=index($c->{in},"\n");
    return $self->_drop($id) if $n>20 || ($n<0 && length($c->{in})>20);
    return if $n<0;
    my $value=substr($c->{in},0,$n+1,'');
    chomp $value;
    return $self->_drop($id) unless Tasks::integer($value);
    my $ticket=eval { $pool->send(0,$value,0) };
    if ($@) { $c->{out}="busy\n"; return }
    $c->{job}=$ticket;
    ++$self->{accepted};
    my $depth=$pool->depth(0);
    $self->{peak}=$depth if $depth>$self->{peak};
}
sub tick {
    my ($self,$delay)=@_;
    my $clients=$self->{clients};
    my (@reads,@writes);
    push @reads,$self->{socket} if keys(%$clients)<16;
    for my $c (values %$clients) {
        push @reads,$c->{socket};
        push @writes,$c->{socket} if length $c->{out};
        my $left=$c->{deadline}-Tasks::now();
        $delay=$left if $left<$delay;
    }
    my ($r,$w)=$self->{pool}->poll($delay,\@reads,\@writes);
    for my $fh (@$w) {
        my $id=fileno $fh;
        my $c=$clients->{$id};
        next if Tasks::now()>=$c->{deadline};
        local $SIG{PIPE}='IGNORE';
        my $n=syswrite($fh,$c->{out});
        next if !defined $n && ($! == EAGAIN || $! == EWOULDBLOCK || $! == EINTR);
        if (!$n) { $self->_drop($id); next }
        substr($c->{out},0,$n,'');
        $c->{deadline}=Tasks::now()+$self->{limit} unless length $c->{out};
    }
    for my $fh (@$r) {
        next unless defined fileno($fh);
        if ($fh==$self->{socket}) {
            my $sock=$fh->accept or next;
            $sock->blocking(0);
            $clients->{fileno $sock}={socket=>$sock,in=>'',out=>'',
                deadline=>Tasks::now()+$self->{limit}};
            next;
        }
        my $id=fileno $fh;
        my $c=$clients->{$id};
        my $n=sysread($fh,my $data,257-length($c->{in}));
        next if !defined $n && ($! == EAGAIN || $! == EWOULDBLOCK || $! == EINTR);
        if (!$n || length($c->{in})+$n>256) { $self->_drop($id); next }
        $c->{in}.=$data;
    }
    $self->_update($_) for keys %$clients;
}
1;
