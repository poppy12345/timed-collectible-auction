# xp-administration Specification

## Purpose

Let a demo administrator change the XP earned per accepted bid and keep an append-only audit trail of every change.

## Requirements

### Requirement: Change the XP per accepted bid
A seeded administrator SHALL be able to set the XP earned per accepted bid to a whole number from 0 to 1,000 with `PUT /api/admin/xp-rule`, giving an `admin_id` and a reason. The latest committed value SHALL be the rule in force and SHALL appear as `xp_per_bid` in every auction snapshot.

#### Scenario: A1 Administrator raises the reward
- **GIVEN** the seeded rule of 10 XP per bid
- **WHEN** admin_1 sets 25 XP with the reason "Weekend promotion"
- **THEN** the server returns 200 with 25 XP as the current value and the new change at the top of the trail
- **AND** the auction snapshot reports `xp_per_bid` as 25

#### Scenario: A2 Invalid value or reason
- **WHEN** the XP value is missing, negative, fractional, a string, a boolean or above 1,000, or the reason is missing, blank or longer than 200 characters
- **THEN** the server returns 422 INVALID_XP_RULE naming the field
- **AND** the value in force and the audit trail are unchanged

#### Scenario: A3 Caller is not an administrator
- **WHEN** the request names an unknown ID or a demo bidder such as user_1
- **THEN** the server returns 403 ADMIN_REQUIRED with field admin_id
- **AND** the value in force and the audit trail are unchanged

#### Scenario: A4 Value already in force
- **WHEN** an administrator submits the value that is already in force
- **THEN** the server returns 200 without adding an audit entry

### Requirement: Audit every XP rule change
Each change SHALL append one entry with the new and previous values, the administrator, the reason and the server time, committed together with the new value. Entries SHALL NOT be edited or deleted until the demo is reseeded. Each accepted bid SHALL reference the entry in force when it was accepted. `GET /api/admin/xp-rule` SHALL return the value in force and every entry, newest first.

#### Scenario: A5 Read the audit trail
- **GIVEN** a fresh seed
- **WHEN** admin_1 changes the reward from 10 to 25 XP and then to 15 XP
- **THEN** the trail lists 15 XP (previous 25), 25 XP (previous 10) and the seeded 10 XP entry, which has no previous value and no administrator
- **AND** each entry shows its reason and the UTC time of the change

#### Scenario: A6 Concurrent changes
- **WHEN** several changes to different values race
- **THEN** each change is recorded once in commit order
- **AND** each entry's previous value equals the value of the entry before it and the value in force equals the newest entry

#### Scenario: A7 Audit write fails
- **GIVEN** an injected failure when the audit entry is inserted
- **WHEN** an administrator changes the reward
- **THEN** the server returns 500 INTERNAL_ERROR without database details
- **AND** the value in force and the audit trail are unchanged

#### Scenario: A8 Trace a bid's reward
- **GIVEN** a bid accepted under the seeded 10 XP entry
- **WHEN** admin_1 changes the reward to 25 XP and back to 10 XP, with a bid accepted after each change, and the worker catches up
- **THEN** each bid references the entry in force when it was accepted, so the two 10 XP bids lead to different reasons
- **AND** each bidder gains the value of the entry the bid references
