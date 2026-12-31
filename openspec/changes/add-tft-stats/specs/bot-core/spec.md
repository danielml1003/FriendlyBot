# Spec Delta

## MODIFIED Requirements

### Requirement: Help command
The `/help` command SHALL reply privately (visible only to the caller) with every available command and its description, grouped by feature area (General, Gaming, Study, TFT). The list MUST be built from the commands the bot actually has, so new commands appear without editing the help text.

#### Scenario: Viewing help
- **WHEN** a user runs `/help`
- **THEN** they privately see each feature area with its commands, including subcommands such as `/todo add` and `/tft profile`

#### Scenario: A new command is added
- **WHEN** a developer adds a new command to a feature area and restarts the bot
- **THEN** `/help` lists it without any change to the help command itself
