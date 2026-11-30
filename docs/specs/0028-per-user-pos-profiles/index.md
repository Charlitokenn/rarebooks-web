# 0028. Per user POS profiles

**Date**: 2026-11-30
**Status**: In Progress

Decision history (context, options and reasoning) lives in [rationale.md](rationale.md).

## Summary

Today every POS user shares one POS profile, one counter cash account and one open shift, all read from the single Books Pos Settings record. This spec lets each user sell under their own POS profile. A manager lists the allowed users on each profile, the POS picks the profile (asking when a user has several), and the server checks every sale and shift against that list. Each profile has its own open shift and can have its own counter cash account, and every POS invoice records the profile and shift it was sold under. So two shops can sell, count and close at the same time, each from its own stock. A site that never lists any users keeps working exactly as it does today.

## Requirements

**User stories**:
- As a shop owner (Books Manager) with two locations, I want each cashier to sell under their own shop's profile, so each sale takes stock from the right location.
- As a cashier who works at either shop, I want to pick which shop I'm at when I open the POS, and have the tablet remember it.
- As a cashier, I want to open and close my shop's shift without touching the other shop's, so each till counts only its own cash.
- As a Books Manager, I want to see which profile and shift every POS sale came from.
- As a Books Manager, I want a cashier who isn't allowed on a profile to be stopped by the server, not just hidden in the UI.

