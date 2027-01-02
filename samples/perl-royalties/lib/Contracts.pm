package Contracts;

# Wexcombe Row Press, royalties: the contracts, and the royalty for one sale.
#
# 2006-02  dk  written
# 2013-09  dk  e-books
# 2017-06  ms  agents

use strict;
use warnings;

use Exporter 'import';

our @EXPORT_OK = qw(read_lines read_contracts sale_error net_price royalty money);

my %DISCOUNT   = (shop => 45, club => 60, direct => 0);    # per cent
my $EBOOK_RATE = 25;                                       # per cent

# The lines of a file as [line number, field, field, ...]. The first line has
# the names of the columns.
sub read_lines {
    my ($file) = @_;
    my @lines;
    open(my $in, $file) or die "$file: $!\n";
    while (my $line = <$in>) {
        $line =~ s/^\s+|\s+$//g;
        next if $. == 1 || $line eq '' || $line =~ /^#/;
        push @lines, [ $., split /\s*;\s*/, $line ];
    }
    close($in);
    return @lines;
}

sub read_contracts {
    my ($file) = @_;
    my %contracts;
    foreach my $line (read_lines($file)) {
        my ($no, $code, $author, $title, $price, $ebook, $steps, $agent) = @$line;
        my $where = "$file line $no";
        die "$where: too few fields\n"         unless defined $steps;
        die "$where: code '$code' not valid\n" unless $code =~ /^[A-Z]{2}\d\d$/;
        die "$where: $code is there twice\n"   if $contracts{$code};
        die "$where: no author or no title\n"  if $author eq '' || $title eq '';
        die "$where: price not valid\n"
            unless $price =~ /^\d{1,4}\.\d\d$/ && $ebook =~ /^(\d{1,4}\.\d\d)?$/;
        my $parsed = parse_steps($steps)
            or die "$where: steps '$steps' not valid\n";

        s/\.// for $price, $ebook;    # cents
        $contracts{$code} = {
            author => $author,
            title  => $title,
            price  => $price,
            ebook  => $ebook,
            steps  => $parsed,
            agent  => $agent,
        };
    }
    return \%contracts;
}

# "7.5:3000/10" is 7.5 % for the first 3000 copies and 10 % for all others.
sub parse_steps {
    my ($text) = @_;
    my @steps;
    my $last = 0;
    foreach my $part (split m{/}, $text) {
        return unless $part =~ /^(\d{1,2}(?:\.\d)?)(?::(\d{1,6}))?$/;
        my ($rate, $to) = ($1, $2);
        return if !defined $last || defined $to && $to <= $last;
        push @steps, { rate => $rate, to => $to };
        $last = $to;
    }
    return if defined $last;    # the last step has no limit
    return \@steps;
}

# What is wrong with a sale, or nothing.
sub sale_error {
    my ($contract, $edition, $channel, $copies) = @_;
    return "edition '$edition' not valid" unless $edition =~ /^(print|ebook)$/;
    return 'there is no e-book'           if $edition eq 'ebook' && $contract->{ebook} eq '';
    return "channel '$channel' not valid" unless exists $DISCOUNT{$channel};
    return "copies '$copies' not valid"   unless $copies =~ /^-?\d{1,6}$/;
    return;
}

# List price less the discount of the channel, in whole cents.
sub net_price {
    my ($contract, $edition, $channel) = @_;
    my $price = $edition eq 'ebook' ? $contract->{ebook} : $contract->{price};
    return int($price * (100 - $DISCOUNT{$channel}) / 100);
}

# Royalty for one sale in cents. $sold is the number of copies before it.
sub royalty {
    my ($contract, $edition, $net, $sold, $copies) = @_;
    return sprintf('%.0f', $copies * $net * $EBOOK_RATE / 100) if $edition eq 'ebook';

    my $amount = 0;
    foreach my $step (@{ $contract->{steps} }) {
        my $part = $copies;
        if (defined $step->{to}) {
            my $room = $step->{to} - $sold;
            next if $room <= 0;
            $part = $room if $part > $room;
        }
        $amount += $part * $net * $step->{rate} / 100;
        $sold   += $part;
        $copies -= $part;
        last if $copies == 0;
    }
    return sprintf('%.0f', $amount);
}

# 123450 cents as "1,234.50"
sub money {
    my ($cents) = @_;
    my $text = sprintf('%.2f', $cents / 100);
    1 while $text =~ s/^(-?\d+)(\d{3})/$1,$2/;
    return $text;
}

1;
