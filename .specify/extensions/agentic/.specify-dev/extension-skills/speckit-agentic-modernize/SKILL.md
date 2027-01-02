---
name: speckit-agentic-modernize
description: Port an existing application to another language, step by step, and ask
  a person only about real gaps
compatibility: Requires spec-kit project structure with .specify/ directory
metadata:
  author: PerfectThymeTech/agentic-engineering
  source: extension:agentic
  version: 1.5.0
---

# Agentic Modernize Skill

# Modernize an application

## User Input

```text
$ARGUMENTS
```

You **MUST** consider the user input before proceeding (if not empty). It
usually names a GitHub issue (`#12`, `12`, or an issue URL).

## Goal

Move the application that the issue names to the target language. For the same
input, the new code gives the same results as the old code, and its tests run
all of its lines and branches. Work through the steps without waiting for a
person, until every module is ported.

```text
understand ─► port module 1 ─► port module 2 ─► … ─► [human] merge into the default branch
              each step: cases from the old code ─► new code ─► check ─► review ─► merge into the modernization branch
```

Read `docs/modernization.md` first: it explains the files, the config and the
drivers. Your rules are in *Modernizing an application* in
`.github/copilot-instructions.md`.

In this command:

- `gates.py` is `python3 .specify/extensions/agentic/scripts/python/gates.py`,
  always with `--feature-dir <DIR>` after the subcommand.
- `modernize.py` is `python3 .specify/extensions/agentic/scripts/python/modernize.py`.
- `modernization.py` is `python3 tooling/ci/modernization.py`. It needs
  `GITHUB_REPOSITORY=<owner>/<repo>` in the environment and the GitHub CLI 2.48 or later.
- Use `python` if `python3` isn't available.

## Where you run

- **Cloud agent session:** your pull request already goes into the
  modernization branch. Do one step, then end the session: the *Modernization*
  workflow reviews, merges, and starts the next one. If your base branch isn't
  `modernization/<NNN>-<slug>`, stop and tell the person to add the label
  `modernize:ready` to the issue instead of assigning you by hand.
- **Local session** (an IDE, the Copilot CLI, or the Copilot app): do every
  step yourself, one after the other, in this session. Don't stop between them.
  *In a local session* in `docs/modernization.md` says where to clone and which
  system to use.

## Steps

### 1. Find your place

1. Read the issue: *Old code*, *Version in production*, *Target language*, *Constraints*
   and *Used outside of this repository*.
2. Locally, run `modernization.py start --issue <N> --local`. It checks the
   issue, creates the branch if needed, and names it. Then fetch, and create
   your step's branch from it:
   `git switch -c modernize/<NNN>-<step> origin/modernization/<NNN>-<slug>`.
   In the cloud, stay on your `copilot/*` branch.
3. `DIR` is `specs/<NNN>-<slug>`, the same name as the modernization branch. If
   it has no `gates.md`, run `gates.py init --issue <N> --kind modernize`.
4. Choose the step:
   - `step_state: in-progress`: go on with the ledger's `step`. If a person
     answered questions, apply the answers first (*Ask a person*).
   - `understand` isn't `done`: the step is `understand`.
   - Otherwise `modernize.py next` names it: `port <module>`, `ask <modules>`
     (*Ask a person*), or `verify` (step 5).
5. Record it: `gates.py set step=<step> step_state=in-progress awaiting=agent`.

### 2. The step `understand`

1. **Get the old code to run.** Build it and run its tests. Put the commands in
   `[source]` of `modernization.toml`. Write down which tests pass. If it
   doesn't run, try other versions of its tools, a compatible compiler, or a
   container before you ask. Use the version that runs in production, if the issue names
   it. Pin the version in `setup`, and name it in `language`: another one can give other
   results, and the last pull request says which one ran.
2. **List everything** under the old path: programs, libraries, data formats,
   screens, jobs, and the systems it talks to. Nothing may get lost: every file
   ends up in a module or, with a reason, under `not_ported`.
