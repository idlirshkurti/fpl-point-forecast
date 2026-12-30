# Conversational agent FPL tools

The LangGraph agent exposes small tools over `fpl_data.FPLDataService`. The
agent does not open DuckDB connections, issue SQL, or know whether the service
uses a local database or a future managed backend.

## Available tools

| Tool | Purpose |
| --- | --- |
| `fpl_data_overview` | Counts players, teams and gameweeks in the configured dataset. |
| `fpl_list_players` | Lists players, optionally filtered by team ID (1–100 rows). |
| `fpl_get_player` | Returns a player's current profile, price and availability fields. |
| `fpl_get_player_recent_stats` | Returns recent observed gameweek statistics; fixture rows are aggregated for double gameweeks. |
| `fpl_compare_players` | Compares 2–5 players over their recent observed gameweeks. |
| `fpl_list_teams` | Lists team IDs, names, short names and strength. |
| `fpl_get_upcoming_fixtures` | Lists future, unfinished fixtures, optionally filtered by gameweek. |

Tool arguments are inferred from typed Python signatures and validated by
LangChain's generated schemas. Results are JSON with stable field names. Null
values remain null; zero remains zero. Missing players return an explicit
`player_not_found` error object.

## Data semantics and limitations

- All tools call the shared `FPLDataService`; no agent-specific SQL or database
  path logic is introduced.
- Player recent statistics are grouped by season and gameweek. Double-gameweek
  fixture rows are summed before returning a gameweek result.
- Comparison windows use each player's most recent *observed* gameweeks. A
  player with no stat row for a blank week is not assigned an inferred zero.
- Upcoming fixtures require a kickoff timestamp and are filtered to unfinished
  fixtures whose kickoff is not in the past.
- Manager picks, transfers, mini-league standings, historical rank progression
  and model forecasts are not exposed yet: the current shared service does not
  provide those data contracts. Add them when the relevant ingestion/service
  methods are implemented rather than fabricating support.
- Demo mode intentionally exposes only a deterministic, explicitly labelled
  overview tool.

The tools can therefore run unchanged when the data package later switches
between local DuckDB and MotherDuck.
