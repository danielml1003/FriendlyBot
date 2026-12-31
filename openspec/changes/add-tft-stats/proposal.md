# Proposal

## Why

The friend group plays Teamfight Tactics (TFT) and wants to track and show off their results in Discord without typing anything in by hand. Riot's official TFT API provides rank, match history, and full end-of-game boards. A personal Riot API key allows this for a small private server, so FriendlyBot can turn that data into stats and shareable image cards.

This is the first of three planned TFT changes. It builds the foundation the other two reuse (linked accounts, Riot API access, stored matches, card drawing):

1. `add-tft-stats` (this change): link accounts, profile, last game, server ladder, image cards.
2. `add-tft-server-meta`: which comps the server's linked players play and how they place.
3. `add-tft-meta`: an EUW high-elo (Challenger + Grandmaster) meta tier list.

## What Changes

- New `/tft link`: a user connects their Riot account by Riot ID (`Name#TAG`) and region (default EUW). This also adds them to the current server's TFT ladder.
- New `/tft unlink`: removes the user's link and everything stored about them.
- New `/tft profile [member]`: an image card with Ranked TFT rank and LP, plus stats from recent ranked games (games, 1st places, top-4 rate, average placement, most played traits).
- New `/tft lastgame [member]`: an image card of the most recent TFT game, showing placement, level, mode, champions with star levels and items, active traits, and augments.
- New `/tft ladder`: the server's linked players ranked by official Ranked TFT rank and LP, as an image card.
- Cards are drawn with the official icons from Riot's Data Dragon. When a card cannot be drawn, the bot falls back to a text embed.
- New optional `RIOT_API_KEY` setting. Without it the rest of the bot still works, and TFT commands explain that TFT isn't set up.
- The bot follows Riot's developer policy: only data from finished games, no homemade MMR or skill rating, no live-game information, and it stays private to a small server.
- Out of scope for this change: automatic "just finished a game" posts, comp and meta stats (changes 2 and 3), hex-board positions (not in Riot's data), and Riot Sign-On account verification (needs a production key).

## Capabilities

### New Capabilities
- `tft-accounts`: linking Discord users to Riot accounts, supported regions, per-server ladder membership, and unlinking.
- `tft-stats`: TFT profile, last game, and server ladder, their image cards and text fallbacks, Riot API availability, and Riot policy limits.

### Modified Capabilities
- `bot-core`: the `/help` command's feature areas now include TFT alongside General, Gaming, and Study.

## Impact

- **Code:** a new TFT command group (`cogs/tft.py`), a small Riot API client with rate limiting, a Data Dragon icon cache, a card-drawing module, and new tables in `bot.db`.
- **Dependencies:** adds Pillow for drawing images. HTTP requests reuse aiohttp, which discord.py already installs.
- **Configuration:** a new `RIOT_API_KEY` in `.env` and `.env.example`. The README gains steps for getting a Riot key (a development key for testing, then a personal key).
- **External services:** Riot API (EUW routes `euw1` and `europe`, plus other supported regions) and Riot Data Dragon for icons and names. The personal key limit of 100 requests every 2 minutes is shared with the later meta changes.
- **Disk:** a cached icons folder (ignored by git) and stored match data in `bot.db`. Change 2 reuses the stored matches.
- **Discord permissions:** the bot needs Attach Files in addition to its current permissions. No privileged intents are needed.
