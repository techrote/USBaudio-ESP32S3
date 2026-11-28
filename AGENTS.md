# Development instructions

Owner direction (2026-11-28): **Build a population of working implementations, not a platform that dictates their shape.**

Read [experimental lanes](docs/EXPERIMENTAL-LANES.md), [specimen delivery contract](docs/SPECIMEN-CONTRACT.md) and [research corpus](docs/rag/README.md) before implementation. The research dossier is evidence and candidate designs, not a prescribed common architecture.

- Explore independently buildable, useful alternatives. Duplication, deliberate incompatibility, independent USB descriptors, engines, SDKs, numerical representations, memory and timing policies are permitted and often desirable. Do not require a shared runtime, DSP graph, patch format, protocol, host tool or common firmware base.
- Native PC/DAW-only peripherals must be allowed to omit all radio, CYD, FM-1, cluster and companion support. Keep their endpoints, CPU, RAM and timing budgets available for their purpose. Hybrid and embedded lanes are optional, independent research paths.
- Work on an issue-scoped specimen (or a tightly controlled matched pair) in an isolated directory/branch. Read current main and open issues/PRs, declare the candidate and comparison question; do not collide with another active implementation. Parallel work is encouraged across distinct candidates. A new specimen need not wait for an unrelated baseline.
- Deliver substantive code, build instructions, actual runnable behavior and reproducible tests/artifacts, not just planning or wrappers around stubs. Build and execute what the environment permits. Report failures and NOT-RUN explicitly; never relabel host execution, CI or simulation as physical success.
- Shared evidence, test-vector conventions, optional comparison tools and opt-in adapters are encouraged. Do not impose compatibility or refactor unrelated specimens to fit a new abstraction. Retain earlier alternatives and negative results. Propose any later consolidation separately with measured tradeoffs and owner approval.
- Use pinned dependencies, exact source identities and provenance; review upstream rights before copying code. Reference repositories are read-only absent separate authorization. Do not automatically flash, alter eFuses, install drivers, change physical wiring or merge experiments. Provide rollback and manual owner evaluation paths.
- Submit implementation PRs as Draft/HOLD with independently buildable artifacts, a specimen record, tests and a clear physical evaluation plan. An issue is not physical qualification; a build is not proof of audio continuity. Curate candidates rather than force-merge them.
- No automatic purchases, paid runners or new recurring schedules without owner authorization. Do not modify adjacent projects under this charter.
