# game-utilities Specification

## Purpose

Quick random tools for gaming sessions: rolling dice, flipping a coin, picking one option from a list, and splitting players into random teams.

## Requirements

### Requirement: Dice rolling
The `/roll` command SHALL roll dice written in `[count]d<sides>[+/-modifier]` notation (for example `d20`, `2d6`, `3d8+2`, `2d6 - 1`), defaulting to `1d6` when no dice are given. Letter case and spaces MUST NOT matter. The count SHALL be 1–100 and the sides 2–1000. The result SHALL be posted publicly.

#### Scenario: Single die
- **WHEN** a user runs `/roll dice:d20`
- **THEN** the bot replies with the die and its result only, for example "🎲 d20 → 17"

#### Scenario: Several dice with a modifier
- **WHEN** a user runs `/roll dice:3d8+2`
- **THEN** the bot shows each die's result, the modifier, and the total, for example "🎲 3d8+2 → [4, 7, 1] + 2 = 14"

#### Scenario: Default roll
- **WHEN** a user runs `/roll` with no dice
- **THEN** the bot rolls one six-sided die

#### Scenario: Invalid dice
- **WHEN** the dice text cannot be read, or is outside 1–100 dice or 2–1000 sides
- **THEN** the bot privately replies with examples of valid notation and rolls nothing

### Requirement: Natural 20 and critical fail callouts
When exactly one twenty-sided die is rolled, the bot SHALL add "NATURAL 20!" to the reply when the die shows 20, and "critical fail" when it shows 1, whether or not a modifier was used.

#### Scenario: Natural 20
- **WHEN** a user rolls `d20` and the die shows 20
- **THEN** the reply includes "✨ NATURAL 20!"

#### Scenario: Critical fail
- **WHEN** a user rolls `d20+5` and the die shows 1
- **THEN** the reply includes "💀 critical fail..."

### Requirement: Coin flip
The `/coinflip` command SHALL publicly reply with either "Heads!" or "Tails!", each with equal chance.

#### Scenario: Flipping a coin
- **WHEN** a user runs `/coinflip`
- **THEN** the bot replies "🪙 Heads!" or "🪙 Tails!"

### Requirement: Random pick
The `/pick` command SHALL take a comma-separated list of options, ignore empty entries and surrounding spaces, and publicly announce one option chosen at random. It MUST require at least two options.

#### Scenario: Picking a game
- **WHEN** a user runs `/pick options:Minecraft, Valorant, Rocket League`
- **THEN** the bot announces one of the three games, mentioning that it chose from 3 options

#### Scenario: Too few options
- **WHEN** the list has fewer than two non-empty options
- **THEN** the bot privately asks for at least 2 options separated by commas

### Requirement: Random teams
The `/teams` command SHALL only work in a server. It SHALL split players into a requested number of teams (2–10, default 2) at random, with team sizes differing by at most one, and post the teams publicly. Players SHALL come from a comma-separated `players` list when given; otherwise from the non-bot members in the caller's current voice channel.

#### Scenario: Teams from a voice channel
- **WHEN** a user in a voice channel with four other people runs `/teams` with no player list
- **THEN** the five non-bot members are split into two random teams of 3 and 2

#### Scenario: Teams from a list
- **WHEN** a user runs `/teams count:3 players:A, B, C, D, E, F`
- **THEN** the six names are split into three random teams of two

#### Scenario: Not in voice and no list
- **WHEN** the caller is not in a voice channel and gives no player list
- **THEN** the bot privately tells them to join a voice channel or list the players

#### Scenario: Not enough players
- **WHEN** there are fewer players than teams requested
- **THEN** the bot privately says how many players are needed and how many it found
