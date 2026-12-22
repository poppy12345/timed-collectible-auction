# auction-extension Specification

## Purpose

Extend the current deadline for qualifying late bids.

## Requirements

### Requirement: Extend the current deadline
For each accepted bid with more than zero and at most 30,000 ms remaining, the server SHALL add 30,000 ms to the stored deadline in the bid transaction.

#### Scenario: E1 Check the exact threshold
- **WHEN** independent valid bids are tested at 30,001, 30,000 and 1 ms remaining
- **THEN** the first leaves the deadline unchanged and the latter two each add exactly 30 seconds

#### Scenario: E2 Re-evaluate after extension
- **GIVEN** a deadline of 12:05:00 UTC
- **WHEN** valid bids from alternating users arrive at 12:04:40, 12:04:41 and 12:05:20 UTC
- **THEN** the deadlines after each bid are 12:05:30, 12:05:30 and 12:06:00 UTC respectively

#### Scenario: E3 Reject or roll back a late bid
- **WHEN** a bid fails validation or its transaction rolls back inside the extension window
- **THEN** it creates no bid, extension, reward or success notification
