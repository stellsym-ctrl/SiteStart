# ADR-020: A license is active when its CSLB status is CLEAR and it hasn't expired

Status: Accepted
Date: 2026-09-30

## Context
A lead needs a contractor whose license is active in the CSLB list (ADR-008). The CSLB License Master includes licenses that are currently renewed and licenses that have expired but can still be renewed. Cancelled and revoked licenses are not in the file.

Each license has a `PrimaryStatus`. It is `CLEAR` for 94% of licenses, and the rest are one of 20 kinds of suspension, such as `Contr Bond Susp` or `Work Comp Susp`. Each license also has an `ExpirationDate`, and a `SecondaryStatus` for pending matters such as `WC Susp Pending`.

## Decision
A license is active when its `PrimaryStatus` is `CLEAR` and its `ExpirationDate` is on or after the date of the run, in Pacific time. When the license is in the file but not active, `match` excludes the permit with the reason "license" plus the status (for example "license Work Comp Susp"), or "license expired". When the license is not in the file, the permit goes on Hold, as the design says. `SecondaryStatus` is ignored.

## Consequences
Suspended and expired licenses never reach a customer. In the week of Sep 20–26, 2026, this excluded 1 of 171 contractors. Because the CSLB snapshot can be up to a week old, the Review tab's license spot-check still catches changes made since the download.

## Rejected alternatives
- **`PrimaryStatus` alone:** an expired license would count as active, even though it can't be used for new work until it is renewed.
- **Also excluding pending secondary statuses:** those licenses are still valid on the day of the run.
