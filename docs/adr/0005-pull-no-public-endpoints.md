# ADR-005: Pull from outside services; no public endpoints

Status: Accepted
Date: 2026-09-30

## Context
Stripe, Tally and email replies can push updates through webhooks, but every webhook is a public URL to secure and monitor.

## Decision
`sync` and `feedback` pull from Stripe, Tally and the Gmail API every hour.

## Consequences
Nothing to attack from outside, and no missed webhook to debug. Updates arrive up to an hour late, which is fine for a weekly product.

## Rejected alternatives
- Webhooks from Stripe and Tally: each needs a public endpoint.
- Postmark inbound email: needs a public endpoint.
