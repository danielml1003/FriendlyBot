# lfg Specification

## Purpose

"Looking for group" posts that let a player find teammates in a server: others join or leave with buttons, and the squad is pinged when it fills up.

## Requirements

### Requirement: Creating an LFG post
The `/lfg` command SHALL only work in a server. It SHALL take a game name (required, up to 100 characters), a squad size including the host (2–25, default 5), an optional time (up to 100 characters, shown as "Now" when empty), and an optional note (up to 300 characters). It SHALL publicly post the LFG with Join, Leave, and Cancel buttons, and the host SHALL start as the first squad member.

#### Scenario: Posting an LFG
- **WHEN** a user runs `/lfg game:Valorant players:5 when:8pm note:need a sage`
- **THEN** the bot posts an LFG showing the game, "8pm", "1/5" players, the host in the squad list, the note, and "Hosted by" the host's name

#### Scenario: No time given
- **WHEN** the host leaves `when` empty
- **THEN** the post shows the time as "Now"

### Requirement: Joining a squad
Pressing Join SHALL add the user to the squad and update the post's player count and squad list. A user already in the squad, or a user pressing Join on a full squad, SHALL get a private message instead and the squad MUST NOT change.

#### Scenario: Joining
- **WHEN** a user who is not in the squad presses Join on a squad with open slots
- **THEN** they are added and the post shows the new count and squad list

#### Scenario: Already joined
- **WHEN** a squad member presses Join again
- **THEN** they privately see "You're already in this squad!"

### Requirement: Squad fills up
When the last open slot is filled, the post SHALL be marked full, the Join button SHALL be disabled, and the bot SHALL send a message that pings every squad member telling them it's time to play.

#### Scenario: Last slot filled
- **WHEN** the last open slot of a 3-player squad is taken
- **THEN** the post title shows "(full)", Join is disabled, and a message mentions all three players with "time to play" the game

### Requirement: Leaving a squad
Pressing Leave SHALL remove a non-host member from the squad and re-enable Join if it was disabled. The host MUST NOT be able to leave (they are told to use Cancel), and users not in the squad SHALL be told so privately.

#### Scenario: Member leaves a full squad
- **WHEN** a member leaves a squad that was full
- **THEN** they are removed, the count drops, and Join works again

#### Scenario: Host presses Leave
- **WHEN** the host presses Leave
- **THEN** they privately see that they should use Cancel instead, and the squad does not change

### Requirement: Cancelling an LFG
Only the host SHALL be able to cancel. Cancelling SHALL mark the post as cancelled and disable all of its buttons.

#### Scenario: Host cancels
- **WHEN** the host presses Cancel
- **THEN** the post title shows "(cancelled)" and none of the buttons can be used

#### Scenario: Someone else presses Cancel
- **WHEN** a user who is not the host presses Cancel
- **THEN** they privately see "Only the host can cancel this." and the post does not change

### Requirement: LFG expiry
An LFG post's buttons SHALL stop working 6 hours after it is posted, and the bot SHALL then disable them on the post. LFG posts MUST NOT be expected to survive a bot restart: after a restart, buttons on earlier posts no longer work.

#### Scenario: Six hours pass
- **WHEN** 6 hours pass after an LFG is posted
- **THEN** its buttons are shown as disabled

#### Scenario: Bot restarts
- **WHEN** the bot restarts while an LFG post is open
- **THEN** pressing that post's buttons no longer does anything
