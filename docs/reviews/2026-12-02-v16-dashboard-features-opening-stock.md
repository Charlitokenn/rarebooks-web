# Review, v16-dashboard-features (opening stock, spec 0031), 2026-12-02

**Reviewed by**: Sonnet 5.5 (author model not recorded)
**Scope**: 22 files, branch vs base (5f59047..HEAD, feature 32 only)
**Verdict**: Changes requested

## Summary

Adds an `is_opening_stock` box on a Material Receipt that credits a new `opening_stock_equity` account, with a manager-only submit, history and serial checks, a backdating refusal on every stock document, a cancel guard, a settings guard, a setup and patch default, a demo change and UI wiring. Accounting is correct: the credit account comes from one function (`counter_account`) used by post, cancel and repost, the P&L stays untouched, cancel reverses by entries, and the patch is idempotent and never throws. Every AC from 1 to 16 has an implementation (AC-16 is in the sibling `rarebooks-site` repo, commit 2fd8646). The one real concern is the AC-8 check, which now runs a locking read on every stock document, not only on openings.

## Major

### 🟠 Backdating check takes a locking read over the whole item history on every stock submit, `frappe_books/inventory/opening_stock.py:121` (called from `frappe_books/inventory/transaction.py:46`)
**Problem**: `validate_not_before_opening` runs for Shipments, Purchase Receipts, invoice automatic transfers and every movement. `_latest_opening` filters on `item`, `location`, `reference_type` and `date`, but only `item` is indexed, so `FOR UPDATE` scans and X-locks every ledger entry of the item (and joins and locks the movement rows it reaches). Under MariaDB 11.8 `innodb_snapshot_isolation`, a locking read that meets a row committed after the transaction's snapshot fails with 1020. `fresh_stock_read` turns that into "Someone else changed this stock just now. Try again."
**Why it matters**: Two concurrent submits of the same item (two POS sales, or a sale and a purchase receipt) previously serialised on the item lock. The second now waits on the lock, then locks the rows the first just wrote and may fail with a retry message, even though no opening stock is involved. Cost also grows with item history. The only concurrency test covers two openings (`test_the_second_of_two_openings_at_once_is_refused`), and verify.md leaves the "run the concurrency test on MariaDB 11.8" step unchecked, so this risk is unproven either way. I could not run it here.
**Suggested fix**: Run the AC-8 query as a plain (non-locking) read when the document is not an opening. Or first test for the existence of any submitted opening movement for these items with a cheap non-locking query, and take the locking read only when one exists. Add a two-connection test where two plain receipts or sales of one item submit at once, and run it on 11.8. If a locking read stays, narrow it with an index that includes `reference_type` or `location`.

## Minor

### 🟡 Docstring says the movement table is never locked, but the join locks it, `frappe_books/inventory/opening_stock.py:121`
`FOR UPDATE` on a join locks the rows read in every joined table. A submit of any document can therefore hold locks on movement rows that a concurrent cancel or edit of that movement needs. Either fix the docstring or avoid the lock (see the Major above).

### 🟡 History and cancel guards lock a cross product of items and locations, `frappe_books/inventory/opening_stock.py:174`
`_other_entries_at` selects `item IN (...) AND location IN (...)` and filters the real (item, location) pairs in Python. With several rows it locks entries for combinations the receipt never touches. Harmless for a handful of openings, but filter per pair (OR of pairs) to lock only what is needed.

### 🟡 Verification gaps left open, `docs/specs/0031-opening-stock-material-receipt/verify.md`
Unchecked: the Books User then Manager submit flow in the UI, the batch and serial history steps, cancel then re-enter with the same serials in the UI, the `migrate`/patch and setup wizard commands on a real site, the demo seed (AC-15), the Playwright run, the System Manager only role step, and the MariaDB 11.8 concurrency run. The Python tests cover most of these, but AC-15 and the Playwright spec have no recorded run. The spec status is still "In Progress".

## Nits

- ⚪ `frappe_books/inventory/opening_stock.py:183`, the exact name match is case-insensitive under MariaDB's default collation, so "opening balance equity" would also match. Harmless, but the docstring says "exact".
- ⚪ `frappe_books/inventory/stock_posting.py:171`, the spec asks for an `OPENING_EQUITY_MISSING` constant defined once; the message is a literal in one function. It is single-sourced in practice, so only the name differs from the spec.

## Strengths

- Counter account is chosen in one function used by post, cancel and repost, so the three can never disagree (AC-11), with a repost test.
- Check order matches the spec: role and equity checks run before the item lock, history checks after it, and the receipt's own entries are written only in `on_submit`, so two rows of one receipt pass (documented in code).
- The patch and wizard use the same `default_equity_account` helper (Equity, ledger, exact name), only fill an empty field, and never throw on a chart without the account.
- Server side only enforcement of AC-4, including Data Import and the API, with a test for each.

## Test coverage

Configured (frappe IntegrationTestCase, node, Playwright). New logic is well covered: about 25 Python tests across posting, role, rate, history, serial, backdating, invoice naming, cancel and re-entry, repost, settings, import and a real two-connection opening race, plus setup wizard and patch tests and a Playwright test for the box, the list column and the filter. Gaps: no concurrency test for the plain-document AC-8 path (the Major above), no test of `ticked receipt dated before an existing plain entry` beyond the history refusal, and no recorded run of the Playwright spec or the demo seed.
