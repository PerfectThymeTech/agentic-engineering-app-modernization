# Modernize an application

Move an existing application to another language or stack. You add the old code and
name the target language. Agents work out what the old code does, port it module by
module, and prove for each module that the new code does the same. At the end, you
review one pull request and merge it.

It works for any pair of languages, because it compares what the programs *do*: the
same input goes into the old and the new code, and the results must be equal.

## Quick start

1. **Create your repository** with **Use this template**
   ([setup](setup.md#use-this-baseline-in-a-new-repository)). Don't fork it: in a fork, a
   modernization works only in a local session. Then add the old code with
   its tests to the default branch, in a folder of its own, for example `legacy/`.
   Check with `git status --ignored legacy` that `.gitignore` leaves nothing out that
   belongs to it, such as a folder named `build/`.
2. **Open an issue** with the *Modernization* form. It asks for the folder, the target
   language, and what the agent can't see, such as the version that runs in production.
3. **Start it:**

   | Where | How | What you need |
   | --- | --- | --- |
   | **On GitHub**, without your computer | Add the label `modernize:ready` | The [two secrets](setup.md#secrets-for-the-agentic-workflows) and the [agentic workflows](setup.md#turn-on-the-agentic-workflows). Also turn off [*Require approval for workflow runs*](setup.md#manual-steps): otherwise, GitHub holds all checks of Copilot's work, and the first step never ends |
   | **In a local session**: the Copilot CLI, the Copilot app, or an IDE | Run `/speckit-agentic-modernize <issue>` in a checkout. See [what to know](#in-a-local-session) | Python 3.11, Git 2.38 and the GitHub CLI 2.48, or later versions, and the tools for both languages |

That's all. The agent opens pull requests as it goes. You don't have to approve a plan,
comment `continue`, or merge its modules.

## What happens

```mermaid
flowchart TD
    I["Issue 🧑<br/>old code, target language"] --> U["Understand the old code<br/>spec, modules, commands"]
    U --> C["Next module:<br/>record what the old code does"]
    C --> P["Port it and compare<br/>until nothing differs"]
    P --> R["Review by<br/>separate agents"]
    R --> M["Merge into the<br/>modernization branch"]
    M -- "more modules" --> C
    M -- "all ported" --> F["One pull request<br/>into main"]
    F --> H["Review and merge 🧑"]
    P -. "real gap" .-> Q["Question 🧑"]
    Q -.-> P
```

| Step | The agent | Result |
| --- | --- | --- |
| **Understand** | Builds and tests the old code, describes what it does, and splits it into modules, dependencies first | `spec.md`, `modules.json`, `modernization.toml` |
| **Each module** | Runs the old code to record its results, also where the old tests have gaps. Ports the module, and repeats the comparison until nothing differs | One reviewed pull request into the branch `modernization/<NNN>-<slug>`. It merges by itself |
| **The end** | Opens one pull request into your default branch. It lists everything that no check can judge | **You review and merge it** |

A small application is one module. On GitHub, a session ends after at most 59 minutes,
and the next one starts by itself.

### Who checks the agents

- **`Project checks`** runs the comparison and measures the coverage, on every pull
  request.
- **Separate agents** review every module against the old code. On GitHub, these are the
  spec-conformance review and Copilot code review. Both have to cover the last change,
  because nobody else looks at a module. They run up to three times each, and after that
  the module waits for you. In a local session without the
  agentic workflows, it's another agent, and its review is stored in
  `specs/<NNN>-<slug>/reviews/`.
- **`SDD gates`** makes sure that only a real modernization skips the approval: the
  issue comes from a person with write access and its form, the branch belongs to that
  issue, and the pull request changes neither the old code nor the harness. The workflow
  that merges a module checks this again with its own scripts.

Nothing except you merges into the default branch.

## When it asks you

Only when it matters:

- A calculation, a business rule or another result for ordinary input is in doubt, for example
  because the old code contradicts its tests or a manual.
- A documented message, return code or file layout would change.
- A security or privacy problem would stay.
- A dependency has no equivalent in the target language, or the old code can't run in the build
  environment.
- The new code would behave differently, or something can't be tested or measured.

**It settles four kinds of rare technical cases without you.** The last pull request lists each
one with its reason under *Settled by rule*, and you can
[change it](#change-something-before-you-merge) there:

| Rule | Example | The new code |
| --- | --- | --- |
| **Kept data** | A file is cut off, and the old code fills the gap with somebody else's data | Keeps the data apart and reports an error |
| **Beyond a field** | A total has more digits than its field, and the manual promises an error that never comes | Does what the old code does |
| **Undefined result** | The old result depends on accidental memory | Has a result of its own |
| **Unused feature** | The old runtime has a setting that nothing in the repository uses | Doesn't have it |

The agent sees only the repository. If your own scripts use more of the old runtime, name it in
the issue.

The agent first does everything that doesn't depend on the answer, and then asks all its
questions at once, each with a recommendation. A question holds back only the modules that
wait for its answer, and the last pull request. On GitHub, a 🔔 mentions you. Answer with one
comment on the pull request:

```text
@copilot Q1: B, Q2: recommended
```

In a local session, answer in the chat, or with a comment without `@copilot`. With it, the
comment would start a second session on GitHub.

A 🔔 also comes when the work stops for another reason, for example when a check still fails
after the agent tried to repair it. It says why, and what you can do. On GitHub, a run every
four hours looks for steps that nothing moves, so none gets lost.

## What the check proves

`modernize.py check` passes only if:

- the old code gives the recorded result for every case. So nobody can write down a
  result that the old code doesn't give. It runs exactly as it was committed: a command
  that changes it fails the check;
- the new code gives the same results. Each side builds and runs in its own copy of the
  repository without the other side, so neither can answer for the other;
- the tests of the new code run 100% of its lines and branches;
- the cases that both sides ran reach all of the old code of each finished module, or a
  reason says why some of it can't run. This finds behavior that the old tests never
  covered;
- every old file is in a module, or a reason says why it isn't ported.

**What it can't prove.** Equal results for the recorded inputs don't prove equal results
for every input. In our own trial, a rounding mistake passed with 100% coverage on both
sides, because no case hit an exact half cent. That's why the agent also compares a few
hundred generated inputs per module, [tests its own cases](#tools-that-test-the-cases), and
why reviewers look for missing values. If your application has rules that matter, such as
money, add inputs that you know to be difficult to the issue.

A gap never passes silently. The summary of `Project checks` and the last pull request
list everything that was skipped, excused or not measured. That list stays current until you
merge. One thing it can't know: which single lines the settings of a coverage tool leave out.
It names the commands, and the reviewer checks those settings.

## In a local session

- **On Windows,** use WSL or a Linux container, because CI runs the same commands on Linux.
  Clone the repository **inside** of it. A worktree from Windows doesn't work there, and a
  mounted Windows folder is about 40 times slower.
- **Use the system of CI.** `Project checks` runs on `ubuntu-latest`, which was Ubuntu 26.04
  in January 2027. Its log names the version under *Set up job*. Its package of the old
  runtime can be another version than yours, with other results. So pin the version from
  production in `setup`, and name it in `language`.
- **The last pull request needs a review from Copilot.** Without the
  [agentic workflows](setup.md#turn-on-the-agentic-workflows), nobody requests it, and
  `SDD gates` stays red. Select Copilot under **Reviewers**. When its review is there and its
  threads are resolved, run `SDD gates` again: **Checks → SDD gates → Re-run jobs**.
- **The status block** in the description follows about a minute after each push, when
  `SDD gates` has run.

## Change something before you merge

Comment `@copilot <what to change>` on the last pull request, or tell the local session. The
agent commits it to the branch `modernization/<NNN>-<slug>`, and the checks and reviews of the last pull
request cover it. On GitHub, its list of what no check can judge updates itself. In a local
session, the agent runs `modernization.py finish --issue <N>` again for that.

## After the merge

The old and the new code are now both on your default branch, and every pull request still
compares them. As soon as you want to change what the application does, end that, in a
pull request with the label `sdd:exempt`:

1. Delete the old code, `modernization/drivers/` for the old side, and the whole `[source]`
   section of `modernization.toml`. The check allows that only now, because your default
   branch has the finished modernization. From then on, `modules.json` is only history:
   features can rename and delete what was ported.
2. Keep the cases: they are regression tests of the new code. When a feature changes a
   result on purpose, run `modernize.py record` and review the difference.

From then on, use the [normal development cycle](process.md). To stop the coverage check
and the cases as well, remove the step *Compare the old and the new code* from
`.github/workflows/ci.yml` and call your own tests there.

## Reference

Commands below are short for
`python3 .specify/extensions/agentic/scripts/python/modernize.py <command>`.

| Command | Use |
| --- | --- |
| `check` | Everything above. Add `--setup` to install the tools first, as CI does |
| `record` | Run the old code and store its results as the expected ones. `--only tax/` limits it to one module. `--decided` runs the new code instead, only for the cases with a `decision` |
| `next` | Name the next step |
| `setup` | Install the tools for both sides on this machine |

### The config file

`modernization.toml` is the only file that knows your languages. The agent fills it in. This
example moves a Python program to TypeScript:

```toml
spec = "specs/012-billing"

[source]                            # the old code. Nobody changes it during the modernization
path = "legacy"
language = "Python 2"
setup = ["sudo apt-get install -y python2"]   # tools for the machine
test = ["cd legacy && python2 -m unittest discover"]
run = "python2 {root}/legacy/billing.py"      # runs one case

[source.coverage]                   # finds old code that no case reaches
before = ["rm -rf build/old && mkdir -p build/old"]   # build/ is in .gitignore
run = "python2 -m coverage run -p --branch {root}/legacy/billing.py"
env = { COVERAGE_FILE = "{root}/build/old/.coverage" }
after = ["cd build/old && python2 -m coverage combine && python2 -m coverage xml -o old.xml"]
report = "build/old/old.xml"
format = "cobertura"

[target]                            # the new code
path = "app"
language = "TypeScript"
build = ["npm --prefix app ci", "npm --prefix app run build"]   # also fetches dependencies
lint = ["npm --prefix app run lint"]
test = ["npm --prefix app test"]
run = "node {root}/app/dist/main.js"

[target.coverage]                   # must reach 100% of the lines and branches
command = ["npm --prefix app run coverage"]
report = "app/coverage/lcov.info"
format = "lcov"                     # or cobertura, or jacoco
files = ["app/src/**/*.ts"]
tests = ["app/test/**/*.ts"]
```

- **`{root}`** in `run` and `env` is the repository's folder. Every case runs in its own
  empty folder, so data that has to last longer needs such a path.
- **Each side works in a temporary copy** with the files that Git knows or would add. So
  nothing in your checkout changes, and nothing that `.gitignore` names is there: `build` has
  to create it. What a command writes belongs in a folder that `.gitignore` names, never over
  the old code, the measured new code or a driver. If the old build writes into its own
  folder, build in a copy: `mkdir -p build && cp -r legacy build/src && make -C build/src`.
  The coverage of a file there counts for the original as long as both are equal.
- **`setup`** installs tools on the machine, and only CI and Copilot's environment run it.
  What the project itself needs, such as `npm ci`, belongs in `build`. CI checks the new side
  before it runs the old side's `setup`, so each side lists everything that it needs itself.
- All other commands run from that folder with the system's shell. The old tests run last,
  because what only they reach doesn't count as compared.
- **`timeout_seconds`** at the top limits each case. The default is 60.

What isn't there doesn't pass silently:

| Left out | Result |
| --- | --- |
| The file, `[source]`, `run`, `[target] test`, or `[target.coverage]` | The check fails. `[source] run` can be left out only if a person accepted that the old code can't run here |
| `[source.coverage]`, or branches in its report | The check fails, unless a person accepted that no tool can measure it. The summary then says "not measured" |
| `build`, `lint`, or `[source] test` | The summary says what didn't happen |
| An old file that is in no module | The check fails until a module or `not_ported` names it |
| New code that is in neither `files` nor `tests` | The check fails |
| A module without a measured file, or with one outside of `[target] path` | The check fails |
| Other changes outside of `[target] path`, and files there that no tool measures | The summary and the last pull request list them |
| A file that a case writes outside of its own folder | The check fails: nobody would compare it |
| Files without code that runs, such as headers | The check fails until `without_code` names them, in the `coverage` section of their side |
| Branch data in the new code's coverage report | The check fails, unless a person accepted it |
| Longer stretches of new code that the coverage tool doesn't count | The summary lists them, because the tool's own settings can hide code |

Three more sections are for special cases:

```toml
[[normalize]]                       # a value that changes with every run
pattern = '\d{4}-\d{2}-\d{2}'
replace = "<date>"
reason = "The report prints the day on which it runs."

[[exception]]                       # a gap that a person accepted
rule = "branches-not-measured"      # or old-code-not-run, old-code-not-measured, old-tests-fail, not-covered
reason = "No tool measures branches for this language."
decision = "https://github.com/acme/billing/pull/14#issuecomment-123456"

[[settled]]                         # a case that the agent settled by rule. It's only listed
rule = "unused-feature"             # or beyond-a-field, undefined-result, kept-data
where = "`PYTHONOPTIMIZE`"
reason = "Nothing in the repository sets it."
```

`not-covered` also needs the `path` and the `code` of the line. If the same text is in the file
more than once, `code` starts with the lines before it, so that it fits only one place. The
link has to lead to a comment by a person with write access, and `SDD gates` checks that.

A `[[normalize]]` rule may not hide a whole output. Keep each one as narrow as possible: the
last pull request lists it with the number of cases in which it hides something.

### Coverage tools

The report has to be in the LCOV, Cobertura or JaCoCo format, and it needs branch data:

| Language | Tool | Notes |
| --- | --- | --- |
| C, C++ | gcc `--coverage` with `lcov` | Turn on branches: `--rc branch_coverage=1` |
| Python | coverage.py with `--branch` | `coverage lcov` or `coverage xml` |
| Java, Kotlin | JaCoCo | The XML report |
| JavaScript, TypeScript | c8 or Istanbul | LCOV |
| C#, F# | coverlet | Cobertura |
| COBOL (GnuCOBOL) | `cobc --coverage` with `gcov` | It measures the C code that `cobc` generates. A small script assigns that to the COBOL lines ([example](https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/16)) |
| Rust | `cargo +nightly llvm-cov --branch --lcov` | Branches [need a nightly toolchain](https://github.com/taiki-e/cargo-llvm-cov). Use it only for this run, and pin its date |
| Go | | The built-in tool counts statements, not branches. Without another tool, this needs an exception |

We have run those for C, Python, Java, COBOL and Rust. The others should work the same way, but
nobody has tried them here.

### Tools that test the cases

Full coverage doesn't show whether a case would notice a mistake. So once per module, the agent
puts mistakes into the new code, one at a time, and runs the cases (*mutation testing*). Its log
in `gates.md` says how many they missed, and why the rest doesn't matter. CI doesn't repeat it,
because it takes long.

| Language | Tool | Notes |
| --- | --- | --- |
| Rust | [cargo-mutants](https://mutants.rs) | **We have run it.** It changes neither numbers nor `>=` into `>` |
| JavaScript, TypeScript | [StrykerJS](https://stryker-mutator.io) | Nobody has tried it here. Its [command runner](https://stryker-mutator.io/docs/stryker-js/configuration/) can start any command |

These tools run the project's own tests. So that the cases count, the agent adds a test for the
time of the run that runs them.

**A tool isn't enough.** In our first port, no case noticed when a value was rounded instead of
cut before the next rounding. cargo-mutants tried 102 changes in that file, and the cases noticed
all that it could build. The gap showed only when cutting and rounding were swapped on purpose.

### Cases

A case is one run of a program. Each module has its cases in `modernization/cases/<module>.json`,
or in several files in a folder of that name:

```json
[
  {
    "name": "half-cent",
    "why": "FR-004: half cents are rounded up",
    "args": ["--month", "2"],
    "stdin": "A 1002 N\n",
    "files": {"rates.csv": "N;125\n"},
    "expect": {"exit": 0, "stdout": "1 bill\n", "files": {"bills.csv": "A;0.03\n"}}
  }
]
```

- `expect` comes only from `modernize.py record`. It holds the exit code, the output, and
  every file in the case's folder that the program wrote, changed or deleted (`null`). If a
  program writes elsewhere in the repository, the check fails. It can't see writes outside of
  the repository, so a driver has to collect those.
- `"stderr": true` also compares the error output. By default, it isn't compared, because
  another runtime words its messages differently. `env` sets environment variables.
- Binary data is `{"base64": "..."}`.
- If a person decided that the new code behaves differently, the case has a `decision` with
  the `reason` and the link. Then `expect` holds the new result, and `modernize.py record
  --decided` writes it. The old code has to give another one.
- If the rule *Kept data* settles the case, its `decision` has `"rule": "kept-data"` instead of
  the link. Nobody decided about it, so it doesn't count for the coverage of the old code, and a
  module needs other cases, too. No other rule can let a case differ.

### Modules

`specs/<NNN>-<slug>/modules.json` is the plan and its progress:

```json
{
  "modules": [
    {"name": "tariff", "source": ["legacy/tariff.c"], "target": ["app/tariff.py"], "status": "done"},
    {"name": "main", "source": ["legacy/main.c"], "target": ["app/main.py"], "depends_on": ["tariff"], "status": "pending"}
  ],
  "not_ported": [{"path": "legacy/docs/**/*", "reason": "Documentation"}],
  "not_reached": [{"path": "legacy/tariff.c", "lines": "40-52", "reason": "Nothing calls old_fee()."}]
}
```

`status` is `pending`, `blocked` (with the `question`), or `done`. Each step has to change the
status of its module, or take it out of the plan: nobody needs it, or another module has its
code now. Its old files then belong under `not_ported` with the reason, or to that module.
Every `target` is below `[target] path`. `not_reached` names exactly the lines that no case
reaches, or that run without one of their branches. Such a branch can come from the compiler
alone: then the reason says so.

### Apps that aren't command-line programs

A case is always one run of a program. A library, a web service or an app with a database has
no such program, so each side gets a **driver**: a small program that takes the case, calls the
app, and writes down what came back. The config file stays the same, and only `run` changes:

```toml
[source]
run = "python3 {root}/modernization/drivers/old.py"

[target]
run = "node {root}/modernization/drivers/new.js"
```

The agent writes the drivers, each in the language that reaches its side most easily.

| App | The case gives | The driver | It writes |
| --- | --- | --- | --- |
| **Library** | The function as an argument, its parameters as JSON on standard input | Calls the function | The result as JSON. For an error, its kind and the data that callers use |
| **Web service** | A list of requests on standard input | Starts the service on a free port, waits until it answers, sends the requests in order, and stops it | Status, relevant headers and body of each response |
| **App with a database** | The starting rows as files | Creates an empty database, loads the rows, runs the app, and deletes the database | One file per table, sorted by key |
| **Batch job or message queue** | The incoming files or messages as files | Delivers them and runs the job once | The outgoing files or messages |

These can be combined: a web service with a database writes the responses to standard output
and the tables to files.

**A web service often needs only one driver,** because HTTP is the same for both sides. Both
`run` commands then name it and differ in the command that starts the service:

```toml
[source]
run = "python3 {root}/modernization/drivers/service.py python3 {root}/legacy/service.py"

[target]
run = "python3 {root}/modernization/drivers/service.py java -cp {root}/build/new Service"
```

**Rules for a driver:**

- It translates, and nothing else: no rule of the app, no default, no correction. If the sides
  need different handling to agree, that's a difference to report.
- Both sides write the same format. Numbers keep every digit, and text keeps its spaces.
- Each run starts clean, with its own port, database and files.
- It reports everything that a caller can see, including errors. What it leaves out is never
  compared.
- It stops the app normally, not by force. Many coverage tools write their data only when the
  program ends.
- Values that change with every run stay in the output. A `[[normalize]]` rule removes them
  from both sides, where everybody can see it.

No check can tell whether a driver is right. So reviewers read each one, and the summary lists
them. The coverage of the old code helps, too: it shows whether the driver really reached it.

**What no driver reaches,** such as a layout on a screen or a printer, is compared one level
below, for example as the data that the screen gets. For the rest, the agent asks you.

### Limits

- One modernization at a time in a repository. For the next one, end the comparison first
  ([After the merge](#after-the-merge)).
- The old and the new code are in two separate folders of the same repository.
- `Project checks` needs both toolchains on a GitHub-hosted Linux runner. If the old code runs
  only elsewhere, the agent asks you whether recorded results are enough.
- Speed, memory use and appearance aren't compared. Name them in the issue if they matter.

### Labels

| Label | Meaning |
| --- | --- |
| `modernize:app` | The issue asks for a modernization. The form sets it |
| `modernize:ready` | Start it, or start its next step again |
| `modernize:understand`, `modernize:translate`, `modernize:review` | Current phase. In `review`, every module is ported |
| `sdd:needs-input` | **Waiting on you** |

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| *The modernization didn't start* | The comment says why. Fix it, and add `modernize:ready` again |
| Nothing happens any more | Open the newest pull request into `modernization/<NNN>-<slug>`. If it waits for nothing, run **Actions → Modernization → Run workflow** with its number. If none is open, add `modernize:ready` to the issue |
| *GitHub holds the checks of …*, or **Approve and run workflows** in the merge box | Turn off [*Require approval for workflow runs*](setup.md#manual-steps). Then select **Approve and run workflows** once for what is already held |
| *Review triage failed*, and the run says *Refusing PR checkout in forked repository* | Your repository is a fork, and review triage can't run there. [Use one from the template](setup.md#use-this-baseline-in-a-new-repository), or turn the workflows off (`tooling/repo/enable-agentic-workflows.sh --off`) and go on in a local session |
| A session stopped and no new one starts | Comment `@copilot continue` on the pull request. After 8 sessions for one pull request, or one without progress, it waits for you |
| *This needs the GitHub CLI 2.48 or later* | The package of your system can be older. Install it from [cli.github.com](https://cli.github.com) |
| A module is done but doesn't merge | The run of **Modernization** says what it waits for. After three reviews of a kind, add `sdd:re-review`, or re-request the one from Copilot |
| `SDD gates`: *#12 doesn't ask for a modernization* | The issue needs the label `modernize:app`, both answers of the form, and an author with write access. Open a new one with the form |
| `SDD gates`: *a modernization's ledger, which has no approval* | The pull request goes into the wrong branch. Only `modernization/<NNN>-<slug>` is right, and only that branch may go into the default branch |
| *Only the line endings differ* | The cases were recorded on another operating system. Add the `[[normalize]]` rule that the message names |
| *isn't what was committed*, or *the commands or cases change …* | Something changes the old code, for example a `build` that writes into its folder. Build in a copy of it ([example](#the-config-file)), and commit the old code to the default branch first. Never convert it, in no folder: it has to run as it was committed |
| *The old code gives two results for the same input* | Something changes with every run, such as the time. Add a narrow `[[normalize]]` rule |
| `record` says that results *ended with an error* | Check whether the program did that on purpose, or whether the driver or the command is broken |
| A tool can't be installed in Copilot's session | Put it into `setup`. Copilot's environment runs that before its firewall starts, from the second session on. Or [allow its host](setup.md#manual-steps) |