3. **Write `DIR/spec.md`: what the old code does**, one requirement (`FR-###`)
   per behavior, with the file and line where you found it. Take it from the
   code and its tests, not from what would make sense. Include number formats and
   rounding, sort orders, limits, error handling, character sets, and everything
   odd. Compare it with the written rules you find, such as manuals, comments that
   state a rule, and the issue.
4. **Split it into modules** in `DIR/modules.json`, dependencies first. A module
   is a part that a case can run on its own and that one reviewer can follow. A
   small application is one module. The program's entry point comes last. Put some
   code with a condition into the first module, because branch coverage can't be
   measured without one.
5. **Choose how the new code looks** in `DIR/plan.md`: folders, libraries, how
   data types map, how errors work, and a replacement for each dependency. Write
   idiomatic code for the target language, not a line-by-line copy. Name what you
   rejected and why.
6. **Complete `modernization.toml`.** Both sides get a `run` command. If the app
   isn't a command-line program, write the drivers now. Pick a coverage tool for
   the new code that measures branches; a pinned nightly or preview toolchain only
   for that run is fine. Each side's `setup` lists all tools that this side needs, also
   for its driver. No command may change the old code or a driver. If the old build
   writes into its own folder, build in a copy below `build/` and measure there. For
   the old code, measure the lines and branches that the cases reach. If no tool can,
   that's a question for a person.
7. **Turn the inputs of the old tests into cases**, then
   `modernize.py record` and `modernize.py check`.
8. Ask about gaps that concern the whole application now (*Ask a person*). Then
   `gates.py set understand=done`, and finish the step (step 4).

### 3. The step for one module

1. **Close the gaps in the cases first.** Go through the module's old code and its
   requirements. Add cases for each rule, both sides of each condition, boundaries,
   empty and wrong input, and each error. Run
   `modernize.py record --only <module>/`. Never write or edit `expect` yourself.
2. **Port the module** with unit tests in the target's own test framework. Keep
   the behavior, also where it looks wrong. Note oddities in `spec.md`.
3. **Then try many inputs, not only chosen ones.** Full coverage proves that the
   code ran, not that it's right: a rounding mistake can hide behind it. Write a
   small generator and add a few hundred generated cases for the module, for
   example in `modernization/cases/<module>/generated.json`. Aim at values around
   every limit, at exact halves for each rounding, at long and empty text, and at
   characters outside ASCII. Where a value is cut or rounded before a later step, find
   inputs for which the final result differs without that. Record them from the old code like the others. The
   generator itself doesn't stay.
4. Set the module's `status` to `done` and run `modernize.py check` until it
   passes. It names every difference, every line of the old code that no case
   reaches, and every line and branch of the new code that no test runs.
   - Old code that really can't run, such as a function without a caller, goes
     under `not_reached` with the reason and exactly its lines. So does a line that runs
     without a branch that only the compiler has. Code that could run but that you can't
     trigger is a question.
   - Only the cases of finished modules count for their old code. So a module that
     others call needs its own cases.
   - A difference is a mistake in the new code until you've proved otherwise.
   - Values that change with every run get a `[[normalize]]` rule that is as narrow
     as possible.
5. **Test the cases once, before the review.** Change the new code in one place at a
   time, run the module's cases, and see whether one fails. Change:
   - each operator, and each number that the code compares or calculates with. Use a tool
     if the language has one (*Tools that test the cases* in `docs/modernization.md`), and
     a small script for what it leaves out.
   - each place that cuts or rounds a value: swap the two, change the number of places, or
     leave the step out. Tools normally don't try that, and the first port had its gap there.

   The cases have to notice it, not only the unit tests: those repeat what you understood.
   A change that no case notices needs one if it alters a result for valid input. Look for
   the input, and record it from the old code. Log it with `gates.py log "cases tested:
   <how many changes>, <how many missed>, <why the rest don't matter>"`, or that there is no
   tool and what you did instead. None of this stays in the repository or runs in CI.
