# Agentic Engineering Constitution

This constitution governs every feature built in this repository, whether a
person or an agent writes the code. `/speckit-plan` checks plans against it.
`/speckit-analyze` reports any conflict with it as CRITICAL. Projects created
from this template should keep principles I–VI and fill in the technology
section with `/speckit-constitution`.

The section *Modernizations* contains the only exceptions to these principles.

## Core Principles

### I. Specification Before Code

Every behavior change traces back to a GitHub issue and a specification in
`specs/<NNN>-<slug>/`. Here `NNN` is the zero-padded issue number.
Specifications describe **what** and **why**; plans describe **how**. Code
that implements behavior missing from the spec is a defect, even if it works.
Changes that don't alter behavior (documentation, CI, dependency bumps, and
tooling) can skip the spec only with the `sdd:exempt` label and a reason in
the pull request.

### II. Humans Own Intent and Decisions

People decide what gets built and whether it ships. Agents propose; people
answer. In particular:

- A person answers every question in the first clarify round. A person also
  decides every CRITICAL and HIGH analyze finding, and how to deliver a plan
  that is too large for one review.
- After the first round, an agent may settle a remaining clarify question or
  fix any other LOW or MEDIUM finding with its own recommendation. It records
  each one as an agent decision. It asks a person instead when:
  - the choice would change the agreed scope or outcome, contradict a person's
    answer, or weaken security or privacy;
  - it has no recommendation it can defend; or
  - a finding comes back after its fix.
- Apart from these agent decisions, agents never answer their own questions.
  They never treat silence as consent.
- An answer or approval counts as a person's when that person's account with
  write access posted it, also when an agent chose or posted it under that
  person's instruction. `REVIEW.md` (*Who decided*) has the full rule.
- The clarify loop repeats until a fresh scan finds no remaining questions.
  The analyze loop repeats until a pass finds no unresolved findings.
  CRITICAL and HIGH findings are fixed, never accepted. Only a person accepts
  a LOW or MEDIUM risk, with a reason.
- Implementation starts only after explicit human approval, recorded in
  `gates.md`. The approval request lists every agent decision. Approving
  confirms them, and the person can overturn any of them instead. A human
  merges every pull request.
- An idea assessment's verdict (`go`, `kill`, or parked) takes effect only
  after a person accepts it, as recorded in the assessment's `gates.md`.
  Agents never open feature work from an unaccepted verdict.

### III. Test-First, Verifiable Acceptance (NON-NEGOTIABLE)

Every functional requirement has acceptance criteria that can be tested.
Tests that encode those criteria are written before or with the
implementation and must fail without it. A feature is done only when
`/speckit-converge` reports `Converged`, all tasks are checked, and CI is
green.

### IV. One Issue, One Feature, One Branch, One Pull Request

Work is isolated so many people and agents can build features in parallel
without collisions:

- A feature's artifacts live only in its own `specs/<NNN>-<slug>/` directory.
  Never edit another feature's directory.
- An idea assessment's artifacts live only in its own
  `.specify/assessments/<NNN>-<slug>/` directory, the one per-issue directory
  inside `.specify/`. Assessment pull requests carry evidence only: no code
  and no feature specs.
- Feature numbers come from issue numbers (or timestamps), never from
  sequential counters.
- Changes to shared assets (this constitution, the rest of `.specify/`,
  `tooling/`, `.github/`) go through their own pull requests, not as side
  effects of a feature or an assessment.
- Large features are split into sub-issues that merge independently.

### V. Separation of Duties

The agent that implements a change never reviews it. Every pull request gets:

- **Copilot code review**, for code quality, bugs, and security.
- **The spec-conformance reviewer**, a separate agent that checks the change
  against `spec.md`, `plan.md`, `tasks.md`, and this constitution.
- **Deterministic CI checks**, including the `SDD gates` check, which reads
  `gates.md`.

Reviewer findings are fixed, or a human explicitly dismisses them with a
reason.

One exception: after its second batch of fixes, review triage may record an
agent reviewer's finding as a follow-up. The pull request must list that
finding, so the person who merges sees it. The exception never covers a
person's comment, or a finding that reports a wrong result (including a wrong
merge or review decision), a security hole, or a broken main flow.

### VI. Secure by Default

Never commit secrets. Use Agents secrets and variables for agent sessions
and Actions secrets for workflows. Use least-privilege tokens and
permissions. Dependencies are pinned to released versions, and GitHub Actions
are pinned to full commit SHAs. Both are updated only through reviewed pull
requests, such as the ones Dependabot opens. Code that handles untrusted input
gets tests for invalid and hostile input.

### VII. Simplicity and Traceability

Choose the simplest design that meets the spec. Record each rejected
alternative in `plan.md` together with the reason it was rejected. Commits use
Conventional Commit messages that end with `Refs #<issue>`, so the history
maps code to intent.

The final line of a managed SDD pull request body must be `Refs #<issue>`.
On an SDD squash commit that lands on the default branch, only GitHub-generated
co-author attribution and its separator may follow that line.

## Modernizations

A modernization moves an existing application to another language or stack and
keeps what it does. The old code already decides how the new code behaves, so
a person doesn't have to decide it again. That justifies the exceptions below,
and only those. Everything else in this constitution applies to a
modernization, too.

