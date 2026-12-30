# Historical training dataset

## Purpose and grain

`fpl-forecast historical build-dataset` creates a reproducible player-season-gameweek table in DuckDB: `historical_training_dataset`. Each row represents one player prediction for one historical gameweek. The target is the player's total FPL points across that gameweek's fixtures. Fixture-grain source facts remain unchanged.

## Point-in-time rules

The Vaastav historical dataset does not contain historical FPL deadline timestamps or timestamped snapshots of the player pool, prices, availability, or schedule revisions. The current source therefore cannot reproduce the exact information set available to managers at every historical deadline.

Every row stores `cutoff_is_estimated = true` and `cutoff_method = earliest_fixture_kickoff_minus_90m_proxy`. The estimated cutoff is 90 minutes before the earliest kickoff assigned to that actual gameweek.

A past match contributes to features only when its fixture is marked finished, its kickoff plus a conservative 150-minute result-availability buffer is at or before the estimated cutoff, and its actual FPL gameweek is earlier than the prediction gameweek. This prevents a postponed match assigned to an earlier gameweek but played after the prediction cutoff from leaking into features.

The source does not provide timestamped historical roster snapshots. The player universe is restricted to players with at least one eligible prior player-fixture record. A player making their first recorded appearance in the target gameweek is intentionally excluded from that game's training rows rather than using target-week participation to infer pre-deadline eligibility. This is conservative but does not represent every registered player.

## Features included

All features are calculated from eligible prior completed fixtures only:

- Last observed gameweek points and minutes.
- Points and minutes averages over the last 3 and 5 observed gameweeks.
- Goals, assists, clean sheets, bonus, expected goals and expected assists over the last 5 observed gameweeks.
- Season-to-date points and minutes averages per observed gameweek.
- Last known team, opponent and home/away status.

Rolling windows count observed player gameweeks, not fixtures, so double gameweeks do not receive extra weight in the averages. Additive statistics are summed across fixtures within a gameweek before rolling calculations. Unknown values remain null; measured zeroes remain zero.

## Targets, double gameweeks and blanks

Only target gameweeks whose imported fixtures all have `finished = true` and a kickoff timestamp are included.

- Double-gameweek target points are summed across all player-fixture rows in the target gameweek. `target_fixture_count` records the number of target fixtures with a player fact.
- A player with eligible prior history but no target-gameweek player fact receives `target_points = 0` and `target_fixture_count = 0`.
- Players first observed in the target gameweek are excluded because target participation cannot define the pre-deadline player universe.

`target_fixture_count` is target-side metadata and must not be used as a model feature.

## Excluded fields and limitations

The current historical source does not provide point-in-time player prices, injury/availability status, official historical deadlines, historical fixture difficulty ratings, or schedule-revision timestamps. These are not fabricated or backfilled into the dataset.

The source's `xP`, `selected`, `transfers_*` and `value` fields are excluded because their collection timing is not sufficiently reliable for a pre-deadline feature. The final historical fixture schedule is not used as a target-week feature because it may include schedule changes that were not known at the estimated cutoff.

Exact historical backtesting and a broader feature set require timestamped FPL API snapshots and an authoritative historical deadline/schedule source.

## Chronological splits

Distinct (season, prediction gameweek) groups are ordered by season start year and gameweek. The earliest approximately 70% of groups are assigned to train, the next approximately 15% to validation, and the latest groups to test. All players from the same prediction gameweek remain in the same split. No random row split is used.

At least three eligible prediction gameweeks are required. Split assignment is deterministic for a fixed imported source set.

## Build and inspect

Import and load historical seasons first, then run:

```bash
uv run fpl-forecast historical build-dataset --db-path data/fpl.duckdb
```

The command rebuilds the table idempotently and reports row counts by season and split. Inspect it with DuckDB:

```sql
SELECT split, COUNT(*) AS rows,
       COUNT(DISTINCT season || '-' || prediction_gameweek_id) AS prediction_gameweeks
FROM historical_training_dataset
GROUP BY split
ORDER BY CASE split WHEN 'train' THEN 1 WHEN 'validation' THEN 2 ELSE 3 END;
```

The dataset stores source commit identifiers and a version label so a built dataset can be traced to its imported source snapshots.
