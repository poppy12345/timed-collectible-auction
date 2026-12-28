# realtime-updates Specification

## Purpose

Keep open clients converged on committed auction state and recover missed notifications.

## Requirements

### Requirement: Converge on committed auction state
Open clients SHALL refresh after a committed change and recover from dropped notifications without a manual page reload.

#### Scenario: R1 Another window bids
- **WHEN** the first window places an accepted late bid
- **THEN** the second shows the new price, history, minimum and extended timer without reloading
- **AND** refreshing the view never submits a bid on the user's behalf

#### Scenario: R2 Reconnect after missing events
- **WHEN** a window disconnects during a bid and reconnects
- **THEN** the page refreshes from the authoritative snapshot, clears the reconnecting indicator and shows each bid once
- **AND** a missed notification on a healthy connection is reconciled by the next periodic refresh

#### Scenario: R3 Delayed response
- **WHEN** an older snapshot arrives after a newer bid was displayed
- **THEN** the page retains the newer price, history and deadline

#### Scenario: R4 Cross-thread delivery
- **WHEN** the synchronous bid handler and dedicated XP thread each commit
- **THEN** both schedule notifications on the event loop and the client refreshes the price and XP
- **AND** a closed stream or unavailable hub cannot reverse a commit or turn a successful bid into an error

#### Scenario: R5 Administrator changes the XP rule
- **WHEN** an administrator commits a new XP per bid while auction pages are open
- **THEN** every open auction stream signals a refresh and the pages show the new value without reloading
- **AND** a rejected request or a value already in force sends no signal
