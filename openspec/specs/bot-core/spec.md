# bot-core Specification

## Purpose

How FriendlyBot starts, registers its slash commands, and behaves across every command: the shared /ping and /help commands, error replies, and mention safety.

## Requirements

### Requirement: Startup requires a bot token
The bot SHALL read its Discord token from the `DISCORD_TOKEN` setting (environment or `.env` file) and MUST refuse to start, with a message explaining how to provide the token, when the token is missing or still the example placeholder.

#### Scenario: Token missing
- **WHEN** the bot is started without `DISCORD_TOKEN` set
- **THEN** it exits without connecting and tells the user to copy `.env.example` to `.env` and paste the token in

#### Scenario: Placeholder token
- **WHEN** `DISCORD_TOKEN` is still `paste-your-token-here`
- **THEN** the bot exits with the same message instead of trying to log in

### Requirement: Slash command registration
The bot SHALL register all of its slash commands with Discord at startup. When a test server ID is configured in `GUILD_ID`, the bot SHALL register the commands to that server only and MUST remove its global commands, so each command appears exactly once. When no test server is configured, the bot SHALL register the commands globally.

#### Scenario: Test server configured
- **WHEN** the bot starts with `GUILD_ID` set
- **THEN** every command is available in that server immediately
- **AND** no global copies of the commands remain, so nothing is listed twice

#### Scenario: No test server configured
- **WHEN** the bot starts with `GUILD_ID` empty
- **THEN** the commands are registered globally and become available in every server the bot is in

### Requirement: No privileged intents
The bot MUST work without any privileged gateway intents (members, presence, message content), so no extra switches need to be enabled in the Discord Developer Portal.

#### Scenario: Fresh bot application
- **WHEN** the bot runs with an application that has every privileged intent turned off
- **THEN** it connects and all commands work

### Requirement: Presence
The bot SHALL show "Playing /help" as its status once it is connected.

#### Scenario: Bot comes online
- **WHEN** the bot finishes connecting
- **THEN** its status reads "Playing /help"

### Requirement: Ping command
The `/ping` command SHALL reply publicly with "Pong!" and the bot's current connection latency in milliseconds.

#### Scenario: Checking the bot is alive
- **WHEN** a user runs `/ping`
- **THEN** the bot replies with "Pong!" and the latency, for example "Pong! 🏓 42 ms"

### Requirement: Help command
The `/help` command SHALL reply privately (visible only to the caller) with every available command and its description, grouped by feature area (General, Gaming, Study). The list MUST be built from the commands the bot actually has, so new commands appear without editing the help text.

#### Scenario: Viewing help
- **WHEN** a user runs `/help`
- **THEN** they privately see each feature area with its commands, including subcommands such as `/todo add`

#### Scenario: A new command is added
- **WHEN** a developer adds a new command to a feature area and restarts the bot
- **THEN** `/help` lists it without any change to the help command itself

### Requirement: Error replies
When a command cannot run, the bot SHALL reply privately to the caller with a short explanation and MUST NOT expose internal error details in Discord. Unexpected errors SHALL be written to the bot's log.

#### Scenario: Server-only command used in DMs
- **WHEN** a user runs a server-only command in a direct message
- **THEN** the bot privately replies "That command only works in a server."

#### Scenario: Unexpected failure
- **WHEN** a command fails because of an unexpected error
- **THEN** the caller privately sees a generic "Something went wrong" message
- **AND** the full error is written to the log

### Requirement: Mention safety
Messages sent by the bot MUST NOT ping `@everyone`, `@here`, or roles, even when they include text typed by users. Mentions of individual users SHALL still notify those users.

#### Scenario: User text contains @everyone
- **WHEN** a user puts `@everyone` in an LFG note, to-do item, or reminder
- **THEN** the bot's message shows the text but nobody is pinged by it

#### Scenario: Pinging a user
- **WHEN** the bot mentions a specific user (for example when a reminder is due)
- **THEN** that user is notified
