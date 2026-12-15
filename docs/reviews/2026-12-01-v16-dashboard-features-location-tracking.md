# Review, v16-dashboard-features (feature 30, spec 0029 location tracking), 2026-12-01

**Reviewed by**: Sonnet 5.5 (author model not stated)
**Scope**: 97 files, branch v16-dashboard-features vs 60e473f^ (limited to spec 0029, 60e473f^..0210f3d)
**Verdict**: Changes requested

## Summary
The change stamps a location on every ledger row, adds per location stock and journal posting, a Users table that syncs User Permissions, list level hiding for limited users, a location filter on the P&L, General Ledger and dashboard, and a chunked backfill job. The design follows the spec closely. Ledger correctness (keying by location, mirror rows on reversal, round off placement, reversal through `get_all`) looks sound, and the server side permission guards sit in the right places. Two majors remain: a credit note against any pre tracking invoice is impossible, and the backfill has no per document error handling, so one bad historic posting stops the whole job silently.

## Major
### 🟠 Return of an invoice with no location is refused with no way out, `frappe_books/accounting/invoice.py:260`
**Problem**: For a non POS return, `set_invoice_location` sets `invoice.location` to the original's location and never falls back to the default chain. The original's location is empty for every manual invoice made before tracking was turned on (the spec says the backfill leaves these as "No location"). `require_location` then throws "Pick a location." and the form shows the field read only (`postingReadOnly` returns true for returns), so the user cannot supply one.
**Why it matters**: Once tracking is on, no credit note or purchase return can be made against any historic manual invoice. That is a regression for a normal accounting task, and the Consequences section does not list it. `test_non_pos_return_keeps_the_original_location` only covers a located original.
**Suggested fix**: When the original has no location, fall through to `fill_location` (default chain) and let the field stay editable in that case, or document and message the refusal clearly. Add a test for a return against an unlocated original with tracking on.

### 🟠 Backfill has no isolation or reporting for a failing document, `frappe_books/accounting/locations.py:396` (also `:548`, `:355`)
**Problem**: `_stamp_stock_posting` reposts a split posting through `ledger.delete_entries` plus `stock_posting._post_stock_value`, which can throw on historic data (for example "Set all inventory ledger accounts in Books Inventory Settings", the direction check, a group account now in use). `_in_chunks` has no try/except, so the exception aborts `backfill_locations` at that step. Chunks already committed stay, the current chunk rolls back, and steps 3 to 6 (invoices from transfers, payments, cash journals, every ledger row) never run. The job is only queued again when the switch is toggled, and the failure shows only as a failed RQ job.
**Why it matters**: A site can end up with tracking on, a half stamped history, and P&L by location that is wrong for a long time, with no visible sign. The spec's own risk list calls the backfill the place where history gets fixed.
**Suggested fix**: Catch per document, log once with the voucher name (`frappe.log_error`), roll back that document only (savepoint), and continue. Run the steps so a failure in step 2 does not skip the others. Consider a Manager visible message when anything was skipped. Add a test with a posting that fails.

## Minor
### 🟡 A POS sale with no profile inventory location is refused when tracking is on, `frappe_books/accounting/invoice.py:259`
**Problem**: A POS invoice's location is always overwritten with the profile's `inventory`, or None. Books Pos Settings `inventory` is not required (the profile one is). With tracking on and a default counter that has none, `require_location` throws and the field is read only. Not verified on a running site.
**Why it matters**: The default counter could stop selling after tracking is turned on.
**Suggested fix**: Fall back to the default chain when the profile has no location, or check on switch on that every counter has one.

