# Repository workflow for coding agents

## Start here

1. Read `docs/quickstart.md` for the current stack and local commands.
2. Read `docs/architecture.md` for the current and proposed RAG boundaries.
3. Read `docs/plan.md` and `docs/run-log.md` before choosing work.
4. Treat source code as authoritative when it differs from documentation.

## Working rules

- Keep each change narrow and reviewable; do not combine unrelated RAG stages in one change.
- For RAG work, use the approved low-level design in `docs/rag-redesign-lld.md`. Do not implement retrieval changes until the user approves that design.
- Use object-oriented design for stateful services, repositories, provider adapters, and lifecycle boundaries where it improves clarity. Keep pure transformations and ranking algorithms simple and directly testable.
- Apply design patterns only where they solve a real boundary or lifecycle problem; prefer dependency injection and small repository/provider adapters over static globals, and avoid unnecessary pattern layers.
- Use Docker for database and infrastructure services; do not assume host-installed database applications are available.
- Do not add model, provider, dependency, database, or external-service requirements without explaining the trade-offs and getting approval where required.
- Keep evaluation data and indexes isolated from application data. Report when a baseline cannot be run; do not replace it with a different algorithm and label it as the application baseline.
- Preserve pre-existing user changes, including the separate `query-smart-docs-ui` repository.
- After each completed change, update `docs/run-log.md` with the observation, decision, problem addressed, validation, and status.
- Run only the checks requested for the task. Report what each check does and does not establish.
- Do not push changes if the platform's review or authorization controls reject the push; report the block instead of trying another route.