**Acceptance criteria**:
- **AC-1**: Books Pos Profile has a **Users** table (child DocType Books Pos Profile User, one required `user` Link to User) and an optional **Counter Cash Account** (`cash_account`, a Cash account under Asset, checked like POS Settings' `cash_account`). The same user listed twice on one profile is rejected with "User {0} is listed more than once." A user may be listed on several profiles. Only roles that write Books Pos Profile today (Books Manager, System Manager) can change them.
- **AC-2**: The profiles a user may use (their **allowed profiles**) are:
  - every profile that lists them, when at least one does;
  - otherwise the POS Settings `pos_profile`, or the **default counter** (no profile) when POS Settings has none;
  - for a user who can write Books Pos Settings (a manager, Administrator included), every profile plus the POS Settings one (or the default counter). This wins over the first rule for a manager who is also listed.
  The **default counter** exists only when POS Settings names no profile. Wherever a profile is expected and none is sent (an older client, an API call, a test), the server reads it as POS Settings' `pos_profile`: on invoice save and submit, on shift open, and in `get_open_shift`. `get_pos_profiles` returns each allowed profile's name (`null` for the default counter, shown as "Default counter"), location (`inventory`; POS Settings' `inventory` for the default counter) and open shift (or none).
- **AC-3**: When the POS loads, a user with one allowed profile goes straight to it. A user with several sees a picker listing each profile with its location and whether a shift is open. The pick is remembered in this browser (per user), so a shop's tablet reopens on that shop. A remembered profile that is no longer allowed (or deleted) is dropped and the picker shows again. The POS header shows the current profile's name, and a "Switch profile" action when the user has more than one. The picker works on a phone.
- **AC-4**: The server checks the profile on every POS invoice save and submit, every shift open, close and cancel, and every POS read method that takes a profile. A profile the user isn't allowed to use fails with "You are not allowed to use POS profile {0}.", even when called straight through the API.
- **AC-5**: Each profile (and the default counter) has at most one open shift. Two profiles can each have an open shift at the same time. Opening a second shift for the same profile fails with "A POS shift is already open for {0}." Two users opening the same profile at the same moment get one open shift, not two (the profile row is locked; the default counter locks POS Settings as today). Reopening a shift by cancelling its closing shift takes the same lock and fails while that profile has another open shift. In messages, `{0}` for the default counter is the translated "the default counter".
- **AC-6**: An opening shift stores its `pos_profile` and the `cash_account` in use when it is submitted: the profile's Counter Cash Account, else POS Settings' `cash_account`. The opening journal debits that stored account, and the closing journal credits the account stored on its opening shift. Every cash payment for a POS invoice, including one made after its shift closed, uses the counter account of the invoice's `pos_opening_shift`, else of its profile, else POS Settings'. This covers `_default_payment_account`, `Payment.validate_counter_account` and `_settling_account` in `accounting/payment.py`. The write off account stays POS Settings' `write_off_account` for every profile.
- **AC-7**: Anyone allowed on a profile (or a manager) can close its open shift, whoever opened it. The closing shift copies `pos_profile` from its opening shift and counts only the payments of POS invoices whose `pos_opening_shift` is that shift, so another profile's sales never change its expected amounts.
- **AC-8**: When a POS invoice is submitted, the server takes the profile's counter lock (the same lock the close takes, so a sale can never link to a shift that is being closed) and sets `pos_opening_shift` to the open shift of the invoice's `pos_profile`. With no open shift for it, the submit fails with "Open a POS shift for {0} before submitting a POS invoice." (the default counter keeps today's message). For a POS invoice, these come from its `pos_profile` (POS Settings when the invoice has none, as today): the stock location, the POS customer, the pricing switches (`ignore_pricing_rule`, `can_change_rate`, `can_edit_discount`), the counter cash account for cash payments, and the print template. `pos_profile` and `pos_opening_shift` are read only on the invoice form. `pos_opening_shift` is `no_copy` and is always set again at submit, so an amend or a return never keeps the old one; an amend keeps its `pos_profile`. A sale that isn't a POS sale but is held to POS limits (`is_held_to_pos_limits`) keeps reading POS Settings' profile, as today. POS Settings' `default_account` (the receivable) stays shared; profiles don't override it.
- **AC-9**: Two users on two profiles with different locations sell at the same time. Each sale's stock leaves its own profile's location, the POS stock check reads that location, and an "Insufficient stock" message names it.
- **AC-10**: A POS return takes the refunding user's current profile and its open shift (not the original sale's). The return mapper doesn't copy `pos_profile` or `pos_opening_shift` (`field_no_map` in `accounting/returns.py`); the POS sends the current profile, normalised as in AC-2. A POS return with no open shift for its profile fails with "Open a POS shift for {0} before refunding a POS invoice." Every return, cash or not, links to that shift. Its stock goes back to that profile's location, and its cash refund counts in that shift's close.
- **AC-11**: A held (saved draft) POS sale keeps the profile it was saved under. The held sales list shows only the current profile's drafts. Saving or submitting a draft under a different profile fails with "This sale belongs to POS profile {0}." Any user allowed on that profile may resume it. A draft from before the upgrade has no profile and counts as POS Settings' profile.
- **AC-12**: While a profile has an open shift, changing its `inventory` or `cash_account` fails with "Close the open POS shift for {0} before changing its location or cash account." While the default counter has an open shift, the same applies to POS Settings' `inventory` and `cash_account`. Changing POS Settings' `pos_profile` is blocked while either the default counter or the profile it names has an open shift. An opening shift with linked sales can't be cancelled (Frappe's link check); it is closed instead, and its sales can still be cancelled one by one as today. A profile with shifts or invoices can't be deleted (also the link check). Editing the Users table is allowed at any time; a user removed mid shift is refused on their next sale (AC-4).
- **AC-13**: A site where no profile lists any users works as it does today: everyone uses the POS Settings profile (or the default counter), with POS Settings' cash account and one open shift.
- **AC-14**: The upgrade patch gives every existing opening and closing shift the POS Settings `pos_profile` (empty when none) and every opening shift POS Settings' `cash_account`. It links every existing submitted POS invoice to the submitted shift whose time range holds its `date`, ends included as today's `between` (from the opening date up to its submitted closing shift's closing date, or with no end for a shift still open); cancelled opening or closing shifts are skipped, and a sale inside two ranges goes to the shift with the latest `opening_date`. It sets the invoice's `pos_profile` from that shift. A POS invoice outside every shift keeps an empty link and counts as POS Settings' profile. The patch updates in batches with direct SQL (no document saves), works when POS Settings has no `cash_account`, and only touches POS invoices whose `pos_opening_shift` is empty and shifts whose `cash_account` is empty, so running it again changes nothing. A shift open during the upgrade closes with the same expected amounts as before.
- **AC-15**: Turning Point of Sale off is blocked while any profile, or the default counter, has an open shift; the message names them ("Close the open POS shifts for {0} before disabling Point of Sale."). The opening and closing shift lists show and filter by profile.
- **AC-16**: Every new message is translated (`_()` with `{0}` placeholders in Python, `t` in the frontend).

## Decision

**Chosen option**: Option 1: Users table on the profile, shifts keyed by profile, invoices linked to their shift.

Store the allowed users on Books Pos Profile, give each profile its own one open shift and optional counter cash account, and record the profile and opening shift on every POS invoice. The server works out the allowed profiles for each request, and the POS remembers the device's pick in the browser.

**Implementation skills**: `frappe-app-dev` (`frappe/skills`, `.agents/skills/frappe-app-dev/`) · `code-style` (`frappe/skills`, `.agents/skills/code-style/`) · `vue-best-practices` (`vuejs-ai/skills`, `.agents/skills/vue-best-practices/`) · `playwright-best-practices` (`currents-dev/playwright-best-practices-skill`, `.agents/skills/playwright-best-practices/`)

## Rationale

Reasoning and options: see [rationale.md](rationale.md).

## Feature design

**Data model sketch**:

| Entity | Change | Fields | Rules |
|---|---|---|---|
| Books Pos Profile | add | `cash_account` Link Books Account (optional) · `users` Table Books Pos Profile User | `cash_account` checked as Cash type under Asset; `inventory` and `cash_account` frozen while the profile has an open shift (AC-12) |
| Books Pos Profile User | new child DocType (`istable`) | `user` Link User (required, in list view) | unique per parent (AC-1) |
| Books Pos Opening Shift | add | `pos_profile` Link Books Pos Profile (optional, empty = default counter; set before submit, read only after) · `cash_account` Link Books Account (read only, set in `before_submit`) | at most one submitted opening shift with no submitted closing shift per `pos_profile` value (AC-5) |
| Books Pos Closing Shift | add | `pos_profile` Link Books Pos Profile (read only, copied from `opening_shift`) | |
| Books Sales Invoice | add | `pos_profile` Link Books Pos Profile (read only, POS only) · `pos_opening_shift` Link Books Pos Opening Shift (read only, set at submit) | `pos_opening_shift.pos_profile` equals `pos_profile` |
| Books Pos Settings | none | `pos_profile` is now "the default profile for unlisted users" (label stays "POS Profile"; description says so) | |

Relationships: Profile 1 : N Profile User; User N : M Profile (through Profile User); Profile 1 : N Opening Shift; Opening Shift 1 : 0..1 Closing Shift (submitted); Opening Shift 1 : N Sales Invoice (POS). New fields are nullable, so the migration adds them with no default and the patch fills them.

**State transitions** (an opening shift, per profile): none open → open (opening shift submitted) → closed (its closing shift submitted). Cancelling the closing shift reopens it, only when that profile has no other open shift (today's rule, now per profile). Cancelling an opening shift is today's behavior.

**API surface** (whitelisted, type annotated, JSON body):

| Method | Inputs | Outputs | Auth | Key errors |
|---|---|---|---|---|
| `frappe_books.commerce.pos_profiles.get_pos_profiles` (new) | none | `[{name: str \| None, inventory: str, open_shift: str \| None}]`, `name` None = default counter | read Books Pos Opening Shift | none (empty list only when POS is off) |
| `books_pos_opening_shift.get_open_shift` (changed) | `pos_profile: str \| None = None` | open shift name or None | read Books Pos Opening Shift, plus AC-4 check | not allowed (AC-4) |
| `availability.get_stock_location` (changed) | `doctype: str`, `is_pos: bool`, `pos_profile: str \| None = None` | location | as today, plus AC-4 check when `is_pos` | not allowed |
| Sales invoice save, submit, `preview` (changed) | `pos_profile` on the doc | as today | as today, plus AC-4 check | not allowed; no open shift for {0}; draft belongs to {0} |
| Opening and closing shift save, submit, cancel, `preview` (changed) | `pos_profile` on the opening shift; closing takes it from `opening_shift` | as today | as today, plus AC-4 and AC-7 | not allowed; already open for {0}; not open |

One shared module, `frappe_books/commerce/pos_profiles.py`, owns `allowed_profiles(user)`, `check_profile(profile)` (raises AC-4), `profile_value(profile, fieldname)` (the profile's value, else POS Settings', replacing `pricing.pos_setting`), `counter_cash_account(profile)` and `lock_counter(profile)`. `commerce/pos.py` `open_shift_name(profile)` gains the profile filter (`IFNULL`, so the default counter matches an empty value). Every caller that reads the POS Settings profile today switches to the invoice's or shift's profile: `commerce/pos.py` (`pos_customer`, `counter_cash_account`, `lock_pos_settings`, `transacted_amounts`), `commerce/pricing.py` `pos_setting` (POS invoices only; see AC-8 for sales held to POS limits) and `_applies_pricing_rules`, `inventory/invoice_transfer.py` `_pos_location`, `accounting/invoice.py` `_populate_pos_defaults`, `accounting/payment.py` `_default_payment_account`, `Payment.validate_counter_account` and `_settling_account`, `accounting/returns.py` `map_return`, `demo/shop.py` (its seeded shifts and invoices), the two shift controllers, the sales invoice controller and `books_inventory_settings.py`. Frontend: `src/utils/posSetup.ts` (`getPOSProfile` takes the current profile), `POS.vue`, `OpenPOSShiftModal.vue`, `ClosePOSShiftModal.vue`, `SavedInvoiceModal.vue`, `ReturnSalesInvoiceModal.vue`, `POSHeaderActions.vue`, `utils/posShift.ts` (`get_open_shift` with the profile), `utils/posItemSearch.ts`, `utils/pos.ts`, the account checks in `posSetup.ts` `validateIsPosSettingsSet` (the profile's cash account, else Settings'), `models/inventory/posStock.ts` and `PrintView.vue`.

`lock_counter(profile)` is the one lock: it locks the profile row (`for_update`), or POS Settings for the default counter, then resolves the counter account (profile's, else Settings') and throws "POS Counter Cash Account is not set. Please set it on POS Profile {0} or POS Settings" when neither is set. Shift open, close, reopen and POS invoice submit all call it. `allowed_profiles` is cached for the request.

**Value sourcing**:

| Action | Value | Source |
|---|---|---|
| POS load | allowed profiles, their location and open shift | `get_pos_profiles` from Books Pos Profile User rows, POS Settings `pos_profile`, the user's write right on Books Pos Settings, and `open_shift_name(profile)` |
| POS load | current profile | browser storage key per user (`books:pos-profile:<user>`), kept only when it is in the allowed list; else the only allowed profile; else the picker |
| Open shift | `pos_profile` | the POS's current profile, sent on the doc, checked by AC-4 |
| Open shift | `cash_account` | profile `cash_account`, else POS Settings `cash_account`, read in `before_submit` |
| Close shift | `pos_profile`, counter account | the opening shift's `pos_profile` and `cash_account` |
| Close shift | expected amounts | payments of submitted POS invoices with `pos_opening_shift` = the opening shift (replaces the date range in `transacted_amounts`) |
| Close shift | write off account | POS Settings `write_off_account` |
| POS invoice | `pos_profile` | the POS's current profile, sent on the doc at first save; a draft keeps it (AC-11) |
| POS invoice | `pos_opening_shift` | `open_shift_name(pos_profile)` in `before_submit` |
| POS invoice | location, customer, pricing switches, print template | `profile_value(pos_profile, …)` |
| POS invoice and its payments | counter account for cash | the invoice's `pos_opening_shift.cash_account`, else `counter_cash_account(pos_profile)` (profile's, else Settings'), also after the shift closes |
| Any POS call without a profile | `pos_profile` | POS Settings `pos_profile` (normalised on the server, AC-2) |
| POS return | `pos_profile`, `pos_opening_shift` | the refunding POS's current profile and its open shift, not `return_against`'s |
| Print | template | the printed invoice's `pos_profile`, else POS Settings' |
| Patch | old links | POS Settings `pos_profile` and `cash_account`; each shift's opening and closing dates |

**Key invariants**:
- At most one open shift per `pos_profile` value (empty counts as one value), enforced under the counter lock in `before_submit`.
- A submitted POS invoice that isn't a return before the patch has a `pos_opening_shift` whose profile equals its own `pos_profile`.
- The closing journal credits the same account the opening journal debited.
- A user only ever writes POS documents under a profile in `allowed_profiles(user)`, checked on the server.

**Security model**: Roles stay Books User, Books Manager, Books Cashier. A "manager" in this spec is anyone with write on Books Pos Settings (today Books Manager and System Manager), the same test `is_held_to_pos_limits` uses. Cashiers and users read profiles as today; only managers edit the Users table. The allowed profile check runs in the controllers (`validate` and `before_submit`, `before_cancel`), not only in the picker, so a direct API call is refused. Users don't see another profile's held drafts in the POS, but this isn't row level security: a user who can read Books Sales Invoice can still open any invoice in the list, as today.

**Configuration required**: none (no site config, no secrets).

**Critical test scenarios**:
- Happy path: profiles A (location Shop A, users u1) and B (Shop B, users u2); both open shifts; each sells one item; stock leaves Shop A and Shop B respectively; each closes with expected cash equal to only its own sales. Verifies **AC-2**, **AC-5**, **AC-7**, **AC-8**, **AC-9**.
- Concurrency: two opening shifts for profile A submitted together; one fails with "already open". Verifies **AC-5**.
- Permission: u1 submits an invoice with `pos_profile` B through the API and is refused; u1 closes B's shift and is refused; a manager may do both. Verifies **AC-4**, **AC-7**.
- Fallback: a site with no listed users sells, opens and closes exactly as before (existing POS tests pass unchanged). Verifies **AC-13**.
- Cash accounts: A has its own counter account; the opening and closing journals hit it and B's hit POS Settings'. Verifies **AC-6**.
- Return under B of a sale made under A: stock back to Shop B, refund in B's shift. Verifies **AC-10**.
- Draft saved under A, submitted under B: refused. Verifies **AC-11**.
- Editing A's location with A open is refused; adding a user to A is allowed. Verifies **AC-12**.
- Patch: a fixture with two closed shifts and one open shift plus invoices in each range; after the patch, links match the ranges, and closing the open shift gives the same expected amounts as the old date logic. Verifies **AC-14**.
- Amend and return: an amended POS invoice gets a fresh `pos_opening_shift`; a return made with no open shift is refused; a return's refund payment uses its own profile's counter account. Verifies **AC-8**, **AC-10**.
- Lock: an invoice submit and its profile's close in two transactions; the sale is either counted in the close or refused for no open shift, never linked and uncounted. Verifies **AC-8**.
- Normalising: with POS Settings naming P, a client that sends no profile opens, sells and closes under P. Verifies **AC-2**, **AC-13**.
- Manager also listed on A sees every profile; a cashier can't cancel an opening shift with linked sales. Verifies **AC-2**, **AC-12**.
- Playwright: a user with two profiles sees the picker, picks one, reloads and lands on it, switches; phone viewport. Verifies **AC-3**.

## Build plan

Tracer Bullet: a thin end to end thread through schema, server and POS first, then thicken.

1. **Thin thread, one profile per user.** Add the fields and the Books Pos Profile User child DocType; `commerce/pos_profiles.py` with `allowed_profiles`, `check_profile` and the empty profile normalising; `open_shift_name(profile)` and `lock_counter(profile)` (taken by shift open, close, reopen and invoice submit); every counter account caller in `accounting/payment.py`; opening shift stores `pos_profile` and `cash_account`; closing copies the profile, credits the stored account and counts by `pos_opening_shift`; invoice submit sets `pos_opening_shift`; the POS sends its single allowed profile on the shift and invoice docs. Python tests for two profiles selling and closing side by side. Satisfies **AC-1**, **AC-2**, **AC-4**, **AC-5**, **AC-6**, **AC-7**, **AC-8**, **AC-13**.
2. **The profile drives the sale.** Replace every POS Settings profile read with `profile_value(pos_profile, …)`: location, customer, pricing switches, counter payment account, print template, stock check (`get_stock_location` and `posStock.ts`); returns and amends take the current profile and a fresh shift (`field_no_map`, `no_copy`); held drafts keep theirs and the held list filters by it. Satisfies **AC-8**, **AC-9**, **AC-10**, **AC-11**.
3. **Picker and profile form.** `get_pos_profiles`; the POS picker, the remembered pick per user in browser storage, the header label and "Switch profile"; the Users table and Counter Cash Account on the profile form in /books; the profile column and filter on the shift lists; the frozen location and cash account rule; translations. Playwright tests, desktop and phone. Satisfies **AC-3**, **AC-12**, **AC-15**, **AC-16**.
4. **Upgrade and guard.** The backfill patch (listed in `patches.txt`, post model sync) with its fixture test; the "turn POS off" check across all profiles; the read only `open_shifts_report` for rollback. Satisfies **AC-14**, **AC-15**.

## Consequences

**Positive**:
- Two or more shops can run their own counter, stock and cash at the same time on one site.
- Shift reconciliation becomes exact: sales are counted by shift link, and invoice submit and the close share one lock, so a sale near a shift boundary can no longer be miscounted (the old time window had this hole too).
- Feature 30 (location tracking for income and expenses) gets a reliable location for every POS sale from `pos_profile`.

**Negative / tradeoffs**:
- Every POS code path now takes a profile argument. Missing one silently falls back to POS Settings, so the build should grep for every `"Books Pos Settings"` read and route it through `pos_profiles.py`.
- The device remembered pick means a cashier moving to the other shop's tablet must check the header. The server check stops selling under a profile they aren't allowed, but not selling under the wrong allowed one.
- A cashier removed from a profile while its shift is open can't close it; a manager has to.
- A user listed on any profile loses the default profile fallback. Managers must remember to list a cashier on every profile they should use.
- The patch runs a range query per shift over POS invoices; on a large site it is the slowest part of the upgrade.

**Neutral**:
- A new child DocType and five new fields, all nullable, filled by one patch.
- `pricing.pos_setting` and `pos.lock_pos_settings` are replaced by the `pos_profiles.py` helpers.

## Migration plan

**Strategy**: no flag; new fields are nullable and the fallback keeps old behavior (AC-13), so it ships in one deploy.
**Phases**:
1. `bench migrate` adds the fields and the child DocType.
2. The post model sync patch backfills shifts and invoices (AC-14).
3. Managers list users on profiles when they want separate counters; until they do, nothing changes.

**Rollback**: revert the commit. The added columns stay and are ignored by the old code. The old close counts by date range across every profile, so every open shift must be closed before rolling back; the build adds a read only check (`bench execute frappe_books.commerce.pos_profiles.open_shifts_report`) that lists open shifts by profile so this can be confirmed.
**Risks**: a POS invoice whose date falls between shifts stays unlinked (it was never counted before either); two shifts open at once before the upgrade can't happen (the old rule allowed one).

## Follow-up

- [ ] Feature 30 reads the invoice's `pos_profile` (its `inventory`) as the location for POS income postings.
- [ ] Push notifications: the deferred "POS shift close sales summary" (spec 0026) should name the profile.
