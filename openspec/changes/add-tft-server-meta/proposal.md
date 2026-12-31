# Proposal

> Status: proposal only. The specs, design, and tasks get written after `add-tft-stats` is built, so they can build on what we learn there.

## Why

Sites like MetaTFT show what the whole playerbase plays, but not what *your* friends play or how well it works for them. FriendlyBot already stores every linked player's games (from `add-tft-stats`), so it can show the server's own "meta" at almost no extra API cost. This change also builds the comp grouping that the high-elo meta (`add-tft-meta`) reuses.

## What Changes

- **Comp grouping:** each player's final board in a game is sorted into a comp named after its strongest active trait and its main carry, for example "Trait A + Champ X". The main carry is the champion holding the most items, with ties broken by star level, then cost.
- **New `/tft comps`:** an image card of the comps the server's ladder members played in Ranked recently. For each comp it shows games, average placement, and top-4 rate, with its most common champions and the carry's items drawn like MetaTFT's comp rows. Comps with too few games are hidden.
- **New `/tft comps member:@Sam`:** the same card for one player's own comps ("Sam's best comps").
- **Background refresh:** the bot checks ladder members for new finished games every 30 minutes, so the stats are current without anyone running `/tft profile` first. This costs about one request per player per check.
- **Out of scope:** automatic "just finished a game" posts (a later change, although the background refresh makes them easy to add), high-elo data (`add-tft-meta`), and any player-vs-player rating.

## Capabilities

### New Capabilities
- `tft-comps`: the rules for sorting a finished board into a named comp (main carry, strongest trait, tie-breaks). `add-tft-meta` reuses it.
- `tft-server-meta`: the server and per-player comp stats, the `/tft comps` command and card, and the background refresh of ladder members' games.

### Modified Capabilities
- None expected. This will be confirmed against `tft-stats` once `add-tft-stats` is archived.

## Impact

- **Code:** a comp-grouping module in `tft/`, a background task in the TFT cog, aggregation queries over the stored matches, and a new card layout.
- **Storage:** may add a compact per-player-per-game table indexed for aggregation, filled from the raw matches already stored.
- **Riot API:** about one match-list request per ladder member every 30 minutes, plus one download per new game. That's well under the personal key limit.

## Decide when writing the specs

- Time window: last 30 days, or the current patch only?
- Minimum games before a comp is shown (proposed default: 3).
- Which modes count: Ranked only (proposed default), or Normal too?
