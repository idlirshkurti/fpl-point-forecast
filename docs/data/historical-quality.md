# Historical data quality checks

## Purpose

Run deterministic validation after loading a commit-pinned Vaastav season snapshot and before building training features. The validator is read-only: it does not repair source files or mutate normalized records.

## Command

\`\`\`bash
uv run fpl-forecast historical validate \\
  --season 2023-24 \\
  --snapshot-dir data/raw/historical/vaastav-fpl/2023-24/<upstream-commit-sha> \\
  --db-path data/fpl.duckdb
\`\`\`

The snapshot directory must be the exact acquisition directory containing \`manifest.json\`.

## Blocking errors

- Missing or unreadable manifest, season mismatch, unsafe paths, missing source files or SHA-256 mismatches.
- Missing normalized historical tables, required columns or expected column types.
- Duplicate season-scoped keys.
- Player-fixture facts whose player, fixture, gameweek or non-null team key cannot be resolved within the same season.
- Fixture metadata whose assigned gameweek conflicts with the player-fixture fact.
- Missing required target points, non-positive source IDs/gameweeks, negative or implausible minutes, negative count statistics, or negative expected-goal metrics.
- Per-file source CSV row counts that differ from imported player-fixture fact counts, including unexpected imported source files.

The loader itself rejects malformed CSVs, invalid required values and duplicate player-fixture keys before they reach the database. The validator independently checks the persisted result.

## Warnings and missingness

The report includes missing and total counts plus percentages for every imported statistic field. Optional metrics are often absent in older seasons or only introduced in later seasons; their nulls are therefore descriptive and do not fail validation. A field with more than 50% missing values receives a warning so downstream feature selection can account for its coverage.

A measured zero remains a valid value and is not treated as missing. \`total_points\` is required and is always a blocking check when null.

## Row-count reconciliation

Each manifest-listed \`gws/gwN.csv\` is re-hashed before counting its logical CSV records. The validator compares the count with database facts for that exact \`source_file\`, not only a season-wide total. This catches missing imports, accidental omissions and rows from a different snapshot. The loader currently rejects invalid records rather than silently dropping them, so an imported/source count difference is a blocking error.

## Exit status and report

The CLI prints season-level table counts, source/imported fact totals, errors, warnings and a concise missingness summary. It exits with code 0 when no blocking errors are found and code 1 otherwise. The Python API \`fpl_data.validate_historical_dataset(...)\` returns a structured dictionary for CI, notebooks or later service integration.

The checks are deliberately conservative: they verify structural integrity and broad plausibility without encoding assumptions that would incorrectly reject valid historical seasons. New source-specific rules should be added with fixtures and documented severity.
