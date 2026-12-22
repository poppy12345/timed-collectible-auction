# bidding-engine Specification

## Purpose

Validate and serialize bids, return stable failures and provide coherent auction results.

## Requirements

### Requirement: Authoritative bid validation
The server SHALL validate the bidder, auction, deadline and integer IDR amount for every POST to `/api/auctions/{id}/bids`. A rejection SHALL leave bids, deadline and XP unchanged.

#### Scenario: B1 First and subsequent minimums
- **GIVEN** a starting price of 950,000 and an increment of 50,000
- **WHEN** the first offer is 949,999
- **THEN** the server returns 409 BID_TOO_LOW with a minimum of 950,000
- **AND** a bid of exactly 950,000 returns 201 and sets the next minimum to 1,000,000
- **AND** another bidder offering 999,999 is rejected while 1,000,000 is accepted

#### Scenario: B2 Invalid input or identity
- **WHEN** the amount is missing, nonpositive, fractional, a string, a boolean or above 1,000,000,000,000 IDR
- **THEN** the server returns 422 INVALID_BID with field amount
- **AND** a well-formed request for an unknown auction or unknown bidder returns 404

#### Scenario: B3 Expired auction
- **WHEN** the server checks time at or after the deadline, including after waiting for another writer
- **THEN** it returns 409 with AUCTION_ENDED even if the browser still shows time remaining

### Requirement: Serialized acceptance
The server SHALL validate competing bids against committed state under a database write transaction.

#### Scenario: B4 Concurrent equal bids
- **GIVEN** two distinct bidders and an active, empty auction starting at 950,000
- **WHEN** both submit 1,000,000 concurrently
- **THEN** exactly one receives 201 and the other receives 409 BID_ALREADY_PLACED explaining that another bidder already placed that amount and the new minimum is 1,050,000
- **AND** exactly one bid is stored and only its bidder eventually earns 10 XP

#### Scenario: B5 Concurrent unequal bids
- **GIVEN** two distinct bidders, an empty auction, ample time and an increment of 50,000
- **WHEN** bids of 1,000,000 and 1,050,000 race
- **THEN** the final price is 1,050,000 and accepted amounts strictly increase in commit order
- **AND** the lower bid succeeds only if it enters the transaction first

#### Scenario: B6 Current leader tries to extend the auction
- **GIVEN** the leader holds a bid of 1,000,000 with four seconds left
- **WHEN** the same user submits 1,050,000
- **THEN** the server returns 409 ALREADY_LEADING with no new bid, extension or additional XP
- **AND** once a different user bids 1,050,000 the original user may bid 1,100,000

### Requirement: Stable failure responses
The API SHALL return a structured error with code, public message and nullable field on every failed JSON request.

#### Scenario: B7 Validation, contention and unexpected errors
- **WHEN** a malformed body, an exhausted database lock wait or an unexpected pre-commit failure occurs
- **THEN** return 422 INVALID_BID, 503 AUCTION_BUSY or 500 INTERNAL_ERROR respectively
- **AND** field is null when no input field applies and the response contains no framework details, SQL or stack traces

### Requirement: Coherent snapshot and result
The auction GET SHALL read one consistent database snapshot and derive the closing result at server time.

#### Scenario: B8 Concurrent read and final outcome
- **WHEN** a writer commits between the auction and bid queries in a GET
- **THEN** the response never mixes the old deadline with a new bid
- **AND** an active snapshot has no winner, an ended sale identifies the highest bidder, and an ended empty auction is UNSOLD with no winner or price
- **AND** both ended states have no next minimum