### 🟡 Tracking off is not exactly "as today" for a limited user, `frappe_books/commerce/pos_profiles.py:71`
**Problem**: `_at_allowed_locations` drops profiles at other locations whatever the tracking switch says, and POS invoices, their ledger rows and cash journals now always carry a location, so Frappe's own User Permission filter on `location` applies to them with tracking off. AC-20 says a limited user is unchanged while tracking is off. `test_tracking_off_hides_nothing_new` checks only an expense.
**Why it matters**: A shop manager who had desk User Permissions on Books Location can lose POS counters or POS documents after upgrade, before anyone enables the feature.
**Suggested fix**: Decide this on purpose. Either gate `_at_allowed_locations` on `tracking_enabled()`, or amend AC-20 and cover it with a test.

### 🟡 Row level hiding has gaps, `frappe_books/accounting/locations.py:165`
**Problem**: `_row_locations_condition` returns "" when the user has no User Permission rows applicable to that doctype (rows with only `applicable_for` set to other doctypes), so such a user sees every journal and stock document. Separately, a journal or stock document whose rows are all empty (made before tracking) stays visible to a limited user while its ledger rows are hidden, although the docstring says entries with no location are hidden.
**Why it matters**: Small mismatches between what the lists show and what the ledger shows; the first is a minor leak for desk made permissions.
**Suggested fix**: Treat a limited user with no applicable rows as seeing nothing for these doctypes, and align the docstring or the rule for all empty rows with AC-16.

### 🟡 Re running the backfill reposts split postings that still have an unlocated share, `frappe_books/accounting/locations.py:412`
**Problem**: If a split stock posting has a nonzero share with no location, its rows at None are never stamped, so every run deletes and reposts it again. Values stay the same, but ledger rows are rewritten each run.
**Why it matters**: Breaks the "changes nothing on the second run" intent for that case; churns `creation` order that `reverse_entries` relies on.
**Suggested fix**: Skip a repost when the voucher's rows already match the computed shares.

### 🟡 Virtual field reads the database for every invoice row, `frappe_books/accounting/payment.py:91`
**Problem**: `location_from_invoices` runs `invoices_location()` (one `db.get_value` per reference row) each time the document is dumped, and again in `set_location`.
**Why it matters**: A small N+1 on every payment load and list export of documents.
**Suggested fix**: Cache per request on the document, or compute it once in `set_location`.

### 🟡 Missing tests for the risky edges
**Problem**: No test for a return against an unlocated original, a POS counter with no location, a backfill step that raises, an `applicable_for` only permission, or tracking off with a limited cashier.
**Suggested fix**: Add one test for each, they map to the findings above.

## Nits
- ⚪ `frappe_books/hooks.py:88`, the comment about push devices now sits above the new location comment block and no longer sits next to its entry.
- ⚪ `frontend/src/pages/ChartOfAccounts.vue`, `frontend/src/components/Controls/Table.vue`, unrelated Prettier reformatting adds noise to the diff.
- ⚪ `frappe_books/permissions.py:43`, `%` and `_` in the search text are not escaped, so they act as wildcards (harmless).

## Strengths
- Ledger work is careful: the location is part of `EntryKey`, mirror rows copy the reversed row's location, `reverse_entries` reads with `get_all` so a limited user cannot leave rows unreversed, and round off placement per document type has its own tests.
- Permission checks sit on the server (query conditions, `has_permission`, guards in the Balance Sheet, Trial Balance, `get_cash_balances` and `get_account_balances`), the raw SQL in `_row_locations_condition` escapes every value and takes table names only from constants, and `ignore_permissions` is confined to the User Permission sync after a write check.
- Reports and the dashboard read through `get_list` with the caller's rights, as the project rules require, and the dashboard ignores `location` while tracking is off.
- The backfill fills only empty values, commits per chunk, and has tests for idempotence, cancelled documents, split reposting and unchanged balances.

## Test coverage
Five Python modules (tracking 28, postings 23, access 24, dashboard 6, backfill 7), node model and dashboard tests and a Playwright spec. They cover the acceptance criteria well, including limited users, round off and the backfill twice run check. Gaps are the edges listed under Minor; no test exercises the backfill when a posting raises, or a return of an unlocated invoice. I read the code and tests but did not rerun them.