### What counts as a modernization

All of this must be true. `SDD gates` checks it with the default branch's
scripts, never with those of the pull request:

- A person with write access opened the issue with the *Modernization* form. It
  names the old code and the target language.
- The work is on the branch `modernization/<NNN>-<slug>` of that issue, or in a
  pull request into that branch.
- It changes neither the old code nor the shared assets listed under *One
  Issue, One Feature, One Branch, One Pull Request*.

A label, a ledger entry, or the text of a pull request never makes a change a
modernization. Work that doesn't meet all three points follows the principles
without exception.

### What is different

- **No fixed questions and no approval before the implementation** (*Humans
  Own Intent and Decisions*). Agents settle choices themselves and record them.
  They must ask a person, and never answer for one, when:
  - a calculation, a business rule or another result for valid, ordinary input is
    in doubt, for example because the old code contradicts its tests or a written
    rule;
  - a documented message, return code or file layout would change;
  - a security or privacy problem of the old code would stay;
  - a dependency has no equivalent in the target language, or the old code can't
    run in the build environment; or
  - the new code would behave differently, or behavior can't be tested or measured,
    and none of the four rules below certainly applies.

  An outdated comment that affects no result is no reason to ask. The agent
  normally recommends what the old code does today. An answer also covers other
  causes of the same harm.
- **Four rules instead of a question.** They settle what happens outside of valid,
  ordinary use. An agent records the rule and the reason for each use, and asks if
  it isn't sure that the rule applies:
  1. **Kept data.** The old program loses, mixes up or hides data for a technical
     reason: a damaged file, a failed read or write, a lock, a pipe, or a byte value
     that it uses as its own mark. The new program keeps the data apart and reports
     the failure like its other errors.
  2. **Beyond a field.** The code and a document disagree only about values, also
     calculated ones, that don't fit into their field. The new program does what the
     old one does.
  3. **Undefined result.** The old result depends on chance, for example on
     accidental memory. The new program has a result of its own.
  4. **Unused feature.** No code, document, script or test in the repository uses a
     feature of the old runtime or platform. It isn't part of the application.
- **One pull request per module.** A modernization has one issue, one
  directory, and one modernization branch. Each finished module goes into that
  branch with its own pull request and merges there automatically once its
  checks and reviews have passed.
- **A different proof** (*Test-First, Verifiable Acceptance*). A module is
  done when the same test cases give the same results with the old and the new
  code, except where a person or one of the four rules decided otherwise, and the
  tests run 100% of the new code's lines and branches. This replaces `Converged`.
  What a tool can't measure or compare never counts as passed: only a person can
  accept such a gap, and the record links to that decision.
- **Reviews of a module** (*Separation of Duties*). An agent that didn't write
  the module reviews it before it merges. If the repository's review
  automation is off, that one review is enough for a module.

### What stays the same

- **A person merges the result into the default branch,** in one pull request
  that gets every review and check that *Separation of Duties* requires.
  Agents never merge into the default branch, turn on auto-merge for it, or
  add a pull request to its queue.
- That pull request lists every accepted gap, every intended difference, every
  use of the four rules with its reason, and everything in the old code that
  wasn't ported or wasn't reached by a test. The person who merges can overrule
  each of them.
- The exceptions end with that merge. Later changes to the new code are
  features and follow every principle.

## Technology Constraints

This repository is a process template and doesn't prescribe a technology
stack. Until a project amends this section, each `plan.md` must:

- State the language, framework, storage, and hosting choices, and justify
  them against the issue's *Technical direction* and *Constraints*.
- Name the test framework, the linter or formatter, and the commands that CI
  runs.
- Prefer technologies that run in GitHub-hosted Linux runners and Copilot
  cloud agent sessions without extra setup.

## Development Workflow and Quality Gates

The end-to-end cycle is documented in [`docs/process.md`](../../docs/process.md):

0. Optional: assess an uncertain idea first (**Idea assessment** form,
   `/speckit-agentic-assess`, see [`docs/assessment.md`](../../docs/assessment.md)).
   An accepted `go` opens the feature request for step 1.
1. Open an issue with the **Feature request (SDD)** form.
2. Run `/speckit-specify` (issue-linked identity).
3. Run the clarify loop until clean.
4. Run plan and tasks.
5. Run the interactive analyze loop until clean, then get approval.
6. Implement.
7. Run the converge loop until `Converged`.
8. Mark the pull request ready; Copilot code review and the spec-conformance
   reviewer review it; a human merges.

A modernization starts with the **Modernization** form instead and follows
`docs/modernization.md`. Its last step is step 8.

Gate state lives in `specs/<feature>/gates.md`. The `SDD gates` check blocks
merges until every gate has passed.

## Governance

This constitution takes precedence over other practices in this repository.
To amend it:

1. Open a dedicated pull request that runs `/speckit-constitution` and carries
   the `constitution` label.
2. Explain the change and how it affects features in progress.
3. Bump the version: MAJOR when you remove or redefine a principle, MINOR when
   you add a principle or section, and PATCH for clarifications.

Reviewers check every pull request for compliance. Any complexity that goes
against Principle VII must be justified in `plan.md`.

**Version**: 5.0.0 | **Ratified**: 2026-12-03 | **Last Amended**: 2027-01-01