6. Commit and push after each finished piece, and log it with
   `gates.py log "<what is done>"`. Automatic continuation counts these entries as
   progress.

### 4. Finish the step

1. **Open the pull request** into `modernization/<NNN>-<slug>`, as a draft.
   Title: `feat(<slug>): port <module>`, or `docs(<slug>): describe the old code`
   for `understand`. The body starts with a summary of one to three sentences, then
   has the line `<!-- sdd-status:start -->`, the line `<!-- sdd-status:end -->`, and
   last `Refs #<N>`. Never write `Closes`.
2. **Review.** Check whether the repository's review automation is on:
   `gh variable get AGENTIC_WORKFLOWS`.
   - `on`: the workflows review the pull request once it's ready.
   - Anything else, or the variable is missing: start a **separate agent**, such as
     the `spec-reviewer`. Give it the pull request's base and head commit, and tell
     it to follow *Modernization pull requests* in
     `.github/agents/spec-reviewer.agent.md`, and to write its review into
     `DIR/reviews/<step>.md` and commit only that file. Then the history shows that
     nobody changed its words. Fix what it finds, and have the new commit reviewed
     again. The file starts like this:

     ```markdown
     ---
     step: <step>
     commit: <full SHA that it reviewed>
     reviewer: <the agent and its model>
     verdict: <Conforms, Conforms with notes, or Changes requested>
     ---
     ```

     After the reviewed commit, only `gates.md`, `questions.md` and `reviews/` may
     change. You never review your own step and never edit a review. If you can't start
     another agent, ask the person to review the pull request.

   **A difference that the review calls too rare to hold the step:** fix it. If it stays,
   run `gates.py log "known difference: <when>: <old result> / <new result>"`. The last pull
   request lists these entries, and a new one needs no new review. In the cloud, the review
   comes after your session, so start each step with the review of the one before.
3. `gates.py log "finished <step>: <result>"`, `gates.py set step_state=done`, commit,
   and push. Without a new entry in the log and a new `status` of its module, the step
   can't merge. Locally, also fill the status block after the push:
   `python3 tooling/ci/status_block.py --number <number> --ledger-dir <DIR>`.
   `SDD gates` does the same about a minute later.
4. **In the cloud, end the session here.** The workflow marks the pull request
   ready, merges it after the reviews, and starts the next step.
5. **Locally:**
   1. `gh pr ready <number>`. If checks run, wait for them
      (`gh pr checks <number> --watch`) and fix what fails.
   2. If the review automation is on, it also merges. Wait until it has.
   3. Otherwise merge with `modernization.py merge --number <number>`. If no
      workflow ran at all, add `--local`: it runs the same checks here first. It
      refuses anything that isn't a step. Never merge in another way.
   4. Fetch, and go back to step 1 for the next one.

### 5. Every module is ported

In the cloud, the workflow opens the last pull request. Locally, run
`modernization.py finish --issue <N>`. It goes from the modernization branch into
the default branch and lists what no check can judge. Run it again after every later
change to the modernization branch, so that the list stays current.

If the review automation is off, `SDD gates` stays red until Copilot has reviewed it.
Tell the person to select Copilot under **Reviewers**. Handle its findings, and then
run the failed check again with `gh run rerun <run ID>`.

**To change something now,** commit it to the modernization branch, run
`modernize.py check`, push, and run `finish` again. The last pull request's checks and
reviews cover it.

Then stop. **Only a person merges it.** Tell them what to look at: known differences, what
you settled by rule, the accepted gaps, the intended differences, what wasn't ported, and
the drivers.

## Ask a person

Ask only when one of these is true. Settle everything else yourself and log it with
`gates.py log "agent decision: <choice> — <reason>"`.

- A calculation, a business rule or another result for **valid, ordinary input** is in
  doubt, for example because the old code contradicts its tests or a written rule. An
  outdated comment that affects no result doesn't count.
