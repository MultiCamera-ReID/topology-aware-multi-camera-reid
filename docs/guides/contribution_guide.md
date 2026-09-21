# Contribution Guide

## Branches and pull requests

Create a focused branch from `main` for each feature, fix, experiment, or documentation change. Use lowercase hyphenated names such as `feature/person-detection` or `docs/dataset-protocol`.

Open a pull request for every meaningful change. Include the motivation, scope, validation performed, and any documentation or configuration impact.

## Boundaries

- Keep reusable application logic under `app/`.
- Keep repeatable commands under `scripts/`.
- Keep exploratory work in `notebooks/` and move reusable logic into `app/`.
- Use reviewed Alembic migrations for database schema changes.
- Do not commit secrets, private data, model weights, generated outputs, or local environments.

## Review checklist

- The change stays within the approved V1 scope.
- Tests or focused validation are included.
- Configuration changes use templates and environment variables safely.
- Documentation is updated when an interface or workflow changes.
- `pytest`, `ruff check .`, and `black --check .` pass when applicable.

See [GIT_GITHUB_WORKFLOW.md](GIT_GITHUB_WORKFLOW.md) for the full team workflow.
