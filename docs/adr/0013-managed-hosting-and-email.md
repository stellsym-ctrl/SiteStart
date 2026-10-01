# ADR-013: Managed services for hosting and email

Status: Accepted
Date: 2026-09-30

## Context
One person runs the business; server and mail maintenance would take time away from customers.

## Decision
Render hosts the dashboard and the hourly job. Postmark sends email from your verified domain. Replies go to replies@yourdomain in Google Workspace, read through the Gmail API.

## Consequences
About $35–105 a month in total, with no servers to patch and good email delivery. Moving off one of these means changing one file in `integrations/` and the deploy settings.

## Rejected alternatives
- A self-managed server.
- Sending through Gmail directly: sending limits, weaker delivery.
- Postmark inbound email: needs a public endpoint (see ADR-005).
