# study-stats Specification

## Purpose

Shows how much time people have studied with the pomodoro timer in a server, for a single member and as a weekly leaderboard.

## Requirements

### Requirement: Personal study stats
The `/studystats` command SHALL only work in a server. It SHALL publicly show, for the caller or an optionally chosen member, their study time in the last 7 days, their all-time study time in this server, and their number of focus sessions. Times SHALL be shown as hours and minutes (for example "1h 35m"), or minutes only when under an hour. Only sessions recorded in the current server SHALL count.

#### Scenario: Own stats
- **WHEN** a user who studied 50 minutes this week in this server runs `/studystats`
- **THEN** the bot shows "50m" for the last 7 days and the matching all-time total and session count

#### Scenario: Another member's stats
- **WHEN** a user runs `/studystats member:@Sam`
- **THEN** the bot shows Sam's stats with Sam's name and avatar

#### Scenario: Other servers don't count
- **WHEN** a user has study time recorded in another server
- **THEN** that time is not included in their stats here

### Requirement: Weekly leaderboard
The `/leaderboard` command SHALL only work in a server. It SHALL publicly show up to 10 members of the server ranked by study time in the last 7 days, highest first, with medals for the top three. When nobody has studied in the last 7 days, it SHALL say so and suggest `/pomodoro start`.

#### Scenario: Leaderboard with entries
- **WHEN** three members studied this week and a user runs `/leaderboard`
- **THEN** the bot lists them with 🥇, 🥈, 🥉 and each member's time

#### Scenario: Empty week
- **WHEN** nobody in the server has recorded study time in the last 7 days
- **THEN** the bot replies that nobody has studied yet this week and suggests `/pomodoro start`

### Requirement: Stats survive restarts
Recorded study time MUST be kept across bot restarts.

#### Scenario: After a restart
- **WHEN** the bot restarts
- **THEN** `/studystats` and `/leaderboard` still include time recorded before the restart
