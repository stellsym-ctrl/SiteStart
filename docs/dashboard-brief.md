# Dashboard brief

Written 2026-10-02 · Status of the build, and the facts and open questions for designing the
dashboard (Stage B and C). Read alongside [design.md](design.md) (the dashboard section),
[technical-handoff.md](technical-handoff.md) and the ADRs in [adr/](adr/README.md).

## Part 1: What has been built

**Stage A's pipeline is complete.** One command turns the week's city permits into a draft lead
list and files for each customer, and a full-pipeline test runs it end to end on saved data.
298 offline tests pass, plus 4 opt-in live checks, and CI runs on every push.

### Foundations
- **Repository skeleton:** feature folders, import rules enforced in CI (ADR-012), and a layout
  test.
- **28 ADRs.** ADR-014 to ADR-028 were made during the build. ADR-014 is still Proposed, and
  ADR-007 is superseded by ADR-018.
- **`core/`:** config, Postgres connections, the Pacific-time clock and Sunday-to-Saturday weeks,
  the 12 tables, and the settings store. The settings store holds the draft categories and the
  labelling instruction as defaults. `Outcome` is what every program returns: counts, flags
  (which turn a run amber) and notes.
- **Database:** 3 migrations; tests run against real Postgres in CI.

### Outside-service clients (`integrations/`)
- **DataSF:** permits by date range and contractor contacts, with paging, retries and a check that
  the columns we use still exist.
- **CSLB:** streams the 78 MB license file. It treats the early-morning empty file as temporary
  and retries.
- **Claude:** `claude-haiku-4-5`, with answers limited to the category list plus Other, and
  refusal and outage handling.

### The Sunday programs, in run order (ADR-027)

| Program | What it does | Week of Sep 20–26, real data |
| --- | --- | --- |
| `collect` | Pulls the batch week plus the 4 weeks before it (ADR-022) and replaces the CSLB snapshot, keeping one up to 14 days old if CSLB fails (ADR-023) | About 330 permit rows; 243k licenses; 25 seconds |
| `match` | Sorts each permit into Lead, Waiting, Hold or Excluded, with a reason | 121 Lead, 4 Waiting, 0 Hold, 172 Excluded |
| `enrich` | Adds the address, contractor name, phone and type, 52-week activity and issue date, and merges duplicates | 6 merges, leaving 112 leads |
| `label` | Keyword rules, then Claude for the summaries and the remaining categories (ADR-028) | 63 categorized by rules; Claude waits for an API key |
| `build_lists` | One Draft list per Trial or Active customer, up to 25 leads, written as Excel, CSV and an email table | 3 test customers: 25, 7 and 6 leads |

### Commands and scripts
- **`python -m sitestart.scheduler.run_week`:** runs the sequence and records each run.
- **`scripts/backfill_history.py`:** 3 years of history in 4 minutes.
- **`scripts/load_customers.py`:** loads customers from a CSV.
- **`python -m sitestart.scheduler.mark_sent`:** marks lists sent after you email them by hand.

## Part 2: What is left

**Stage A (due Oct 23)**
- **The first live run (rest of A9).** It needs a Supabase project, an Anthropic API key and
  real customers. The full-pipeline test is done.

**Stage B (due Nov 15)**
- **`run_hourly`:**
  - decides what's due in Pacific time;
  - retries `collect` until Sunday 11 p.m.;
  - runs the send window;
  - must be tested across the Nov 1 daylight saving change.
- **`check`:** flags lists, marks each Ready or Needs review, and picks 5 random leads for the
  spot-check. The flags are:
  - fewer than 5 leads;
  - a missing phone;
  - an inactive license;
  - a category not on the list;
  - a lead outside the customer's ZIP codes;
  - a lead already sent.
- **`send`:** the Monday 6:30 a.m. reminder, Postmark sending from 7 a.m., and Skipped on Tuesday
  at 7 a.m.
- **`sync`:** Stripe and Tally.
- **`health`:** alerts on failures, lead-count drops and missing DataSF columns.
- **Dashboard:** the This week, Review, Customers and Settings tabs.
- **Deployment:** Render, plus Postmark domain verification.
- **Two gaps to settle first:** where unmatched Tally responses live (needs an ADR), and the CSLB
  download hour, which depends on when CSLB's morning gap starts.

