# Design

## Context

FriendlyBot is a discord.py bot. Each feature area is a cog in `cogs/`, storage is synchronous SQLite through `db.py`, and it runs with default intents. There is no test suite yet. The bot usually runs on a member's PC, so the design has to cope with restarts and modest hardware.

Riot's data comes from five endpoints (see proposal.md for the why, and the specs for the behavior):

| Purpose | Endpoint | Routing |
|---|---|---|
| Riot ID to PUUID | `account-v1` `/riot/account/v1/accounts/by-riot-id/{name}/{tag}` | regional |
| Current Riot ID | `account-v1` `/riot/account/v1/accounts/by-puuid/{puuid}` | regional |
| Rank and LP | `tft-league-v1` `/tft/league/v1/by-puuid/{puuid}` | platform |
| Recent match IDs | `tft-match-v1` `/tft/match/v1/matches/by-puuid/{puuid}/ids` | regional |
| One match | `tft-match-v1` `/tft/match/v1/matches/{matchId}` | regional |

A personal key allows 20 requests per second and 100 per 2 minutes, counted per region. Changes 2 and 3 will share this budget.

## Goals / Non-Goals

**Goals:**
- A reusable TFT layer for changes 2 and 3: a Riot client with rate limiting, stored match data, a static-data lookup, and card drawing.
- Keep the logic (parsing, ranking, stats) in pure functions that can be tested without Discord or Riot.
- Never block the bot's event loop: network calls are async, and image drawing runs in a worker thread.

**Non-Goals:**
- Supporting production keys, Riot Sign-On, or many servers at scale.
- Background polling of linked players. Auto-posts are a later change.
- Pixel-perfect card styling. The first version aims for clean and readable, and we iterate on looks after seeing real cards.

## Decisions

### 1. Module layout: a `tft/` package plus a thin cog
```
tft/riot.py     Riot API client: routing, rate limiter, error mapping
tft/ddragon.py  Data Dragon: versions, names, costs, icon download cache
tft/stats.py    pure functions: Riot ID parsing, rank ordering, profile
                stats, unit ordering, Double Up placement
tft/cards.py    Pillow drawing: profile, last game, ladder; text fallbacks
tft/service.py  player lookups with the caching from decision 5 (added
                while building, so changes 2 and 3 can reuse it too)
cogs/tft.py     /tft commands: input checks, defer, call the above, reply
```
**Why:** changes 2 and 3 reuse everything except the cog, and pure functions in `stats.py` are easy to test.
**Alternative:** put everything in one cog file like the existing features. Rejected because it would be about 1,000 lines and hard to reuse.

### 2. HTTP with aiohttp, no Riot wrapper library
discord.py already installs aiohttp, so we need no new HTTP dependency. We only call five endpoints.
**Alternatives:** `riotwatcher` is synchronous, so it would block the bot. `pulsefire` is async and good, but it adds a layer a beginner has to learn, and we want our own control over the shared rate budget.

### 3. Region routing table
| Region | Platform (rank) | Regional (account, matches) |
|---|---|---|
| EUW | `euw1` | `europe` |
| EUNE | `eun1` | `europe` |
| TR | `tr1` | `europe` |
| NA | `na1` | `americas` |
| KR | `kr` | `asia` |

Adding more regions later only means adding rows here (and choices in `/tft link`).

### 4. Rate limiter: per-host sliding windows, and obey 429
Each routing host (for example `euw1` or `europe`) gets an async limiter with two windows: 20 per 1 second and 100 per 120 seconds. A request waits until both windows have room. On HTTP 429 the limiter pauses that host for `Retry-After` seconds (default 10) and retries once. Riot's per-method limits are also covered by the 429 handling. The limits are constants in `tft/riot.py`, with a comment showing where to raise them for a production key.

