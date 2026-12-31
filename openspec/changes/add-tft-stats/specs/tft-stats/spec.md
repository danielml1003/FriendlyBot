# Spec Delta

## Purpose

Shows linked players' Teamfight Tactics rank, recent results, and last game as shareable image cards, plus a per-server ladder. All data comes from Riot's official API, within Riot's developer policy.

## ADDED Requirements

### Requirement: TFT needs a Riot API key
TFT stats SHALL only be available when the bot is configured with a Riot API key (`RIOT_API_KEY`). Without one, the bot MUST still start and run every other feature, and each `/tft` command SHALL reply privately that TFT isn't set up on this bot.

#### Scenario: No key configured
- **WHEN** the bot runs without `RIOT_API_KEY` and a user runs `/tft profile`
- **THEN** the user privately sees that TFT isn't set up yet
- **AND** commands like `/roll` and `/pomodoro start` keep working

### Requirement: Profile card
The `/tft profile` command SHALL post a public card for the caller or a chosen member, showing their Riot ID, region, and Ranked TFT rank (tier, division, and LP), or "Unranked" when they have no Ranked TFT rank. The card SHALL also show the stats from the "Recent ranked stats" requirement.

#### Scenario: Ranked player
- **WHEN** a linked Diamond II player with 64 LP runs `/tft profile`
- **THEN** the bot posts a card showing their Riot ID, "EUW", and "Diamond II 64 LP"

#### Scenario: Viewing a friend
- **WHEN** a user runs `/tft profile member:@Sam` and Sam is linked
- **THEN** the card shows Sam's Riot ID, rank, and stats

#### Scenario: Unranked player
- **WHEN** a linked player has no Ranked TFT rank this season
- **THEN** the card shows "Unranked" in place of the rank

### Requirement: Recent ranked stats
The profile SHALL summarise up to the player's 20 most recent Ranked TFT games: number of games, 1st places, top-4 rate (placements 1 to 4), average placement to one decimal, and the 3 traits they had active most often. When there are no recent ranked games, the card SHALL say so instead of showing zeros.

#### Scenario: Stats from recent games
- **WHEN** a player's last 20 ranked games include 3 firsts and 11 top-4 finishes, with placements adding up to 76
- **THEN** the card shows 20 games, 3 firsts, a 55% top-4 rate, and an average placement of 3.8

#### Scenario: Fewer than 20 ranked games
- **WHEN** only 7 of a player's recent games were Ranked TFT
- **THEN** the card shows stats over those 7 games and says it is based on 7 games

#### Scenario: No ranked games
- **WHEN** a linked player has played no Ranked TFT games recently
- **THEN** the card says there are no recent ranked games to show

### Requirement: Last game card
The `/tft lastgame` command SHALL post a public card of the caller's or a chosen member's most recent TFT game in any mode. The card SHALL show the mode, placement, level, how long ago the game ended, every champion with its star level and items, the active traits with their level, and the augments chosen.

#### Scenario: Showing a game
- **WHEN** a linked player who just finished 1st in Ranked runs `/tft lastgame`
- **THEN** the card shows "Ranked", "1st", their level, when the game ended, their champions with stars and items, active traits, and augments

#### Scenario: No games found
- **WHEN** a linked player has no TFT games that Riot can return
- **THEN** the bot says it found no recent games for them

### Requirement: Double Up placement
For Double Up games, the last game card SHALL show the team's placement (1st to 4th) and label the mode as Double Up, rather than the individual placement out of 8.

#### Scenario: Double Up game
- **WHEN** a player's last game was Double Up and their team finished 2nd
- **THEN** the card shows "Double Up" and "2nd"

### Requirement: Champion order on cards
Champions on a game card SHALL be ordered by star level, then by cost, highest first, so the strongest units come first.

#### Scenario: Ordering units
- **WHEN** a board has a 3-star 1-cost unit, a 2-star 4-cost unit, and a 2-star 2-cost unit
- **THEN** the card shows the 3-star unit first, then the 2-star 4-cost unit, then the 2-star 2-cost unit

