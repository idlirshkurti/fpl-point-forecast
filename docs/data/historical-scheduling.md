# Historical fixture and gameweek semantics

This document defines how the imported Vaastav snapshot is interpreted for forecasting.

## Grain and identifiers

- The historical fact table remains one row per season-scoped player and fixture.
- A double gameweek therefore has multiple player-fixture facts for the same player and gameweek.
- `historical_player_gameweek_stats` is a read-only aggregation view. It sums additive match statistics and exposes `fixture_count`; it does not replace the fixture facts.
- The view deliberately contains only observed player-gameweek facts. It does not manufacture rows for blank gameweeks.

## Resolving a fixture's actual gameweek

For each player row in `gws/gwN.csv`:

1. `fixtures.csv:event`, when non-null, is the authoritative actual FPL event for that fixture.
2. A non-null row `round` must agree with the fixture event and with the gameweek encoded by the source file name.
3. When fixture metadata or its event is unavailable, use row `round`; when that is also unavailable, use the `gwN.csv` file number.
4. If any two available non-null values disagree, ingestion fails with a data-quality error. It must not silently pick one.
5. A fixture present in `fixtures.csv` with a null event is retained as an unassigned fixture. It has no player performance fact until an actual performance row is published.

This is a point-in-time interpretation of the acquired source snapshot. It does not reconstruct every historical intermediate schedule revision; doing that would require timestamped snapshots of fixture metadata.

## Blank gameweeks

A header-only `gws/gwN.csv` still registers the gameweek dimension. It creates no fixture or player-stat rows.

The later training dataset (#7) creates the player × prediction-gameweek grid using the eligible player universe and deadline. Where a player has no fixture in the target gameweek, the training target is zero points and fixture count is zero. This is a player-gameweek target, not a synthetic fixture.

## Aggregation

The `historical_player_gameweek_stats` view sums additive fields such as points, minutes, goals, assists, bonus and expected-goal metrics. SQL `SUM` is used without coercing nulls to zero: if every fixture value for a metric is unknown, the aggregate remains null. A measured zero remains zero.

Fields that are not additive across fixtures (for example player price, selected ownership and home/away status) are not included in the sum view. They require a separate as-of or gameweek-level rule when feature engineering is implemented.
