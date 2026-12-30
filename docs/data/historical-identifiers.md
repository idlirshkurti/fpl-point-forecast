# Historical FPL identifiers

This document defines the normalized keys produced from the Vaastav historical CSV
source. The raw files and their commit-pinned manifests remain the source of truth;
normalization adds join-safe keys without replacing upstream values.

## Key semantics

| Entity | Internal key | Source identifier | Scope |
| --- | --- | --- | --- |
| Player | `player:{season}:{source_player_id}` | `cleaned_players.id` (or gameweek `element`) | One source player record within one season |
| Team | `team:{season}:{source_team_id}` | `teams.id` / player `team` | One source team record within one season |
| Gameweek | `gameweek:{season}:{source_gameweek_id}` | FPL event/round number | One gameweek within one season |

The season is always part of the key. A source ID such as `17` in two seasons
therefore produces two different player keys. The same rule applies to teams and
gameweeks. The normalized key is deterministic and does not imply continuity of a
real-world person or club across seasons.

Player records retain their original source ID, first/second/web names, season and
season-scoped team key. Team records retain the original source ID, full name and
short name. Gameweek records retain the original event number and source label.

## Cross-season identity

Do not join players across seasons using source IDs, names, web names or fuzzy
similarity. Player names are normalized conservatively (Unicode NFKC, case-folding
and whitespace collapse) for search/review only; the normalized name is not an
identity key. The same applies to team names.

A cross-season person or club identity must be represented by an explicit
`HistoricalIdentityMapping` with:
- entity type (`player` or `team`);
- season-scoped source key;
- canonical key only when confirmed;
- mapping status (`confirmed` or `unresolved`);
- evidence explaining the decision and optional reviewer.

An unresolved mapping has no canonical key. This is intentional: downstream joins
must preserve the season-scoped record and surface the unresolved identity rather
than silently dropping it or guessing. A confirmed mapping requires a canonical
key and evidence. The library does not automatically infer cross-season mappings.

## Transfers, renamed entities and collisions

A player's season-scoped key does not change when their team assignment changes
within a season; the season team key is stored separately. A transfer is therefore
not mistaken for a new player identity within that season. The source team's
season-scoped key changes when the source team ID or season changes. Renamed
players/teams remain traceable through the retained source names and can only be
linked across seasons through a reviewed mapping.

If the upstream reuses an integer ID in a later season, the season prefix prevents
a collision. Missing or non-positive source IDs and invalid season labels raise
`HistoricalIdentityError`; they are not replaced with guessed identifiers.

## Implementation

Use `fpl_data.normalization.normalize_player`, `normalize_team` and
`normalize_gameweek`. The helpers accept source row mappings and return immutable
typed records. They do not read raw files or write to DuckDB; ingestion and
fixture-grain persistence are separate pipeline steps.

The DuckDB schema includes season-scoped historical identity tables and a
`historical_identity_mappings` table for reviewed cross-season links.