### Requirement: Server ladder
The `/tft ladder` command SHALL only work in a server. It SHALL post a public card of that server's ladder members, ordered by official Ranked TFT rank (tier, then division, then LP), highest first, with unranked players last and medals for the top three. When nobody is on the ladder, it SHALL say so and suggest `/tft link`.

#### Scenario: Ladder order
- **WHEN** the ladder has players at Master 120 LP, Diamond I 50 LP, and Diamond I 80 LP, plus one unranked player
- **THEN** the order is Master 120 LP, Diamond I 80 LP, Diamond I 50 LP, then the unranked player

#### Scenario: Empty ladder
- **WHEN** nobody in the server has linked an account
- **THEN** the bot says the ladder is empty and suggests `/tft link`

### Requirement: Official ranks only
Ladders and profiles MUST rank and compare players only by Riot's official Ranked TFT tier, division, and LP. The bot MUST NOT calculate or show its own MMR, ELO, or other skill rating.

#### Scenario: Ranking the ladder
- **WHEN** two players have the same tier, division, and LP
- **THEN** the bot shows them as tied on the ladder, not ordered by a rating of its own

### Requirement: Unlinked players
When `/tft profile` or `/tft lastgame` is used for someone without a linked account, the bot SHALL reply privately: to the caller, with how to link using `/tft link`; about another member, that they haven't linked a Riot account.

#### Scenario: Caller not linked
- **WHEN** an unlinked user runs `/tft profile`
- **THEN** they privately see how to link with `/tft link`

#### Scenario: Member not linked
- **WHEN** a user runs `/tft lastgame member:@Jo` and Jo has no link
- **THEN** the user privately sees that Jo hasn't linked a Riot account

### Requirement: Image cards with text fallback
Profile, last game, and ladder results SHALL be posted as image cards using Riot's official icons for champions, items, traits, and augments, with names in English. When a card cannot be drawn (for example, icons can't be downloaded), the bot SHALL post the same information as a text embed instead of failing.

#### Scenario: Icons unavailable
- **WHEN** Riot's icon server can't be reached while a user runs `/tft lastgame`
- **THEN** the bot posts the game's details as a text embed

### Requirement: Responding while data loads
Because Riot lookups can take several seconds, `/tft` commands SHALL acknowledge the command right away and post the result when it is ready. Ranks SHALL be at most 5 minutes old when shown.

#### Scenario: Slow lookup
- **WHEN** a user runs `/tft profile` and Riot takes a few seconds to answer
- **THEN** Discord shows the bot as thinking until the card is posted, and the command does not time out

### Requirement: Riot API problems
When Riot's API is unavailable, slow, or rate-limiting the bot, TFT commands SHALL reply privately with a short "try again in a minute" message rather than an error. When Riot rejects the API key, the bot SHALL tell the user the bot's Riot key needs renewing and log the problem.

#### Scenario: Riot is down
- **WHEN** Riot's API returns server errors during `/tft profile`
- **THEN** the user privately sees that Riot isn't responding and to try again in a minute

#### Scenario: Expired key
- **WHEN** Riot rejects the bot's API key (for example, a 24-hour development key expired)
- **THEN** the user privately sees that the bot's Riot key needs renewing
- **AND** the problem is written to the bot's log

### Requirement: Staying within Riot's rate limits
The bot MUST keep its Riot API requests within the limits of its key (for a personal key, 20 requests per second and 100 per 2 minutes per region). When Riot answers that the limit was hit, the bot MUST wait as long as Riot asks before sending more requests.

#### Scenario: Busy moment
- **WHEN** several users run `/tft profile` at the same time
- **THEN** the bot spreads out its requests so Riot's limits are not exceeded

### Requirement: Finished games only
The bot MUST only show data from finished games. It MUST NOT show or track information about games in progress, such as opponents' boards or live scouting.

#### Scenario: Player is in a game
- **WHEN** a linked player is in the middle of a TFT game and someone runs `/tft lastgame` for them
- **THEN** the card shows their previous finished game, with nothing about the game in progress
