# Spec Delta

## Purpose

Connects Discord users to their Riot accounts for Teamfight Tactics, so TFT stats can be looked up without anyone typing their Riot ID again. Also tracks which servers each linked player shows up in for ladders.

## ADDED Requirements

### Requirement: Linking a Riot account
The `/tft link` command SHALL take a Riot ID written as `Name#TAG` and a region (default EUW), look the account up with Riot, and save it as the caller's linked account. The reply SHALL be private and SHALL show the Riot ID with Riot's official spelling and the region.

#### Scenario: Successful link
- **WHEN** a user runs `/tft link riot_id:sam#euw`
- **THEN** the bot finds the account on EUW and saves it as the user's link
- **AND** privately confirms with the official spelling, for example "Linked to Sam#EUW (EUW)"

#### Scenario: Other region
- **WHEN** a user runs `/tft link riot_id:Sam#NA1 region:NA`
- **THEN** the account is looked up and linked on NA

### Requirement: Riot ID validation
The bot SHALL accept a Riot ID only when it has a name and a tag separated by `#`, ignoring spaces around them. When the format is wrong, or Riot has no account with that Riot ID, the bot SHALL reply privately with the reason and an example, and MUST NOT change any existing link.

#### Scenario: Missing tag
- **WHEN** a user runs `/tft link riot_id:Sam`
- **THEN** the bot privately explains that the Riot ID needs a tag, with an example like `Sam#EUW`

#### Scenario: Account does not exist
- **WHEN** Riot has no account named `NoSuchPlayer#XYZ`
- **THEN** the bot privately says it couldn't find that Riot ID and the user's previous link, if any, stays as it was

### Requirement: Supported regions
The bot SHALL support linking accounts on EUW, EUNE, NA, TR, and KR, offered as a fixed choice list with EUW as the default. A linked player's rank and matches SHALL always be looked up in the region they linked with.

#### Scenario: Choosing a region
- **WHEN** a user opens the `region` option of `/tft link`
- **THEN** they can pick only from EUW, EUNE, NA, TR, and KR

### Requirement: One link per user and per Riot account
Each Discord user SHALL have at most one linked Riot account; linking again SHALL replace their previous link. A Riot account MUST NOT be linked to two Discord users at once: if another user already linked it, the bot SHALL refuse privately.

#### Scenario: Switching accounts
- **WHEN** a user linked to `Sam#EUW` runs `/tft link riot_id:SamAlt#EUW`
- **THEN** their link now points to `SamAlt#EUW` only

#### Scenario: Account taken
- **WHEN** a user tries to link a Riot account that another Discord user has already linked
- **THEN** the bot privately says that account is already linked by someone else and nothing changes

### Requirement: Riot ID changes
A link SHALL keep working after the player changes their Riot ID or tag. The bot SHALL show the player's current Riot ID whenever it displays them, updating its saved copy when it notices a change.

#### Scenario: Player renames
- **WHEN** a linked player changes their Riot ID from `Sam#EUW` to `Samwise#EUW`
- **THEN** their stats still work without linking again
- **AND** cards show `Samwise#EUW` once the bot has looked them up again

### Requirement: Server ladder membership
Running `/tft link` in a server SHALL add the caller to that server's TFT ladder. A user SHALL be able to join several servers' ladders by running `/tft link` in each, and stays on them when they switch accounts. Linking in a direct message SHALL save the link without joining any ladder.

#### Scenario: Joining a second server's ladder
- **WHEN** a user already linked in one server runs `/tft link` with the same Riot ID in another server
- **THEN** they appear on both servers' ladders, still with one linked account

#### Scenario: Linking in DMs
- **WHEN** a user links their account in a direct message with the bot
- **THEN** the link is saved and they are not added to any server's ladder

### Requirement: Unlinking
The `/tft unlink` command SHALL remove the caller's linked account and remove them from every server's ladder, then confirm privately. After unlinking, the bot MUST NOT show TFT stats for that user until they link again. Users with no link SHALL be told privately that they have nothing to unlink.

#### Scenario: Unlinking
- **WHEN** a linked user runs `/tft unlink`
- **THEN** their link and ladder spots are removed and they are privately told it's done
- **AND** `/tft profile` for that user now says they haven't linked an account

#### Scenario: Nothing linked
- **WHEN** a user with no link runs `/tft unlink`
- **THEN** they are privately told they have no linked account
