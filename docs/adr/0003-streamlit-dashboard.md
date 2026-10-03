# ADR-003: Streamlit for the dashboard

Status: Accepted. The password is superseded by ADR-030 (owner-only Google sign-in)
Date: 2026-09-30

## Context
The dashboard has one user, the founder, and needs tables, charts, buttons and forms.

## Decision
Build it in Streamlit, in Python, protected by one password stored as a secret.

## Consequences
No separate frontend or second language. Not suitable for a customer-facing app; a customer portal would need its own ADR.

## Rejected alternatives
- A React frontend with an API: twice the code.
- Internal-tool builders such as Retool: monthly cost, logic outside the codebase.
