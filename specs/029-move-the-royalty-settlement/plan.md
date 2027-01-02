# Plan: royalty settlement in TypeScript

## Layout

`samples/typescript-royalties/`, next to the old code:

| File | Content | Module |
| --- | --- | --- |
| `src/numbers.ts` | Rounding to the even number, the number format of the average and the balances, `money` | `quote` |
| `src/files.ts` | Reading lines and fields, errors of the file system | `quote` |
| `src/contracts.ts` | `readContracts`, `saleError`, `netPrice`, `royalty` | `quote` |
| `src/quote.ts` | The program as a function of its arguments | `quote` |
| `src/royalties.ts` | The same for the settlement | `royalties` |
| `src/bin/quote.ts`, `src/bin/royalties.ts` | Entry points: pass the arguments on, write the output, set the exit code | both |
| `test/**/*.test.ts` | Unit tests | both |

`lib/Contracts.pm` and `bin/quote` are one module, because a case can reach the library only
through a program. `royalties` comes last. It alone waits for question 1.

## Tools

- **Node.js 24**, which is on the runner of CI, and its standard library. The programs need no package.
- **TypeScript 7.1** with `strict`, compiled by `tsc` to `dist/`. It is also the linter
  (`tsc --noEmit` with the checks for unused code).
- **Vitest 5.1** with its **Istanbul** coverage for the tests. A trial showed that its LCOV report
  also counts the missing `else` of an `if`.

All of them are development dependencies with exact versions in `package.json` and a lock file. The
GitHub Advisory Database has no entry for these versions.

## How things map

| Perl | TypeScript |
| --- | --- |
| Texts that are bytes | Files and arguments are handled as `latin1` strings, one character for each byte, and written back the same way. Arguments are converted with `Buffer.from(argument, 'utf8').toString('latin1')`. Columns, cutting and sorting are then right without further work |
| `\s`, `\d`, `uc`, `lc` | Explicit ASCII classes: `[ \t\n\v\f\r]`, `[0-9]`, `[a-z]`. JavaScript's `\s` and `trim` also remove `A0`, and `toUpperCase` changes letters beyond ASCII |
| `$` at the end of a pattern | `\n?$`, where an argument can reach the pattern |
| `split` | Drops empty fields at the end, which JavaScript's `split` keeps |
| Numbers | `number`, the same 64-bit format. The order of the operations stays, because another one can move a value across a half |
| `sprintf('%.0f')` | A function that rounds an exact half to the even number. `Math.round` and `toFixed(0)` round it up: a trial gave 1, 2, 3, 4 for 0.5, 1.5, 2.5, 3.5, and Perl gives 0, 2, 2, 4 |
| `sprintf('%.2f')` | `toFixed(2)`. The values are whole cents divided by 100, so there are no halves |
| `print` of a number | 15 significant digits, no zeros at the end, an exponent below 0.0001. `toPrecision(15)` rounds halves up, so halves need their own rule: for 3.25 / 262144, it gives `…132813`, and Perl `…132812` |
| `-0` | Becomes `0` before it's shown |
| Hashes | `Map`, so a code such as `__proto__` in the balances is harmless |
| `die` | One class `Stop` for expected errors. The entry point writes `<program>: <message>` and sets the exit code 2. Other errors aren't caught there, so a bug doesn't look like a wrong file |
| `$!` | The text of the system for the error codes of `node:fs`, such as `No such file or directory` |

Files are read and written as a whole and synchronously: they're small, and each step needs the
one before. Every write is checked, also that to the standard output (`kept-data`).

## Cases

A case starts with the name of the program. `royalties` needs an existing folder, and a case can't
have an empty one, so `out/.keep` creates it. Cases compare the error output, except where the
system words the message.

At most one code without a contract may be in a case, because the old order is random.
These inputs are easy to miss, so the next steps need cases for them:

- exact halves for FR-013 with one step and across steps, and sums that are a half only on paper
- FR-018 with an exact half: price `0.01`, steps `0.1:199288/0.2`, 262144 direct copies
- a name or title that begins or ends with the byte `A0` or `85`, for example `à`, for FR-001
- a title whose 28th byte is inside a character
- authors that differ only in capitals
- a folder as each of the input files (`kept-data`)
- balances of exactly 49.99 and 50.00, also through returns

## Coverage of the old code

Devel::Cover measures statements, branches and each way through a condition. It has no LCOV report, so
`modernization/perl/Devel/Cover/Report/Lcov.pm` writes one. It only translates the
database of Devel::Cover. A way through a condition that no input can take will show up as not reached,
and needs a reason in `modules.json`.

## Perl 5.40.1 on another system

CI runs Ubuntu 26.04. The session of a cloud agent can still run Ubuntu 24.04 with Perl 5.38.2, and
then the build in `modernization.toml` refuses to go on. These commands, run from the root of the
repository, prepare a container with the right version and the same Node.js:

```bash
docker run -d --name royalties-perl -v "$PWD:$PWD" -w "$PWD" \
  -v "$(dirname "$(dirname "$(readlink -f "$(command -v node)")")"):/opt/node:ro" \
  -e PATH=/opt/node/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  ubuntu:26.04 sleep infinity
docker exec royalties-perl sh -c 'apt-get update -q && apt-get install -y -q sudo git python3 && git config --global --add safe.directory "*"'
docker exec royalties-perl python3 .specify/extensions/agentic/scripts/python/modernize.py setup
```

The harness then runs in it, for example:

```bash
docker exec royalties-perl python3 .specify/extensions/agentic/scripts/python/modernize.py check --main origin/main
```

## Rejected

| Alternative | Why not |
| --- | --- |
| Whole cents or a decimal library instead of `number` | Gives other results where the binary value isn't exactly a half |
| Texts decoded as UTF-8 | The statement counts bytes and can cut a character in half |
| One module for everything | `quote` can go on while question 1 is open |
| Running the `.ts` files without a build | Works in Node.js 24, but a compiled program doesn't depend on that feature |
| Node's own coverage or c8 | They take their branches from V8, which doesn't report the missing `else` of an `if` |
| A package for the command line | Two programs with only positional arguments don't need one |
| Perl built from source, or the one of the runner's system | The issue names the package of Ubuntu 26.04 |