Error mapping (used to choose the user-facing messages in the spec):
- 401/403 → `RiotKeyError` ("key needs renewing", logged)
- 404 → `RiotNotFound`
- 429 after retry, 5xx, timeouts (10 s) → `RiotUnavailable` ("try again in a minute")

### 5. Storage and caching
New tables, created in `db.init()` with `CREATE TABLE IF NOT EXISTS`:
```
tft_links          discord_user_id PK, puuid UNIQUE, game_name, tag_line,
                   region, linked_at, name_checked_at
tft_ladder_members guild_id, discord_user_id   (PK: both)
tft_matches        match_id PK, region, game_datetime, queue_id,
                   game_version, data (raw match JSON)
```
- **Matches never change once finished**, so each is downloaded once and kept in `tft_matches`. Change 2 builds the server meta from this table without more API calls.
- **Ranks** are cached in memory for 5 minutes per player, which matches the spec's freshness limit.
- **Match ID lists** are cached in memory for 60 seconds.
- **Riot IDs** are refreshed with `by-puuid` when `name_checked_at` is more than a day old.
- **Unlinking** deletes the `tft_links` and `tft_ladder_members` rows. Rows in `tft_matches` stay: they are game records shared by 8 players and are no longer tied to the Discord user.

### 6. Finding the last 20 ranked games
The match ID list can't be filtered to Ranked reliably, so the profile looks at the player's 40 most recent match IDs. It downloads any it doesn't have yet and uses the Ranked TFT ones (queue from Data Dragon's `tft-queues.json`), up to 20. The first profile for a new player can cost up to about 42 requests. To soften that, `/tft link` starts downloading the player's recent matches in the background right after a successful link.
**Alternative:** always fetch 20 IDs. Rejected because players who mix modes would show only a few ranked games.