**Stage C (due Dec 18):** `feedback` (the Gmail inbox), the Leads and Replies tabs, label
corrections feeding Claude, and the lead-count trend.

**Open on the founder's side:** a response to PermitSF, edits to the categories
([categories.md](categories.md)), the API key, Supabase, real customers, accepting ADR-014, and
the lawyer's sign-off (ADR-010).

## Part 3: Notes for brainstorming the dashboard

### 3.1 What the design fixes (ADR-003, ADR-006)
- Streamlit, in Python, for one user: the founder. Sign-in is now owner-only Google sign-in
  (ADR-030), not a password.
- Six tabs: This week (home), Review, Customers, Leads, Replies and Settings. This week, Review,
  Customers and Settings come in Stage B; Leads and Replies in Stage C.
- Nothing is sent without your approval.
- Time budget: about 15 minutes plus 1 minute per list each week, roughly 35 minutes at 20
  customers.

### 3.2 The week the dashboard has to fit (Pacific time)

| When | What happens | What you do on the dashboard |
| --- | --- | --- |
| Sunday 5 a.m. | `collect` through `check` run, about 10 minutes | – |
| Sunday after 6 a.m. | Draft lists are ready | Spot-check 5 leads, fix flagged lists, approve |
| Monday 6:30 a.m. | Reminder email if any list isn't approved | Approve or skip |
| Monday from 7 a.m. | `send` emails approved lists, including ones approved later that day | – |
| Monday and Tuesday | Replies arrive (Stage C) | Tag each one, about 5 minutes |
| Tuesday 7 a.m. | Unapproved lists become Skipped | – |
| Any time | `health` emails about problems | Fix the cause, then rerun the program |

### 3.3 Typical weekly volumes (week of Sep 20–26)
- **Permits:** about 300 issued, Monday to Friday only.
- **Leads:** about 112 after merging. About 6 merge groups cover 15 permits.
- **Waiting:** 4–11. **Hold:** 0–2.
- **Labelling:** keyword rules categorize 56–67% of leads; Claude does the rest.
- **List size:** up to 25 per customer. Narrow ZIP filters often give fewer than 5.
- **Contractor activity per lead:** median 8.5 permits a year, up to 143.
- **Runs:** 5 or 6 programs every Sunday. In Stage B/C, `sync` and `feedback` also run hourly,
  which adds about 170 runs a week.

### 3.4 The design's tabs, and what data already exists for each

**This week (home)**
- **Shows:**
  - leads found, lists awaiting approval, paying customers and monthly revenue;
  - Needs attention;
  - each program's last run (green, amber or red);
  - lead count against the last 8 weeks.
- **Actions:** open an attention item; rerun a failed program.
- **Data already there:**
  - `runs`: program, week, status, counts, flags, error;
  - `leads` by status and week;
  - `customers.monthly_amount`, filled by Stripe sync in Stage B.
- **Not stored:** run notes, such as each merge and each Hold permit, are printed only. Hold
  permits are still in `leads`.

**Review**
- **Shows:** the 5 spot-check leads with permit and license links; one card per list with its
  flags; leads on Hold.
- **Actions:** approve a list, approve all Ready lists, skip a list, remove leads from a list,
  resolve a Hold.
- **Data already there:**
  - `lists`: status, flags, approved and sent times;
  - `list_items`: the leads on each list, in order;
  - each lead's fields;
  - the permit page link,
    `https://dbiweb02.sfgov.org/dbipts/default.aspx?page=Permit&PermitNumber=<number>`.
- **Gaps:** where the spot-check picks are stored, and what resolving a Hold means.

**Customers**
- **Shows:** status, plan, monthly amount, last list sent, last reply.
- **Actions:** edit filters and excluded contractors, see past lists, pause or resume.
- **Data already there:** `customers` holds name, emails, status, Stripe status, plan, monthly
  amount, ZIP codes, categories, minimum value, contractor type and excluded licenses.

**Leads (Stage C)**
- **Shows:** every lead ever found, searchable; Waiting permits; each contractor's permit
  history.
- **Actions:** correct a category or summary; the correction is saved as an example for Claude.
- **Data already there:**
  - `leads`: status, reason, merged permits, `label_source` (rules or Claude), activity;
  - 3 years of `permits` and `contacts` for contractor history;
  - the `label_examples` table.

