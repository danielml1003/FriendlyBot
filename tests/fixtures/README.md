# Test fixtures

- `real_match_ranked.json`, `real_match_doubleup.json`, `real_league_entries.json`: real Riot API
  responses from EUW (December 2026), anonymized: players are `Player1`-`Player8` (numbered by
  placement) with placeholder PUUIDs, the match IDs are made up, and cosmetic fields
  (`companion`, `missions`) are removed. Used by `test_real_fixtures.py` to catch differences
  between Riot's real data and the documented format.
- `match_ranked.json`, `match_doubleup.json`, `league_entries.json`: built by hand in Riot's
  documented format, with made-up players and a few unknown IDs on purpose. Used for exact
  scenario tests (unit order, unknown champions, inactive traits).
- `ddragon/`: real Data Dragon files (version 16.24.1), trimmed to the entries the fixtures use.