### 7. Static data and icons from Data Dragon
On startup, and then once a day, `ddragon.py` reads `versions.json` and loads the English `tft-champion`, `tft-trait`, `tft-item`, `tft-augments`, and `tft-queues` JSON files for the latest version. Icons are downloaded only when a card needs them and are cached on disk under `cache/ddragon/<version>/` (ignored by git).
- Set 19.1 removed spritesheets and gave champions an `icon` key, so we load individual image files, which suits us.
- Costs come from `tft-champion.json`, because the match data's `rarity` field doesn't equal cost (Riot's docs say so).
- Data Dragon's IDs don't always match the match data's. Since Set 19.1, Data Dragon uses forms like `DA_Ziggs19`, `DA_19_Ahri`, and `DA_InfinityEdge`, where the match API has used `TFT19_Ziggs` and `TFT_Item_InfinityEdge`. Lookups try the exact ID first, then a normalized form with set prefixes, set numbers, `Item_`/`Augment_`, and underscores removed (`ziggs`, `infinityedge`).
- Checked live on EUW in December 2026: real matches now use the same `DA_...` IDs as Data Dragon, and all 476 champion, item and trait IDs in the checked games matched exactly. The normalized matching stays as a safety net for older matches and future sets.
- Unknown IDs (for example, a brand-new patch) show a cleaned-up ID as the name (`TFT19_BrandNewChamp` → `Brand New Champ`) and an empty tile. The card still draws.

### 8. Cards with Pillow, drawn off the event loop
- The three layouts are drawn at about 1200 px wide so they look sharp on phones. Unit tiles get a border colored by cost (1 grey, 2 green, 3 blue, 4 purple, 5 gold), stars above, and item icons below. Traits use their style tier (bronze, silver, gold, prismatic), and only active traits are shown.
- Riot's trait `style` numbers, checked on 72 real matches: 1 bronze, 2 silver, 3 unique (a one-champion trait, always 1/1), 4 gold, 5 prismatic. Unique traits get their own orange badge.
- Drawing runs in `asyncio.to_thread` so the bot stays responsive.
- The font is Pillow's built-in scalable default (`ImageFont.load_default(size=...)`, Pillow 10.1+), so there are no font files to ship. We can switch to a bundled open-licence font later if we want a different look.
- Any exception while drawing or downloading icons falls back to an embed built from the same data object, so cards and embeds can't drift apart.

### 9. Command flow and private errors
Cheap checks happen before deferring, so their replies can be private: no key configured, invalid Riot ID, unlinked player, ladder outside a server. Then the bot calls `defer(thinking=True)` and loads the data.
- On success, the card replaces the "thinking" message.
- On a Riot error after deferring, the bot deletes the thinking message and sends an ephemeral followup, so error messages stay private.
- Link is deferred ephemerally, because its reply is always private. Unlink makes no Riot call, so it answers privately straight away.

### 10. Tests
Add `pytest` in a new `requirements-dev.txt` and a `tests/` folder:
- **Unit tests:** `stats.py` (Riot ID parsing, rank ordering including ties and unranked, profile maths, unit order, Double Up placement), using a trimmed real match JSON as a fixture.
- **Client test:** `riot.py` against a fake HTTP server, covering 429/Retry-After, 401, 404 and 5xx mapping.
- **Smoke test:** `cards.py` renders each card with stub icons and checks that a PNG comes out.

### 11. Riot policy and setup
- Only the endpoints above are used. No spectator or live-game endpoints.
- No computed ratings: ordering is tier, then division, then LP (see spec).
- The README gets Riot's required legal notice ("FriendlyBot isn't endorsed by Riot Games...") and steps for getting a key: a development key for testing, then registering the bot as a personal product.
- `RIOT_API_KEY` lives only in `.env`, and `.env.example` gets a blank entry.
- The invite link adds the Attach Files permission. The permissions value changes from 19456 to 52224.

## Risks / Trade-offs

- **[Personal key approval takes time]** → Build and test with a development key. The "key needs renewing" message makes its daily expiry obvious.
- **[Burst of new players hits the 100 per 2 minutes limit]** → Background prefetch after linking, plus a shared limiter. Cards may take up to a minute the first time, but the bot never exceeds the limit.
- **[Riot ID ownership isn't verified (no Riot Sign-On on personal keys)]** → One user per account and one account per user, with unlink available. An honor system is acceptable for a private friends' server.
- **[Augments missing from Riot's data]** → The live check (December 2026) found no `augments` field in tft-match-v1 participants, so cards can't show augments today. We keep augments in the spec and README for later: the code shows them automatically when the data has them and leaves the row out when it doesn't. Until Riot adds them back, the hand checks (tasks 7.4 and 9.1) won't show augments, and that is expected.
- **[Double Up placement mapping]** → We assume team placement = ceil(individual placement / 2). Confirmed on a real EUW Double Up match: teammates (same `partner_group_id`) always hold neighbouring placements (1-2, 3-4, 5-6, 7-8). `tests/test_real_fixtures.py` keeps checking it.
- **[Data Dragon format changes between sets (as in Set 19.1)]** → Lookups tolerate missing data, and the text fallback keeps commands working.
- **[Image drawing is slow on weak hardware]** → Cards are drawn in a worker thread, icons are cached, and card sizes stay modest.
- **[`tft_matches` grows over time]** → About 20 KB per match. A few thousand matches is tens of MB, which is fine for now. Change 3 will add pruning by patch.

## Migration Plan

1. `pip install -r requirements.txt` (adds Pillow).
2. Add `RIOT_API_KEY` to `.env`.
3. Give the bot the Attach Files permission: re-invite with the new link, or grant it in server settings.
4. Restart the bot. The new tables are created automatically, and existing data isn't touched.

**Rollback:** remove `"cogs.tft"` from `COGS` in `bot.py` and restart. The extra tables are harmless.

## Open Questions

- **Card colors and fonts:** decide after seeing the first real cards. This doesn't affect behavior.
- **Hyper Roll rating on profiles:** Hyper Roll uses rated tiers instead of LP, so whether to show it can be decided after this change.
