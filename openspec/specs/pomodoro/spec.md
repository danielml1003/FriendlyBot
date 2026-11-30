# pomodoro Specification

## Purpose

A per-user focus timer for studying: alternating focus and break periods over one or more rounds, with reminders in the channel and focus time recorded for study stats.

## Requirements

### Requirement: Starting a timer
The `/pomodoro start` command SHALL start a focus timer for the caller with a focus length (1–180 minutes, default 25), a break length (1–60 minutes, default 5), and a number of rounds (1–8, default 1). It SHALL publicly announce the focus length, the number of rounds when more than one, and when the focus period ends. Each user MUST have at most one running timer.

#### Scenario: Default timer
- **WHEN** a user runs `/pomodoro start`
- **THEN** a 25-minute focus timer starts and the bot announces that the user is focusing for 25 min and when it ends

#### Scenario: Timer already running
- **WHEN** a user with a running timer runs `/pomodoro start` again
- **THEN** the bot privately tells them to use `/pomodoro status` or `/pomodoro stop`, and no second timer starts

### Requirement: Round and break notifications
The timer SHALL post its notifications, mentioning the user, in the channel where it was started. After each focus period except the last, it SHALL announce the break and when work resumes, and after the break it SHALL announce the next round. After the last focus period it SHALL announce that the user is done, with the total focus time. If the bot cannot post in that channel, the timer MUST keep running and skip the message silently.

#### Scenario: Multi-round timer
- **WHEN** a user starts `/pomodoro start focus:25 break:5 rounds:2` and lets it run
- **THEN** after 25 minutes the bot says round 1/2 is done and to take a 5-minute break
- **AND** after the break it says round 2/2 has started
- **AND** after the second focus period it says they're done with "50m" of focus

### Requirement: Recording focus time
Each completed focus period SHALL be recorded as one study session of its length for the server where the timer was started. Time from break periods MUST NOT be recorded.

#### Scenario: Finished timer is recorded
- **WHEN** a two-round 25-minute timer finishes
- **THEN** two 25-minute study sessions are recorded for that user in that server

### Requirement: Timer status
The `/pomodoro status` command SHALL privately show whether the caller is focusing or on a break, the current round out of the total, and when the current period ends; or say that no timer is running.

#### Scenario: Checking a running timer
- **WHEN** a user in round 1 of 3 runs `/pomodoro status`
- **THEN** they privately see "Focusing — round 1/3" and when the period ends

#### Scenario: No timer
- **WHEN** a user with no timer runs `/pomodoro status`
- **THEN** they are privately told to start one with `/pomodoro start`

### Requirement: Stopping early
The `/pomodoro stop` command SHALL end the caller's timer immediately and reply privately. When stopped during a focus period, the whole minutes already focused SHALL be recorded as a study session if there is at least one; nothing extra SHALL be recorded when stopped during a break. A new timer MUST be able to start right after stopping.

#### Scenario: Stopping mid-focus
- **WHEN** a user stops their timer 12 minutes into a focus period
- **THEN** the timer ends and a 12-minute study session is recorded

#### Scenario: Stopping within the first minute
- **WHEN** a user stops their timer less than a minute into a focus period
- **THEN** the timer ends and nothing is recorded

#### Scenario: Restarting straight away
- **WHEN** a user stops their timer and immediately starts a new one
- **THEN** the new timer runs normally

### Requirement: Timers do not survive restarts
Running timers MUST NOT be expected to survive a bot restart; a restart ends them without further notifications. Focus time already recorded SHALL be kept.

#### Scenario: Bot restarts mid-timer
- **WHEN** the bot restarts while a user's timer is running
- **THEN** the timer is gone and no more notifications are sent for it
