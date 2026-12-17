# Development and requirements workflow

The root `AGENTS.md` is the enforceable repository instruction file. `harness/status.md` records current authorization. `PLANS.md` is a roadmap, not permission to implement. Phases 0–7 have met the local criteria and exact-delivery-commit three-system hosted gates for their separately approved scopes, as recorded in `harness/status.md` and `harness/decision-log.md`. The latest published Phase 7 documentation commit `a661d091ed7977791f6371860727c2e4e4971fd1` passed [run `49884664739`](https://github.com/NorbertSzala/LoanSim/actions/runs/49884664739). The six other §36 candidates and automatic external providers remain deferred; a later local change has no hosted evidence until its own exact published SHA passes the gate.

## Start a session

Read root and applicable nested instructions, status, approved decisions, the relevant phase description, and Git status. Identify pre-existing uncommitted work. Read only domain documents needed for the requested task. If the phase or scope is unclear, ask before affecting that path.

For an independent audit of a previous phase or agent delivery, read the owner-provided local `../VERIFY_PROGRESS_PROMPT.md` after the root instructions if it exists. The owner keeps this optional checklist Git-ignored; a fresh checkout may not contain it. Treat it as review guidance, not as permission to implement changes or perform Git operations.

## Receive requirements in batches

1. Record each new owner message with date and source in `requirements-traceability.md` or a linked, owner-approved addendum. Do not silently rewrite `source-requirements.md`.
2. Classify each item as an explicitly approved decision, source-level requirement, proposal, or open question. Link the target module, phase, acceptance evidence, and planned verification.
3. Identify conflicts with earlier requirements or phase boundaries and present alternatives with consequences. Do not infer approval from a draft.
4. Update `PLANS.md` and `harness/status.md` only after the owner authorizes a scope change. Record the decision in `harness/decision-log.md`.

## Make and verify changes

Present a plan and file list before editing. Make coherent, reviewable changes. Run targeted checks after each change group; investigate failures and re-run. Before reporting completion, run all applicable checks, inspect outputs, verify preservation of owner files, inspect read-only Git status, and record exact results in `harness/build-log.md`. Current checks include the applicable startup, core, analysis, persistence, CSV/provider, GUI, reporting, lint, type, lockfile, and package-build checks.

## Finish a phase

Report actual deliverables, checks, limitations, unresolved decisions, and Git status in Polish, then stop. No phase advances automatically. Stage only exact inspected files when the owner explicitly authorizes `git add`; commit only when explicitly ordered after staged-diff review and fresh checks; push only with separate explicit authorization. Branching, merging, tagging, and PR actions also require explicit authorization. Neither a skill nor a subagent may change these requirements or automate commits or pushes.