**Replies (Stage C)**
- **Shows:** replies newest first, matched to customer and list; tag totals for the week.
- **Actions:** tag a reply.
- **Data already there:** the `replies` table, with tag, Gmail id and sender.

**Settings**
- **Shows and edits:** category list, AI instruction, default minimum value, email template and
  alert email address.
- **Data already there:** the `settings` table and its defaults.

**Needs attention** combines:
- lists in Needs review;
- Hold leads;
- Skipped lists;
- untagged or unmatched replies;
- unmatched Tally responses;
- failed runs;
- failed card payments, meaning `stripe_status` is `past_due`.

### 3.5 Things built since the design that the dashboard should show
- **Run flags:**
  - CSLB snapshot kept, and from which date (ADR-023);
  - Claude unavailable, with how many leads are waiting for a summary;
  - Claude declined some leads;
  - leads Claude couldn't label.
- **Merged leads:** one lead can stand for several permits. Show the permit numbers, and that the
  value is a sum (ADR-026).
- **Lead reasons:** the reason each permit is Excluded, Waiting or on Hold, such as
  "owner-builder", "value under $25,000" and "no contractor after 4 weeks".
- **Label source:** whether rules or Claude chose the category, which helps decide what to
  spot-check.
- **Unlabelled leads:** customers who filter by category miss them, so they belong in Needs
  attention.
- **Contractor names:** tidied from CSLB's capitals by a rule, and some acronyms come out wrong
  ("Wci-GC Inc"). An override may be worth having.
- **PermitSF loss:** lead count by category over time would show categories draining away (see
  [data-sources.md](data-sources.md)).

### 3.6 Questions to brainstorm

**Review flow**
1. Review list by list, or lead by lead across all lists? A lead often appears on several
   customers' lists.
2. When you remove a lead, should the list refill to 25 from the next-best leads, or stay
   shorter?
3. Can "Approve all Ready" approve lists you haven't opened?
4. What does resolving a Hold mean?
   - entering a corrected license;
   - forcing it to Lead;
   - excluding it.

   Does it need a note? This needs fields that don't exist yet.
5. Should spot-check results be recorded, so you can see whether accuracy holds over time?

**Customers**

6. How are filters edited?
   - **Categories:** a multi-select from Settings.
   - **ZIP codes:** a list or a map.
   - **Excluded contractors:** found by name rather than typed as license numbers.
7. Should editing a filter show a preview of this week's list?
8. Paused versus Stripe status: `sync` sets status from Stripe, but only you set Paused. Which
   wins if Stripe says Active?

**Settings**

9. Renaming a category affects customers' filters, the keyword rules and past leads. Should a
   rename be blocked, migrated, or allowed only for unused categories?
10. Should changing the AI instruction show its effect on a sample of leads before saving?

**This week**

11. Is "rerun a failed program" run from the dashboard, or queued for the next hourly run? A
    25-second `collect` would hold the page.
12. Lead count against 8 weeks: total only, or by category so PermitSF losses show?

**General**

13. Will you use it on a phone? That decides between card and table layouts.
14. Are times shown in Pacific everywhere? The pipeline thinks in Pacific weeks.
15. Is an undo needed, for example to reopen a Skipped list before Tuesday 7 a.m.?

### 3.7 Schema gaps the dashboard will expose
Each needs a migration, and some need an ADR first:
- **Spot-checks:** where the 5 picks and their results live.
- **Hold resolutions:** how each was resolved, and when.
- **Unmatched Tally responses.**
- **Paused status:** whether you set it or Stripe did.
- **Optional:** a dismissal state for Needs attention items (otherwise they disappear only when
  the cause is fixed).
- **Optional:** stored run notes, if the dashboard should show each run's merges and Holds.

### 3.8 Streamlit constraints to design around
- **Reruns:** every click reruns the page script. Long actions need care, and edits are best done
  in forms with a save button.
- **Editable tables:** `st.data_editor` suits removing leads from a list or tagging replies.
- **Navigation:** a multipage app or tabs both fit the design's six tabs.
- **Sign-in:** owner-only Google sign-in with server-side sessions (ADR-030). There's one user,
  so no record of who did what until multiple users get their own ADR.
- **Performance** isn't a concern at this size: hundreds of leads a week and under 100
  customers.
