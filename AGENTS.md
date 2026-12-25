# Working on IL LABS Quality Engine

> On `feature/coverage-preserving-probes`, read [CODEX_START.md](CODEX_START.md) for the V2 work order and [the frozen design](docs/QE_V2_FINAL.md) for acceptance. Preserve all general safety and regression rules below.

This public repository contains the reusable checker and synthetic examples. Keep customer data, local reports, service credentials and external project source out of the repository. Keep adapters for private applications in their own workspaces.

1. Check the current branch and head, then read HANDOFF.md, STATUS.md, docs/CONTRACT.md and the affected code. Preserve requirement IDs and existing evidence.
2. Keep the runtime usable offline on Python 3.11+ with the standard library. Do not auto-run arbitrary commands from JSON or configure production integrations.
3. Make changes on an isolated branch. Keep new functionality covered by passing and failing examples. Record the tested revision and limitations. A self-check is not an independent review.
4. Run `python -m compileall -q quality_engine examples tests`, `python -m unittest discover -v` and `python -m quality_engine demo`. Check the three SQLite commands in README.md when changing jobs, evidence or scoring.
5. Keep raw case failures, missing measurements and release approval distinct. Never count generated variants as distinct requirements or enable deployment on a local PASS.
6. A change to the plan, oracle or case identity requires fresh observations. Maintain compatibility notes for schema changes. Preserve the original observations outside the public tree.

## Persistent development

On feature/autonomous-quality-engine, read [START_HERE.md](START_HERE.md) and follow the linked design, evaluation contract and resume queue. Keep private adapters and evaluation records outside this repository.
