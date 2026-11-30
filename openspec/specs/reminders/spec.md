# reminders Specification

## Purpose

Lets a user ask the bot to remind them about something after a delay. Reminders are delivered in the channel where they were set and are kept across bot restarts.

## Requirements

### Requirement: Setting a reminder
The `/remind` command SHALL take a delay and a reminder text (1–300 characters). The delay SHALL be written as one or more numbers with units `d`, `h`, `m`, or `s` (for example `10m`, `1h30m`, `2d`, `1h 30m`), and a number with no unit SHALL mean minutes. The delay MUST be more than zero and at most 30 days. The bot SHALL privately confirm the reminder with when it will go off.

#### Scenario: Setting a reminder
- **WHEN** a user runs `/remind when:1h30m what:study for exam`
- **THEN** the bot privately confirms it will remind them in 1 hour 30 minutes about "study for exam"

#### Scenario: Bare number
- **WHEN** a user gives `45` as the delay
- **THEN** the reminder is set for 45 minutes from now

#### Scenario: Invalid delay
- **WHEN** the delay can't be read (for example `soon`), is zero, or is longer than 30 days
- **THEN** the bot privately shows examples of valid delays and sets no reminder

### Requirement: Delivering a reminder
When a reminder is due, the bot SHALL post it in the channel where it was set, mentioning the user, within about 15 seconds of the due time. If the bot cannot post in that channel, it SHALL send the reminder to the user by DM instead. Each reminder MUST be delivered at most once and SHALL be removed after the delivery attempt, even if both channel and DM fail.

#### Scenario: Reminder goes off
- **WHEN** a reminder's time arrives
- **THEN** the bot posts "⏰ @user Reminder: <text>" in the original channel

#### Scenario: Channel no longer available
- **WHEN** the original channel was deleted or the bot lost access to it
- **THEN** the bot sends the reminder to the user by DM

### Requirement: Reminders survive restarts
Reminders MUST be kept across bot restarts. Reminders that came due while the bot was offline SHALL be delivered once the bot is back online.

#### Scenario: Bot was offline at the due time
- **WHEN** a reminder came due while the bot was offline
- **THEN** it is delivered shortly after the bot comes back online
