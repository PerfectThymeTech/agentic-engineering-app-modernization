package Devel::Cover::Report::Lcov;

# Writes the coverage of the old Perl code as an LCOV report, because Devel::Cover
# has no such report. Used by [source.coverage] in modernization.toml:
#
#   cover -report lcov -outputdir FOLDER DATABASE     writes FOLDER/lcov.info
#
# DA has the statements. If a line has several, the one that ran least counts, so
# that a statement that never ran isn't hidden by another one. BRDA has both sides
# of each branch and each way through a condition (`&&`, `||`, `or`).

use strict;
use warnings;

sub report {
    my ($class, $db, $options) = @_;
    my $name = "$options->{outputdir}/lcov.info";
    open(my $out, '>', $name) or die "$name: $!\n";
    foreach my $path (@{ $options->{file} }) {
        my $file = $db->cover->file($path);
        print $out "SF:$path\n";
        my $statements = $file->statement;
        foreach my $line (sort { $a <=> $b } $statements ? $statements->items : ()) {
            my ($least) = sort { $a <=> $b } map { $_->covered || 0 } @{ $statements->location($line) };
            print $out "DA:$line,$least\n";
        }
        foreach my $kind (qw(branch condition)) {
            my $criterion = $file->$kind or next;
            foreach my $line (sort { $a <=> $b } $criterion->items) {
                my $number = 0;
                foreach my $one (@{ $criterion->location($line) }) {
                    my $way = 0;
                    print $out "BRDA:$line,$kind$number,", $way++, ',', $_ || 0, "\n" foreach $one->values;
                    $number++;
                }
            }
        }
        print $out "end_of_record\n";
    }
    close($out) or die "$name: $!\n";
    return;
}

1;