- A documented message, return code or file layout would change.
- A security or privacy problem of the old code would stay.
- A dependency has no equivalent in the target language, or the old code can't run here.
- The new code would behave differently, or something can't be tested or measured, and
  none of the four rules certainly applies.

**Four rules settle rare technical cases** (*Modernizations* in the constitution). If you
aren't sure that one applies, ask.

| Rule | When | The new code |
| --- | --- | --- |
| `kept-data` | The old code loses, mixes up or hides data for a technical reason: a damaged file, a failed read or write, a lock, a pipe, or a byte value that it uses as its own mark | Keeps the data apart, and reports the failure like its other errors |
| `beyond-a-field` | The code and a document disagree only about values that don't fit into their field | Does what the old code does |
| `undefined-result` | The old result depends on chance, for example on accidental memory | Has a result of its own |
| `unused-feature` | No code, document, script or test in the repository, and nothing in the issue, uses a feature of the old runtime or platform | Doesn't have it |

Record each use, so that the last pull request lists it:

- **`kept-data`:** add a case with `"decision": {"rule": "kept-data", "reason": "<why>"}`, run
  `modernize.py record --decided`, and read the result. The case doesn't count for the
  coverage of the old code. What only such a case reaches goes under `not_reached`.
- **The other rules, and what no case can show:** add `[[settled]]` to `modernization.toml`,
  with the `rule`, `where` and the `reason`. This changes nothing in the check.

**Ask once, not every time.** An answer also covers other causes of the same harm. Set each module that waits for an answer to `blocked` with
the `question`, finish the step, and go on with the next module. `modernize.py next` says
`ask` when nothing else is left. Then ask everything in one round. In a live session, you
can ask earlier and go on meanwhile: an open question in `questions.md` holds back only the
`blocked` modules and the last pull request, as long as the ledger says `awaiting=agent`.

**How:** give each question two or three options with their consequences, and recommend
one. Normally that's what the old code does today.

- **Live:** ask the person directly, all questions together. Then post the questions
  and answers as a comment on the pull request with `gh pr comment`, and say that the
  person decided (*Who decided* in `REVIEW.md`).
- **Otherwise:** write `DIR/questions.md` from
  `.specify/extensions/agentic/templates/questions-template.md` with
  `gate: modernize` and `status: open`. Run `gates.py set awaiting=human`, push, and
  end the session with how to answer: one pull request comment such as
  `@copilot Q1: B, Q2: recommended`. In a local session, it's the same without `@copilot`,
  which would start a second session on GitHub.

**Apply an answer:** change `spec.md`, set the module back to `pending` and remove its
`question`, set `status: answered` in `questions.md`, and run
`gates.py set awaiting=agent`. If a module isn't ported after all, or another one gets
its code, take it out of `modules.json`, put its old files under `not_ported` or into the
other module's `source`, and keep its name as the ledger's `step`. An accepted gap
becomes an `[[exception]]`, and an intended difference a `decision` in its case. Both
link the comment with the person's answer. Without that link, the check fails. For a case
with a `decision`, `modernize.py record --decided` stores what the new code does. Compare
that with the decision.

## Session time

Run `gates.py budget` before each new piece of work. When it exits non-zero, or a ⏱️
notice appears, log `paused after <what is done>: session time budget`, push, and end
the session. The next one starts by itself on the pull request.

## Never

- Change the old code, the harness (`.github/`, `.specify/`, `tooling/`, `REVIEW.md`),
  or another directory in `specs/`.
- Make the check pass by weakening it: a wider `[[normalize]]` rule, `ignore_files`,
  a test without an assertion, or real code listed as `tests`.
- Merge into the default branch, turn on auto-merge, or use a merge queue.
- Give people a command that you haven't run, in a description, a README or a comment.
  Run it exactly as it's written there, on a copy if it changes something.

## Completion report

End every session with the issue, the step and its pull request, the table from
`gates.py status`, the totals from the last `modernize.py check`, the decisions you
made yourself, and what a person has to do next, if anything.
