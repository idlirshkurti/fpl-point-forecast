# Historical FPL data source

## Primary source

- Dataset: [Vaastav/Fantasy-Premier-League](https://github.com/vaastav/Fantasy-Premier-League)
- Author/maintainer: Vaastav Anand
- Repository branch: `master`
- Coverage currently published: 2016-17 through 2026-27 (the latest season is in progress).
- Access: public GitHub repository; no API key is required.
- Acquisition: GitHub commit/tree API for discovery and raw.githubusercontent.com for CSV content.

The repository README describes these files:

| File | Meaning | Importer treatment |
| --- | --- | --- |
| `cleaned_players.csv` | Season-level player summary | Required |
| `gws/gwN.csv` | Player records for a single gameweek; includes `element`, `fixture` and `total_points` | Required; downloaded individually |
| `fixtures.csv` | Season fixture metadata | Optional where published |
| `teams.csv` | Season team reference data | Optional where published |
| `gws/merged_gw.csv` | Combined copy of gameweek rows | Not downloaded; redundant with individual gameweek files |
| `players/*/gw.csv` | Per-player copy of gameweek history | Not downloaded; redundant with gameweek files |

## Coverage observations

The source currently publishes 2016-17 through 2026-27. At the source snapshot inspected for this implementation, the seasons had the following shape:

- 2016-17 and 2017-18: 38 gameweek files each; no separate fixtures or teams CSV.
- 2018-19: 38 gameweek files and fixtures CSV; no teams CSV.
- 2019-20: 47 gameweek files (the extended season) plus fixtures and teams CSVs.
- 2020-21 through 2025-26: 38 gameweek files each, plus fixtures and teams CSVs.
- 2026-27: 10 published gameweek files at the inspected snapshot; partial/in-progress season.

This is a point-in-time inventory, not a guarantee of future source coverage. Use `fpl-forecast historical list-seasons` to inspect the live repository before importing. Do not treat a partial current season as a completed training season.

## Update cadence and limitations

The source README states that weekly updates stopped after 2024-25; subsequent seasons are intended to receive three major updates: at the start of the season, after the January transfer window and at season end. This is suitable for reproducible historical snapshots, but not a real-time feed.

The README also flags `xP` as potentially post-match: it comes from FPL's `ep_this` field and the collection can occur after a gameweek ends. It may therefore contain lookahead information. Preserve it in raw data, but do not use it as an unshifted feature for predicting that same gameweek.

## Licensing and attribution

The upstream repository's LICENSE contains an MIT grant for the repository's software, followed by a notice that the data belongs to Fantasy Premier League and Understat and is not owned by the maintainer. Do not assume the dataset itself is MIT-licensed. Attribute the source and verify the underlying provider terms before redistribution or commercial use.

Suggested citation:

> Vaastav Anand, Fantasy Premier League historical dataset, https://github.com/vaastav/Fantasy-Premier-League (accessed on the date recorded in each local manifest).

## Local layout

Each import is pinned to the upstream commit and stored without transformation:

```text
data/raw/historical/
└── vaastav-fpl/
    └── 2023-24/
        └── <upstream-commit-sha>/
            ├── cleaned_players.csv
            ├── fixtures.csv
            ├── teams.csv
            ├── gws/
            │   ├── gw1.csv
            │   └── ...
            └── manifest.json
```

Not every optional file exists in every season. The manifest lists exactly what was available and acquired.
