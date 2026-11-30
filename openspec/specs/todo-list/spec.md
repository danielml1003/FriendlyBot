# todo-list Specification

## Purpose

A private, personal to-do list for each user that works in any server or in DMs and is kept across bot restarts.

## Requirements

### Requirement: Private personal list
Each user SHALL have one to-do list, shared across every server and DMs. All `/todo` replies MUST be private (visible only to that user), and the list MUST be kept across bot restarts.

#### Scenario: Same list everywhere
- **WHEN** a user adds an item in one server and runs `/todo list` in another server
- **THEN** they see the item they added

#### Scenario: Others can't see it
- **WHEN** a user runs any `/todo` command
- **THEN** only that user can see the bot's reply

### Requirement: Adding items
The `/todo add` command SHALL add an item of 1–200 characters to the end of the caller's list and confirm it. A list MUST hold at most 25 items; adding to a full list SHALL be refused with a message saying the list is full.

#### Scenario: Adding an item
- **WHEN** a user runs `/todo add task:math homework`
- **THEN** "math homework" is added and the bot confirms it

#### Scenario: List is full
- **WHEN** a user with 25 items runs `/todo add`
- **THEN** nothing is added and they are told the list is full

### Requirement: Listing items
The `/todo list` command SHALL show the caller's items numbered from 1 in the order they were added, with a hint to use `/todo done <number>`. An empty list SHALL produce a message suggesting `/todo add`.

#### Scenario: Viewing the list
- **WHEN** a user with two items runs `/todo list`
- **THEN** they see "1." and "2." followed by the items in the order they added them

### Requirement: Completing items
The `/todo done` command SHALL remove the item with the given number from the caller's list, show it crossed out, and say how many items are left, or that everything is done when none are left. A number that matches no item SHALL be reported without changing the list.

#### Scenario: Finishing an item
- **WHEN** a user with three items runs `/todo done number:2`
- **THEN** the second item is removed and the reply shows it crossed out with "2 to go."

#### Scenario: Finishing the last item
- **WHEN** a user finishes their only remaining item
- **THEN** the reply says that was the last one and everything is done

#### Scenario: Wrong number
- **WHEN** a user runs `/todo done number:5` with only two items
- **THEN** they are told there's no item #5 and the list does not change

### Requirement: Clearing the list
The `/todo clear` command SHALL delete every item in the caller's list and say how many were removed. It MUST NOT affect other users' lists.

#### Scenario: Clearing
- **WHEN** a user with four items runs `/todo clear`
- **THEN** all four are deleted and the reply says 4 items were cleared
