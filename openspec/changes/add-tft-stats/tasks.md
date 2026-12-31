# Tasks

## 1. Setup

- [x] 1.1 Add `Pillow>=10.1` to `requirements.txt`, and create `requirements-dev.txt` with `-r requirements.txt` and `pytest`; verify `pip install -r requirements-dev.txt` succeeds and `python -c "import PIL, aiohttp"` runs
- [x] 1.2 Create the `tft/` package (`__init__.py`, `riot.py`, `ddragon.py`, `stats.py`, `cards.py`) and an empty `tests/` folder with a passing placeholder test; verify `pytest` exits 0
- [x] 1.3 Add `cache/` to `.gitignore` and a blank `RIOT_API_KEY=` entry, with a one-line explanation, to `.env.example`; verify `git status` doesn't list `cache/` after creating a file in it

## 2. Pure TFT logic (`tft/stats.py`)

- [x] 2.1 Add a trimmed real TFT match JSON (one Ranked, one Double Up) under `tests/fixtures/`, with the other players' Riot IDs replaced by placeholders; verify the fixtures load with `json.load`
- [x] 2.2 Implement Riot ID parsing (`Name#TAG`, trimmed, rejects a missing name or tag) and verify with unit tests for valid, missing-tag, empty-name and extra-space inputs
- [x] 2.3 Implement rank ordering (tier, then division, then LP; Master and above have no division; unranked last; equal ranks tie) and verify with unit tests, including the ladder-order scenario from the spec
- [x] 2.4 Implement profile stats over up to 20 ranked games (games, firsts, top-4 rate, average placement to one decimal, top 3 active traits) and verify with unit tests for the "3 firsts / 11 top-4 / sum 76" scenario, the 7-game scenario, and zero games
- [x] 2.5 Implement unit ordering (star level, then cost, highest first) and Double Up team placement (ceil(placement / 2)), and verify with unit tests, including the spec's ordering scenario

## 3. Riot API client (`tft/riot.py`)

- [x] 3.1 Implement the region routing table (EUW, EUNE, TR, NA, KR → platform and regional hosts) and verify with a unit test that each region maps to the hosts in design.md
- [x] 3.2 Implement the per-host rate limiter (20 per 1 s and 100 per 120 s windows) and verify with a unit test using a fake clock that request 101 within 2 minutes waits
- [x] 3.3 Implement the async client for the five endpoints, with a 10 s timeout, 429 Retry-After pause plus one retry, and error mapping (401/403 → key error, 404 → not found, 5xx/timeout/repeated 429 → unavailable); verify with tests against a local fake aiohttp server
- [x] 3.4 Run a manual check with a real development key: look up a known EUW Riot ID, its rank and one match; verify the responses parse into the fields `stats.py` uses, and fix field names if they differ

## 4. Storage (`db.py`)

- [x] 4.1 Add the `tft_links`, `tft_ladder_members` and `tft_matches` tables to `db.init()` and verify that starting on an existing `bot.db` keeps the old data and adds the new tables
- [x] 4.2 Add helpers to link (replace own link, refuse an account linked by someone else), join a ladder, unlink (remove the link and all ladder rows), list a server's ladder members, and store or fetch a match; verify with unit tests on a temporary database, covering every scenario in the tft-accounts spec

## 5. Static data and icons (`tft/ddragon.py`)

- [x] 5.1 Load the latest Data Dragon version and the English champion, trait, item, augment and queue files, and build ID → name, cost and icon lookups for the Set 19.1 format; verify with a manual run that prints a few champions with cost and icon URL
- [x] 5.2 Add the lazy icon download cache under `cache/ddragon/<version>/`, a daily refresh, and fallbacks for unknown IDs (cleaned-up name, no icon); verify with a unit test that an unknown ID like `TFT19_Foo` becomes `Foo` and that a second icon request reads from disk

## 6. Cards (`tft/cards.py`)

- [x] 6.1 Build card data objects (profile, last game, ladder) from Riot data, `stats.py` and `ddragon.py`, with text-embed builders that use the same objects; verify with unit tests from the fixtures that the embed shows rank, placement, units and traits
- [x] 6.2 Draw the three PNG cards with Pillow (cost-colored unit borders, stars, items, active traits by style, augments, ladder medals), run in `asyncio.to_thread`; verify with a smoke test that each renders a PNG with stub icons, and look at the three images by eye
- [x] 6.3 Make any drawing or icon error fall back to the embed; verify with a test where the icon download raises

## 7. Commands (`cogs/tft.py`)

- [x] 7.1 Create the `/tft` group cog (described as "🏆 TFT"), register it in `COGS`, and make every command reply privately that TFT isn't set up when `RIOT_API_KEY` is missing; verify the bot starts without the key and `/roll` still works
- [ ] 7.2 Implement `/tft link` (Riot ID and region choice, default EUW; ephemeral defer; join this server's ladder; background prefetch of recent matches) and `/tft unlink`; verify by hand in a test server against every tft-accounts scenario
- [ ] 7.3 Implement `/tft profile [member]` (rank cached 5 min, 40-match look-back for up to 20 ranked games) and verify by hand: own profile, friend's profile, unranked, unlinked caller and unlinked member messages
- [ ] 7.4 Implement `/tft lastgame [member]` and verify by hand with a Ranked game and a Double Up game, checking that the team placement shows 1st to 4th (confirms the Double Up assumption in design.md)
- [ ] 7.5 Implement `/tft ladder` (server only, ordered by official rank, medals, empty message) and verify by hand with at least two linked accounts
- [ ] 7.6 Handle Riot errors after deferring (delete the thinking message and send a private followup; expired key logged); verify by hand with an invalid key and by temporarily pointing the client at a fake server returning 503
- [x] 7.7 Confirm `/help` shows the TFT area with all five `/tft` subcommands

## 8. Documentation

- [x] 8.1 Update the README: TFT commands in the feature table, how to get a Riot development key and then a personal key, the `RIOT_API_KEY` setting, the new invite link with Attach Files (permissions=52224), and Riot's required legal notice; verify each link and command in the README works as written

## 9. Integration check

- [ ] 9.1 With a real key in a test server, run every `/tft` command, then `openspec validate add-tft-stats --strict` and `pytest`; verify all pass and that no request burst produced a 429 in the log

## Workflow follow-up

- Review the built feature against the specs, then archive this change with `/openspec-archive-change` so `tft-accounts` and `tft-stats` join `openspec/specs/`.
- Then fill in the specs, design and tasks for `add-tft-server-meta`.
