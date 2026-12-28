# auction-view Specification

## Purpose

Present auction details, bid entry and the deadline to collectors.

## Requirements

### Requirement: Auction detail and bid entry
The page SHALL show the image, title, grade, seller, current price, bid history, live countdown, minimum next bid and a form for the selected demo bidder.

#### Scenario: V1 Open an auction without bids
- **WHEN** a collector opens the seeded auction
- **THEN** the page shows the graded card, seller, Rp 950.000 labeled as the starting price, an empty history and a minimum of Rp 950.000
- **AND** a missing image leaves readable item identification and usable controls

#### Scenario: V2 Submit a bid
- **WHEN** a collector submits an amount
- **THEN** the form prevents duplicate clicks while awaiting the result
- **AND** success shows the highest bid and history newest first, while a same-price conflict explains who got there first and shows the new minimum
- **AND** the current leader sees a leading indicator and disabled bid controls until another user takes the lead

### Requirement: Visible deadline
The countdown SHALL visibly enlarge during the final five seconds and adapt to a revised deadline.

#### Scenario: V3 Enter and exit the urgent state
- **WHEN** remaining time crosses from 5,001 ms to 5,000 ms
- **THEN** the countdown enlarges without obscuring the form, including on mobile
- **AND** an extension above five seconds restores normal size
- **AND** at zero the timer stops, bidding pauses and the page checks the server before displaying the winner or an unsold result
- **AND** a polite live region announces the final five seconds once per deadline, never every tick, and reduced motion keeps the enlarged text without animation

#### Scenario: V4 Server still active at local zero
- **WHEN** the expiry check returns ACTIVE with 230 ms left and the same deadline
- **THEN** the page recalibrates and schedules another check just after the remaining interval, even without a stream event
- **AND** it confirms the result without waiting for the 15-second fallback or running a tight request loop

#### Scenario: V5 Recover after a missed extension
- **WHEN** an expiry check returns ACTIVE with a later deadline
- **THEN** the timer resumes, stale expiry checks are cancelled and eligible bidders can submit again

### Requirement: Show the XP reward
The bid form SHALL show the XP per bid in force for a bidder who is not leading and SHALL update after a rule change without a page reload.

#### Scenario: V6 Reward follows the rule
- **GIVEN** the XP per bid is set to 25
- **WHEN** a bidder who is not leading views the auction
- **THEN** the form says a successful bid earns +25 XP
- **AND** with the rule at 0 the form says bids currently earn no XP
