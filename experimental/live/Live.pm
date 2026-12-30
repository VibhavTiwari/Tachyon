package Live;
use strict;
use warnings;
use File::Temp;
use Digest::SHA qw(sha256_hex);
use Events;
use Tasks;

sub new {
    my ($class,$dir,$images)=@_;
    my $self=bless {log=>Events->new($dir),images=>$images,queue=>[],pending=>{},
        latencies=>[],peak=>0,rollbacks=>0},$class;
    $self->stage('v1');
    $self->{projected}=$self->{log}{state};
    return $self;
}
sub _encode { $_[0]==1 ? $_[1] : 2*$_[1]+1 }
sub _start {
    my ($m,$state,$delta)=@_;
    my $pool=$m->{pool};
    $pool->_actor(0)->{state}=$state;
    return $pool->send(0,$delta,0);
}
sub _call { $_[0]{pool}->await(_start(@_),1) }
sub stage {
    my ($self,$name)=@_;
    die "Finish the pending upgrade first.\n" if $self->{staged};
    my $desc=$self->{images}{$name} or die "Unknown module.\n";
    my ($source,$digest,$v)=@$desc;
    die "Unsupported counter interface.\n" unless $v==1 || $v==2;
    open my $f,'<',$source or die "Read candidate: $!\n";
    my $n=read($f,my $bytes,8388609);
    die "Unapproved module digest.\n" unless defined $n && $n<=8388608 && sha256_hex($bytes) eq $digest;
    # Launch only the bytes just checked. No second read of the source path.
    my $copy=File::Temp->new(UNLINK=>1);
    print $copy $bytes or die "Copy module: $!\n";
    close($copy) && chmod(0700,$copy->filename) or die "Prepare module: $!\n";
    my $m={name=>$name,v=>$v,copy=>$copy,pool=>Tasks->new(actor=>$copy->filename,deadline_ms=>2000)};
    die "Wrong module interface.\n" unless _call($m,-9000000000,0)==710000+$v;
    die "Transition self-test failed.\n" unless _call($m,_encode($v,3),4)==_encode($v,7);
    $self->{staged}=$m;
    return 'staged' if $self->{active};
    return $self->_install;
}
sub _install {
    my ($self)=@_;
    my $candidate=delete $self->{staged};
    my $state=$self->{log}{state};
    my $mapped=eval { _call($candidate,-9000000001,$state) };
    if ($@ || $mapped!=_encode($candidate->{v},$state)) {
        ++$self->{rollbacks};
        die "Migration failed. Previous code retained.\n";
    }
    $candidate->{encoded}=$mapped;
    $self->{previous}=$self->{module};
    $self->{module}=$candidate;
    return $candidate->{name};
}
sub submit {
    my ($self,$wire)=@_;
    die "Restart after an uncertain write.\n" if $self->{log}{uncertain};
    my ($id,$delta)=Events::request($wire);
    my $done=$self->{log}{ids}{$id};
    my $existing=$done ? $done->[0] : $self->{pending}{$id};
    if (defined $existing) {
        die "Conflicting request ID.\n" if $existing!=$delta;
        return $id;
    }
    my $depth=keys %{$self->{pending}};
    die "Queue full.\n" if $depth>=64;
    die "Log capacity reached.\n" if $self->{log}->count + $depth>=100000;
    $self->{projected}=Events::checked($self->{projected}+$delta);
    $self->{pending}{$id}=$delta;
    push @{$self->{queue}},[$id,$delta,Tasks::now()];
    $self->{peak}=$depth+1 if $depth>=$self->{peak};
    return $id;
}
sub begin {
    my ($self)=@_;
    die "Already processing a message.\n" if $self->{active};
    my $j=$self->{queue}[0] or die "No message.\n";
    my $m=$self->{module};
    $self->{log}->next_row(@$j[0,1]);
    my $ticket=_start($m,$m->{encoded},$j->[1]);
    # Publish the frame to its original process before permitting a stage.
    # The next safe point is finish(), even if the reply already arrived.
    $m->{pool}->poll(0);
    $self->{active}=[$m,$ticket];
    return $m->{name};
}
sub finish {
    my ($self)=@_;
    my $active=delete $self->{active} or die "No active message.\n";
    my ($m,$ticket)=@$active;
    my ($id,$delta,$start)=@{$self->{queue}[0]};
    my $log=$self->{log};
    my $v=eval { $m->{pool}->await($ticket,1) };
    if ($@ || $v!=_encode($m->{v},$log->{state}+$delta)) {
        my $prev=delete $self->{previous} or die "Failed transition. State unchanged.\n";
        $prev->{encoded}=_encode($prev->{v},$log->{state});
        $self->{module}=$prev;
        delete $self->{staged};
        ++$self->{rollbacks};
        $self->begin;
        return $self->finish;
    }
    $log->commit($log->next_row($id,$delta));
    $m->{encoded}=$v;
    shift @{$self->{queue}};
    delete $self->{pending}{$id};
    push @{$self->{latencies}},int(1e6*(Tasks::now()-$start));
    shift @{$self->{latencies}} if @{$self->{latencies}}>1024;
    $self->_install if $self->{staged};
    return $log->{state};
}
sub apply {
    my ($self,$wire)=@_;
    my $id=$self->submit($wire);
    while (!exists $self->{log}{ids}{$id}) {
        $self->begin unless $self->{active};
        $self->finish;
    }
    return $self->{log}{ids}{$id}[1];
}
sub stats {
    my ($self)=@_;
    my @us=sort {$a<=>$b} @{$self->{latencies}};
    my $n=@us;
    return join(' ',$self->{module}{name},$self->{log}->count,$self->{log}{hash},
        'peak='.$self->{peak},'p99_us='.($n ? $us[int((99*$n-1)/100)] : 0),
        'rollbacks='.$self->{rollbacks});
}
1;
