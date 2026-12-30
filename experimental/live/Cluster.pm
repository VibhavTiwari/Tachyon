package Cluster;
use strict;
use warnings;
use IO::Select;
use Socket qw(AF_UNIX SOCK_STREAM PF_UNSPEC);
use POSIX qw(_exit);
use Errno qw(EINTR);
use Live;

# Three processes with independent event logs and private Unix sockets. No
# automatic election. A follower may only append the primary's exact row.
sub _command {
    my ($node,$primary,$line)=@_;
    my $log=$node->{log};
    return $node->stats if $line eq 'stats';
    if ($line =~ /\Aevent ([1-9][0-9]{0,5})\z/ && $1<=$log->count) {
        my $row=$log->{items}[$1-1];
        chomp $row;
        return $row;
    }
    if ($line =~ /\Aupgrade ([a-z0-9]+)\z/) { return $node->stage($1) }
    if ($line =~ /\Aappend ([0-9a-f -]+)\z/) {
        die "Primary does not follow another node.\n" if $primary;
        my $row=$1;
        my (undef,$id,$delta)=split ' ',$row;
        ($id,$delta)=Events::request("v1 $id $delta");
        die "Divergent log. Stop replication.\n" if "$row\n" ne $log->next_row($id,$delta);
        return $node->apply("v1 $id $delta");
    }
    die "Writes require the primary.\n" unless $primary;
    return $node->apply($line);
}
sub _serve {
    my ($links,$state,$images,$primary)=@_;
    my $node=Live->new($state,$images);
    local $SIG{PIPE}='IGNORE';
    for my $client (@$links) {
        $client->autoflush(1);
        while (defined(my $request=<$client>)) {
            die "Oversized control frame.\n" if length($request)>512;
            chomp $request;
            if ($request eq 'stop') { print $client "ok bye\n"; return }
            my $result=eval { _command($node,$primary,$request) };
            if (my $e=$@) { $e=~s/\n.*//s; print $client "error $e\n" or last }
            else { print $client "ok $result\n" or last }
        }
        close $client;
    }
}
sub new {
    my ($class,$root,$registry)=@_;
    my $self=bless {root=>$root,pids=>{},connections=>{},owner=>$$},$class;
    for my $i (0..2) {
        mkdir "$root/state$i",0700 or die "Use a fresh cluster directory.\n";
        # A separate replacement link lets the test break a live transport
        # and reconnect without opening an unauthenticated listening port.
        my (@controller,@node);
        for (1..2) {
            socketpair(my $a,my $b,AF_UNIX,SOCK_STREAM,PF_UNSPEC) or die "Create link: $!\n";
            push @controller,$a;
            push @node,$b;
        }
        my $pid=fork();
        die "Node fork: $!\n" unless defined $pid;
        unless ($pid) {
            $SIG{TERM}=$SIG{INT}='DEFAULT';
            close $_ for @controller;
            close $_ for map { @$_ } values %{$self->{links}};
            eval { _serve(\@node,"$root/state$i",$registry,$i==0) };
            if ($@) { warn $@; _exit(1) }
            _exit(0);
        }
        close $_ for @node;
        $self->{links}{$i}=\@controller;
        $self->{pids}{$i}=$pid;
    }
    $self->connect_node($_) for 0..2;
    return $self;
}
sub connect_node {
    my ($self,$i)=@_;
    die "Unknown node.\n" unless exists $self->{pids}{$i};
    die "Node already connected.\n" if $self->{connections}{$i};
    my $c=shift @{$self->{links}{$i}} or die "No more spare links.\n";
    $c->autoflush(1);
    $self->{connections}{$i}=$c;
}
sub disconnect {
    my ($self,$i)=@_;
    close delete $self->{connections}{$i} if $self->{connections}{$i};
}
sub rpc {
    my ($self,$i,$line)=@_;
    my $c=$self->{connections}{$i} or die "Node disconnected.\n";
    die "Invalid request frame.\n" if length($line)>510 || $line=~/[\r\n]/;
    local $SIG{PIPE}='IGNORE';
    print $c "$line\n" or die "Cannot write to node $i.\n";
    IO::Select->new($c)->can_read(8) or die "Node $i timed out.\n";
    my $reply=<$c> // die "Node $i stopped.\n";
    die $reply unless $reply =~ /\Aok ([^\n]*)\n\z/;
    return $1;
}
sub reconcile {
    my ($self,$i)=@_;
    my (undef,$end,$target)=split ' ',$self->rpc(0,'stats');
    my (undef,$n,$hash)=split ' ',$self->rpc($i,'stats');
    die "Replica ahead of primary.\n" if $n>$end;
    if ($n) {
        my $last=$self->rpc(0,"event $n");
        die "Replica diverged from primary.\n" unless (split ' ',$last)[5] eq $hash;
    }
    for my $j ($n+1..$end) {
        $self->rpc($i,'append '.$self->rpc(0,"event $j"));
    }
    my $current=$self->rpc($i,'stats');
    die "Replica hash mismatch.\n" unless (split ' ',$current)[2] eq $target;
    return $current;
}
# Upgrade followers before the primary. The callback can keep writing to
# the primary between stages. The callback owns its IDs and retry policy.
sub rollout {
    my ($self,$image,$traffic,$latency_us)=@_;
    my @prior;
    my @evidence;
    my $ok=eval {
        for my $i (1,2,0) {
            my ($old,undef,undef,undef,undef,$failures)=split ' ',$self->rpc($i,'stats');
            push @prior,[$i,$old];
            $self->rpc($i,"upgrade $image");
            $traffic->($self,$i);
            $self->reconcile($_) for 1,2;
            for my $item (@prior) {
                my $stats=$self->rpc($item->[0],'stats');
                push @evidence,"node $item->[0] $stats";
                my ($module,undef,undef,$peak,$p99,$rollbacks)=split ' ',$stats;
                die "Release failed its health check.\n" unless $module eq $image &&
                    ($item->[0]!=$i || $failures eq $rollbacks) &&
                    $peak =~ /^peak=([0-9]+)$/ && $1<=48 &&
                    $p99 =~ /^p99_us=([0-9]+)$/ && $1<=$latency_us;
            }
        }
        1;
    };
    my $error=$@;
    if (!$ok) {
        my @failed;
        for my $p (reverse @prior) {
            eval { $self->rpc($p->[0],"upgrade $p->[1]") };
            push @failed,$p->[0] if $@;
        }
        die "Could not restore nodes @failed.\n" if @failed;
    }
    return ($ok ? 'complete' : 'reverted',\@evidence,$error);
}
sub close {
    my ($self)=@_;
    return unless $self->{owner}==$$;
    for my $i (keys %{$self->{pids}}) {
        my $pid=delete $self->{pids}{$i};
        unless (eval { $self->rpc($i,'stop') }) { kill 'TERM',$pid }
        $self->disconnect($i);
        while (waitpid($pid,0)<0 && $! == EINTR) {}
        close $_ for @{$self->{links}{$i}};
    }
}
sub DESTROY { local $?; $_[0]->close }
1;
