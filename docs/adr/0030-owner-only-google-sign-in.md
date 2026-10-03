# ADR-030: Owner-only Google sign-in for the dashboard

Status: Accepted
Date: 2026-10-02

## Context
ADR-003 protects the dashboard with one shared password. A password can be guessed or leaked, can't be ended on one device without changing it everywhere, and never expires. The dashboard shows customer emails and approves the lists that paying customers receive (ADR-006), so a leaked password exposes both. For now the dashboard has one user, the owner. Invites, roles and emailed sign-in codes wait until a second person needs access and Postmark is sending; they get their own ADR before any of that is built.

## Decision
- **Sign-in:** Google OpenID Connect, authorization code flow with PKCE, a `state` and a `nonce`. The only scopes are `openid` and `email`; `profile` is never requested, so Google never sends a name.
- **Who:** only the Google account whose email equals `OWNER_EMAIL`, compared in lowercase. The ID token must have a valid signature from Google's published keys, issuer `https://accounts.google.com` or `accounts.google.com`, audience `GOOGLE_CLIENT_ID`, an unexpired `exp`, `email_verified` true, and the sign-in's `nonce`.
- **Anyone else** sees "This account doesn't have access." Nothing about that account is stored or logged.
- **Sessions are server-side,** in a new `sessions` table (the 12th): a keyed hash of the session id (HMAC-SHA256 with `SESSION_SECRET`), `created_at`, `expires_at` (12 hours later) and `revoked_at`. The raw id lives only in the cookie, which is `Secure`, `HttpOnly` and `SameSite=Lax`. Signing out sets `revoked_at`, so a copied cookie stops working at once. The table stores no email, since only the owner can have a session.
- **Where the code lives:** Google calls in `integrations/google_signin.py`; sign-in and sessions in `dashboard/auth.py`; the `sessions` table is owned by `dashboard/repository.py` (ADR-012). The framework (ADR-003, or its replacement) only adds the routes and sets the cookies.
- **Settings:** `OWNER_EMAIL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` and `SESSION_SECRET` (at least 32 characters) replace `DASHBOARD_PASSWORD`.
- **Google OAuth client:** type Web application; consent screen External, left in Testing with the owner's Gmail as the only test user. Redirect URI `http://localhost:<port>/auth/callback` for now; the Render URL is added in Stage B.
- **New dependency:** PyJWT with its crypto extra, to check the token's signature. Google's keys are fetched with the HTTP client the other integrations use.
- **Names:** none are received or stored, so the rule against personal names in the database (ADR-010, ADR-019) needs no exception.
- **Later:** when multiple users arrive, a sign-in by `OWNER_EMAIL` while no Owner exists creates the first Owner; after that, access comes only from the users table. There is no create-owner script.

This supersedes only ADR-003's password line. Streamlit-or-not stays with ADR-003 and its possible replacement.

## Consequences
No password to share or leak, and Google's own protections (two-step verification, suspicious sign-in checks) guard the account. Signing out really ends a session. Signing in depends on Google: if Google is down, the dashboard can't be opened, but the pipeline and the command-line tools still run. Changing `SESSION_SECRET` signs everyone out. The Google client must list every address the dashboard runs at. The callback is a page of the dashboard itself, not a webhook, so ADR-005 still holds. A sessions row is added per sign-in, about one a day.

## Rejected alternatives
- **Keep the shared password:** no expiry, no way to end one session, and a single leak exposes customer data.
- **A signed cookie with no server-side record** (what many frameworks' built-in sign-in does): signing out can't stop a copied cookie before it expires.
- **Emailed sign-in codes now:** they need Postmark, which arrives in November.
- **Multiple users and roles now:** nobody else needs access before the first sale, and the work (about 10 hours) would put the first list on Oct 26 at risk.
- **A hosted sign-in service (Auth0, Clerk, Supabase Auth):** another account store and vendor for one person, and the server would still need its own session check.
- **Google's `google-auth` library:** it fetches keys through its own HTTP stack, outside the integrations' client and their offline tests.
