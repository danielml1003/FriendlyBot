# Hand checks for add-tft-stats

Tasks 7.2 to 7.6 and 9.1 need a real Discord server. Tick each box when it behaves as described.
"Private" means Discord shows *Only you can see this*. "Thinking" means the bot shows "FriendlyBot is thinking..." first.

You need: your test server, your Riot account, and ideally **a friend (or a second Discord account)** who has a Riot account too.
Checks marked *(optional)* need something extra (a second Riot account, a second server, or global commands); automated tests already cover them.

## 0. Setup
- [ ] Get the latest code: `git pull`, then `pip install -r requirements.txt` (adds Pillow for the cards)
- [ ] In `.env`: `DISCORD_TOKEN`, `GUILD_ID` = your test server, and `RIOT_API_KEY` = your **current** development key (regenerate it on <https://developer.riotgames.com> if it's more than 24 hours old)
- [ ] Open the invite link from the README again (it ends in `permissions=52224`) so the bot can attach images
- [ ] `python bot.py` prints `Logged in as ...` and `Synced 13 commands to test server ...`, with no errors
- [ ] `/help` shows a **🏆 TFT** section with `/tft link`, `unlink`, `profile`, `lastgame`, `ladder` (if `/tft` is missing, press Ctrl+R in Discord)

## 7.2 Link and unlink
- [ ] `/tft link riot_id:` your Riot ID typed **in lowercase** → thinking, then private "Linked to **YourName#TAG** (EUW)" with Riot's official spelling, and "You're on this server's `/tft ladder`"
- [ ] The `region` option offers exactly EUW, EUNE, NA, TR, KR
- [ ] `/tft link riot_id:YourName` (no `#`) → private message straight away explaining the tag, with the example `Sam#EUW`
- [ ] `/tft link riot_id:NoSuchPlayer#XYZ12` → private "I couldn't find..."; afterwards `/tft profile` still shows **your** account
- [ ] Your friend runs `/tft link` with **your** Riot ID → private "already linked by someone else"; your link is unchanged
- [ ] `/tft unlink` → private "Done! ..."; then `/tft profile` → private "You haven't linked a Riot account yet..."
- [ ] `/tft unlink` again → private "nothing to unlink". **Link again** for the next checks
- [ ] *(optional)* Link a second Riot account → your link switches to it
- [ ] *(optional, needs `GUILD_ID` empty)* Link in a DM with the bot → linked, but not on any ladder; link in a second server → you're on both ladders

## 7.3 Profile
- [ ] `/tft profile` → thinking, then a public image card: your Riot ID, EUW, your rank and LP as the game shows them
- [ ] The numbers look right against your match history: games (up to 20 ranked), 1st places, top-4 %, average place, 3 most played traits
- [ ] `/tft profile` again within a minute → noticeably quicker
- [ ] Your friend links, then you run `/tft profile member:@friend` → their card
- [ ] Your friend (or anyone) not linked runs `/tft profile` → private "You haven't linked a Riot account yet... `/tft link`"
- [ ] `/tft profile member:@someone-not-linked` → private "*name* hasn't linked a Riot account."
- [ ] *(optional)* A linked account with no rank this season → card says "Unranked"

## 7.4 Last game
- [ ] After a **Ranked** game: `/tft lastgame` → card with "Ranked", your placement, level, "x minutes ago", every champion with stars and items (3-stars first, then by cost), and active traits. Compare it with the game's match history
- [ ] No augments row is expected: Riot's data doesn't include augments right now (see design.md, Risks)
- [ ] After a **Double Up** game: card says "Double Up" and your **team's** place, 1st to 4th
- [ ] While you're in a game, someone runs `/tft lastgame member:@you` → it shows your previous **finished** game
- [ ] *(optional)* An account with no TFT games → "I couldn't find any recent TFT games for ..."

## 7.5 Ladder
- [ ] With you and your friend linked: `/tft ladder` → public card ordered by rank (tier, then division, then LP), medals for the top 3, server nicknames with Riot IDs underneath
- [ ] Both of you `/tft unlink`, then `/tft ladder` → "The ladder is empty! Run `/tft link`..." (link again afterwards)
- [ ] *(optional, needs `GUILD_ID` empty)* `/tft ladder` in a DM → private "The ladder only works in a server."

## 7.6 Riot errors
- [ ] Stop the bot, change one character of `RIOT_API_KEY` in `.env`, and start it again
- [ ] `/tft profile` → the thinking message disappears and a **private** "The bot's Riot API key needs renewing..." appears; nobody else sees an error
- [ ] The console shows `[ERROR   ] cogs.tft: Riot rejected the API key; renew RIOT_API_KEY in .env.`
- [ ] `/tft link riot_id:YourName#TAG` → private "key needs renewing" as well
- [ ] Put the real key back and restart
- Riot being down (503) goes through the same Discord steps as the bad-key check and is covered by an automated test (`test_riot_down_after_defer_is_private`), so there's no hand step for it

## 9.1 Final run
- [ ] With the real key, run every `/tft` command once more (link, profile, profile for a friend, lastgame, ladder, unlink, link again)
- [ ] The console shows no `Rate limited by Riot` warnings and no other errors
- [ ] `pytest` and `openspec validate add-tft-stats --strict` pass (Claude can run these)

When you're done, tell Claude which boxes passed. For anything that looked wrong, share a screenshot of the card or message, or the console lines. Never share `.env`, your bot token or your Riot key.
