# 0031. Opening stock on a Material Receipt: rationale

The decision record behind [index.md](index.md).

## Context

A Books Stock Movement of type `MaterialReceipt` adds stock at its row locations. `inventory/stock_posting.py` posts the value against a counter account chosen per doctype in `STOCK_COUNTER_ACCOUNTS`, and for a stock movement that is always Books Inventory Settings `stock_adjustment`. Stock Adjustment is an expense type account, so a receipt that loads a shop's existing shelves (often its largest single posting) shows in the P&L as a negative expense, which is income in effect. The demo shop (`demo/shop.py`, around line 328) already works around this by hand. It submits a receipt, then makes a journal entry that moves the amount from Stock Adjustment to Opening Balance Equity. A real shop owner does not know to do that.

Accounting treats goods owned before the books start as the owner's capital brought in, not as earnings, so the credit belongs in equity. A receipt that corrects a stock count is a real gain or loss and still belongs in Stock Adjustment. The same document type has to serve both uses, and nothing about the rows tells them apart, so the person entering it must say which it is.

Three parts of the existing system constrain the design. First, `_repost` posts the value of any transaction that a backdated entry restated (changed in its stored FIFO cost, FIFO meaning first in, first out) again through the same `_post_stock_value`, which reads the counter account fresh from settings. So the counter choice has to depend on the transaction itself, or a later repost would move an opening receipt back to Stock Adjustment. Second, only the standard chart (`data/charts/standardCOA.json`) ships an account named "Opening Balance Equity". The 12 country charts do not, so the account cannot be found by a fixed name. Third, Books User has submit rights on Stock Movement and Books Cashier has none, so who may load opening stock needs a check on the server.

Opening stock is a one time event per item and location. If it can be entered on top of earlier stock, or if a later entry is dated before it, it stops being an opening and becomes a way to put any value into equity without passing through the P&L. The rules that keep it an opening have to hold under concurrent submits, and MariaDB 11.8's snapshot isolation (error 1020 after a lock wait, see `frappe_books/AGENTS.md`) applies.

## Options considered

### Option 1: An opening stock flag on the Material Receipt, credited to an equity account from Inventory Settings

Add one check to Books Stock Movement and one account to Books Inventory Settings. The counter account lookup in `stock_posting.py` becomes a function of the transaction, so post, cancel and repost all pick the same account. Every other part of stock posting stays as it is.

**Pros**:
- Fixes the cause in the one place that chooses the account. Repost, cancel and location shares (spec 0029) come along for free.
- Works on every chart, since the shop picks the account.
- Small: two fields, one patch, no new doctype.

**Cons**:
- Adds a stock rule (AC-8) that reaches every stock document, not just receipts.
- The person entering the receipt must remember to tick the box. A missed tick still lands in Stock Adjustment, and fixing it needs the docs recipe.

### Option 2: A separate Opening Stock document type

A new doctype (or a new `movement_type` value, "Opening Stock") that always credits equity.

**Pros**:
- Impossible to confuse with a count correction. It shows on its own in every list and report.

**Cons**:
- A new `movement_type` touches every place that branches on it (location defaults, serial and batch creation, the frontend option labels, the list). A new doctype means a new number series, permissions, a form and tests, all for a document that is a receipt underneath.
- More code for the same posting difference.

### Option 3: Document the journal entry recipe only

Change no code. The docs tell shops to follow every opening receipt with the journal entry the demo makes.

**Pros**:
- Zero build risk.

**Cons**:
- Every new shop's first P&L is wrong until they find and follow the recipe. Most won't.
- Nothing stops a later backdated entry from making the opening meaningless.

## Rationale

The problem lives in one lookup: `STOCK_COUNTER_ACCOUNTS["Books Stock Movement"]`. Option 1 replaces that dictionary read with a small function that takes the transaction, so the first post, a cancel's reversal and every repost after a backdated entry agree (AC-11). That matters more than the UI. If the choice lived only in `on_submit`, the first backdated sale would quietly repost the receipt to Stock Adjustment, and the books would be wrong in a way nobody sees. Option 2 reaches the same posting by a much longer road. Option 3 leaves the default wrong for every shop.

An account set in Inventory Settings, rather than a fixed name, is what makes it work on the 12 country charts that have no "Opening Balance Equity". Filling it by exact name only (AC-13), with no fallback by type, avoids quietly picking Retained Earnings or Capital. The field stays optional, so a site that never uses opening stock is unaffected (AC-9). Clearing it is refused once it is in use (AC-12), because a later repost would otherwise fail inside someone else's sale.

The history rule (AC-6) and the backdating rule (AC-8) are what keep "opening" honest. Without them, a ticked receipt is a back door that puts any stock value into equity without touching the P&L. History is checked per item and location across all batches, since opening stock is loaded once per shelf, not once per batch. Serial numbers are checked by their stock ledger entries rather than by the Books Serial Number record. A record survives a cancel as Inactive, so a record check would stop a wrong opening receipt from ever being entered again. The cancel guard in AC-10 closes the other half of that path: an opening can only be cancelled while nothing else has moved its stock, so cancel and enter again always works.

For concurrency, `validate_stock_available` already locks the receipt's item rows in `before_submit` and holds the lock until commit. A plain read after that wait still sees the snapshot taken before it, though (MariaDB's REPEATABLE READ), so the history and backdating reads must be locking reads. On MariaDB 11.8, a locking read of a row another request changed during the wait fails with error 1020. That is turned into a "try again" message, the same way the POS counter does it. AC-8 does reach every stock document, including the transfer an invoice makes for itself. That is the price of a rule that can be trusted, and it fires only for a date before a shop's own opening, which a real shop rarely needs.

For shops that already posted opening stock as a plain receipt, a data fix cannot know which old receipts were openings, so the docs recipe (AC-16) lets the shop decide. A "Mark as opening stock" action on a submitted receipt was considered and left out. It would be a second path through the same rules, for a one time fix.
