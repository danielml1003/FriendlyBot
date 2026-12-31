# Proposal

> Status: proposal only. The specs, design, and tasks get written after `add-tft-server-meta` is built, because this change reuses its comp grouping.

## Why

The friend group wants to know what's strong at the top of the ladder right now, as a tier list, without leaving Discord. Riot's API and a personal key allow sampling high-elo games on EUW: a rough estimate is about 2,000 games a day at around 5,000 to 10,000 requests, against a daily capacity of about 72,000. That's enough to rank the popular comps each patch.

## What Changes

- **Background collector (EUW):** every few hours, the bot reads the EUW Challenger and Grandmaster lists, finds each player's new match IDs, and downloads each new Ranked game once. It runs on a capped share of the API budget and gives way when friends' `/tft` commands need requests.
- **Per-patch comp stats:** each player's board in those games is sorted with the `tft-comps` rules from `add-tft-server-meta`. Stats are added up per comp for the current patch: games, average placement, top-4 rate, 1st rate, and play rate. Comps below a minimum sample size are left out.
- **New `/tft meta`:** a tier-list image (S, A, B, C) of the strongest comps this patch, with champion icons, the carry's items, the patch number, and how many games it's based on.
- **New `/tft comp`:** details for one comp, showing its core champions and the carry's most common item builds with their average placement.
- **Totals only:** no player names or individual results are ever shown from collected games.
- **Riot policy:** no stats for Legends or Legend-based augments, no homemade player ratings, and only finished games.
- **Storage limits:** only the fields needed for the stats are kept (not raw match JSON), and data older than the last two patches is deleted.
- **Out of scope:** regions other than EUW (the design will keep this easy to add later), augment tier lists, and positioning or boards (not in Riot's data).

## Capabilities

### New Capabilities
- `tft-meta`: the EUW high-elo collector, per-patch comp stats, the `/tft meta` tier list, and `/tft comp` details. It uses the comp rules from `tft-comps`.

### Modified Capabilities
- None expected. This will be confirmed once `add-tft-server-meta` is archived.

## Impact

- **Hosting (needs a decision before go-live):** the collector only gathers data while the bot is running. Useful daily stats need the bot online 24/7 (a small VPS, a Raspberry Pi, or a bot host), not only while a member's PC is on.
- **Riot API:** the collector uses most of the request budget. The shared rate limiter from `add-tft-stats` must keep commands fast while it runs.
- **Storage:** compact per-game rows, about 2,000 games and 16,000 player boards a day, are pruned by patch. This is expected to stay well under 1 GB.
- **Code:** a collector task, aggregation and tiering logic, and two new card layouts.

## Decide when writing the specs

- Rank range: Challenger and Grandmaster (proposed default), and whether to add Master when samples are small.
- How tiers are decided (proposed: by average placement, with a minimum number of games).
- How often the collector runs and its exact budget cap.
