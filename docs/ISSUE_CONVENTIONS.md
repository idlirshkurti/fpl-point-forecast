# Issue and workstream conventions

This repository is a monorepo. GitHub issues and pull requests should be easy to classify by the application or shared capability they affect. Use the title prefixes below consistently; do not infer ownership from issue numbers.

## Required issue title prefixes

| Prefix | Scope | Typical examples |
| --- | --- | --- |
| `[FCST]` | Forecasting application and model lifecycle | features, training datasets, baselines, Chronos, model evaluation, predictions |
| `[DATA]` | Shared FPL data foundation used by multiple apps | ingestion, source adapters, schemas, repositories, shared data services |
| `[AGENT]` | Conversational assistant | LangGraph workflows, tools, memory, chat interface |
| `[OPS]` | Cross-cutting engineering and operations | deployment, CI/CD, observability, secrets, infrastructure |
| `[DOCS]` | Repository-wide documentation and conventions | architecture docs, developer guides, issue taxonomy |

Use the narrowest prefix that describes the primary deliverable. For example, a forecasting-only feature pipeline belongs under `[FCST]`; a reusable ingestion change consumed by both the forecast app and agent belongs under `[DATA]`. If an issue spans multiple areas, choose the area that owns the deliverable and mention the other affected areas in the body.

## Labels

Where repository labels are available, apply a matching area label (for example `area:forecasting`, `area:data`, `area:agent`, `area:ops`, or `area:docs`). The title prefix remains the canonical classification and must still be used if labels are unavailable.

Use additional labels such as `bug`, `enhancement`, or `documentation` for issue type where appropriate. Avoid creating many overlapping labels.

## Issue body structure

Issues should normally include:

1. **Goal** — the outcome and why it is needed.
2. **Scope** — concrete work included, and important exclusions.
3. **Dependencies** — prerequisite issue numbers or explicit “None”.
4. **Acceptance criteria** — observable, testable completion conditions.
5. **Validation** — tests, backtests, checks or manual verification expected.

Link the relevant architecture/plan document and related issues. Split work when it cannot be reviewed or validated as one coherent deliverable. Do not create duplicate issues for work already completed.

## Branch and pull request naming

Use the same short area prefix in branch names:

- `fcst/<short-description>`
- `data/<short-description>`
- `agent/<short-description>`
- `ops/<short-description>`
- `docs/<short-description>`

PR titles should use the same bracketed prefix as their issue, for example `[FCST] Add Chronos-3 zero-shot forecasting`. Reference the issue with `Closes #<number>` when the PR fully completes it.

## Monorepo ownership map

- `apps/forecast/` — forecasting application, models, feature preparation, backtesting and prediction workflows.
- `apps/agent/` — conversational FPL assistant and agent-specific interfaces.
- `packages/fpl-data/` — reusable source acquisition, ingestion, storage adapters, schemas and repositories.
- Root tooling, CI and deployment — usually `[OPS]`.
- Cross-cutting documentation — `[DOCS]`.

When a change crosses package boundaries, keep shared reusable logic in the appropriate package and have applications consume it rather than duplicating it.
