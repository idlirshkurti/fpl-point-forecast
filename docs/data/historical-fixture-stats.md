# Historical player-fixture statistics

## Canonical grain

The canonical fact table is `historical_player_fixture_stats`. Its primary key is:

```text
(season_player_key, season_fixture_key)
```

A player can therefore have multiple rows in one gameweek when they play multiple
fixtures. Do not aggregate this table to player-gameweek grain during ingestion.
For example, a double gameweek produces two rows for the same player and two
different fixture keys.

The loader reads one commit-pinned snapshot directory produced by
`fpl-forecast historical import`. The directory must contain `manifest.json`.
Every CSV is SHA-256 verified against that manifest before parsing.

## Source mapping

| Vaastav gameweek column | Canonical field |
| --- | --- |
| `element` | `source_player_id`, joined to `season_player_key` |
| `fixture` | `source_fixture_id`, `season_fixture_key` |
| `round` | `source_gameweek_id`, `season_gameweek_key` |
| `team` | `source_team_name`, `season_team_key` |
| `opponent_team` | `source_opponent_team_id` |
| `was_home` | `was_home` |
| `total_points` | target `total_points` |

If `round` is blank, the loader falls back to `fixtures.csv.event` for the
fixture. If neither is available, the record is rejected rather than assigned to a
guessed gameweek. Team names are matched to `teams.csv` when available. For older
snapshots without a team reference, a season-scoped name key is used and
`source_team_id` remains NULL; no cross-season identity is inferred.

The loader also populates the season-scoped player, team, gameweek and fixture
dimension tables. Fixture metadata is taken from `fixtures.csv` when available.
The original team name and opponent source ID remain on each fact row.

## Measures and null semantics

The table includes FPL target points and commonly useful performance fields:
minutes, goals, assists, clean sheets, bonus, BPS, cards, saves, penalties,
own goals, goals conceded, price/value, starts, transfers, tackles, recoveries,
defensive contribution and expected-goal/ICT fields when supplied by the source.

Blank CSV cells become SQL `NULL`; a literal `0` remains numeric zero. A missing
column in an older season also becomes `NULL` for that measure. `total_points`
is required and cannot be blank. The original source row is retained as JSON in
`source_record_json`, while the immutable CSV remains the byte-for-byte source of
truth.

The source `xP` field is stored as `xP` for auditability, not declared safe as a
pre-match feature. The upstream dataset warns that it may reflect post-match
`ep_this`; exclude it or shift it before using it for same-gameweek prediction.

## Provenance and duplicate policy

Each fact row stores:
- `source_commit`: upstream Vaastav repository commit;
- `source_file` and 1-based `source_row_number`;
- `source_sha256`: checksum of the exact CSV file;
- `source_record_json`: original parsed row, preserving unmodeled source columns.

The loader rejects duplicate `(season_player_key, season_fixture_key)` records
within a snapshot and reports both source locations. On re-import, an identical
record from the same file hash is skipped. A different record or source hash for an
existing key fails rather than silently overwriting historical facts. The load runs
inside a DuckDB transaction.

## Loading

First acquire the raw season snapshot:

```bash
uv run fpl-forecast historical import --season 2023-24
```

Then load the exact commit-pinned snapshot directory (replace the SHA with the
directory created by the import command):

```bash
uv run fpl-forecast historical load-stats \
  --season 2023-24 \
  --snapshot-dir data/raw/historical/vaastav-fpl/2023-24/<upstream-commit-sha> \
  --db-path data/fpl.duckdb
```

The loader does not download data or modify the raw snapshot. It loads only the
season explicitly selected by the user.
