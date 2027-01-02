#!/usr/bin/perl

# Runs the cases in t/cases. Each one is a folder:
#
#   command    the program and its arguments, one line
#   input/     the files that it reads
#   expected/  exit (the exit code), stdout, and out/ with the files that it writes
#
# BIN_DIR names the folder with the programs (default: bin).

use strict;
use warnings;

use Cwd qw(abs_path);
use File::Basename qw(basename dirname);
use File::Copy qw(copy);
use File::Glob qw(:bsd_glob);
use File::Temp qw(tempdir);
use Test::More;

my $here = dirname(abs_path($0));
my $bin  = abs_path($ENV{BIN_DIR} || "$here/../bin");

foreach my $case (glob "$here/cases/*") {
    my $name = basename($case);
    my $dir  = tempdir(CLEANUP => 1);
    mkdir "$dir/out" or die "$dir/out: $!";
    copy($_, $dir) or die "$_: $!" foreach glob "$case/input/*";

    chomp(my $command = slurp("$case/command"));
    system("cd '$dir' && '$bin'/$command >stdout 2>stderr </dev/null");
    is($? >> 8, slurp("$case/expected/exit") + 0, "$name: exit code")
        or diag(slurp("$dir/stderr"));
    is(slurp("$dir/stdout"), slurp("$case/expected/stdout"), "$name: stdout");

    my @expected = map { basename($_) } glob "$case/expected/out/*";
    my @written  = map { basename($_) } glob "$dir/out/*";
    is("@written", "@expected", "$name: files");
    is(slurp("$dir/out/$_"), slurp("$case/expected/out/$_"), "$name: $_") foreach @expected;
}
done_testing();

sub slurp {
    my ($file) = @_;
    open(my $in, '<:raw', $file) or return '';
    local $/;
    my $text = <$in>;
    return defined $text ? $text : '';
}
