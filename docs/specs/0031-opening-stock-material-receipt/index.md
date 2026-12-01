# 0031. Opening stock on a Material Receipt

**Date**: 2026-12-01
**Status**: In Progress

## Summary

A shop that starts using RareBooks loads the goods it already owns with a Material Receipt. Today every receipt credits Stock Adjustment, so that opening stock shows up as profit in the P&L. This spec adds an **Opening stock** box on a Material Receipt. A ticked receipt credits an equity account set in Books Inventory Settings, and only a Books Manager may submit one. It is refused for any item that already has stock at that location, and no later entry may be dated before it. A plain receipt posts exactly as it does today.

## Requirements

**User stories**:
- As a Books Manager setting up a shop, I want to mark the receipt that loads my existing stock as opening stock, so that my P&L shows only what the shop earned after it started using RareBooks.
- As a Books User counting shelves, I want to enter and save that receipt with the box ticked, so that a manager can review and submit it.
- As a Books Manager correcting a stock count, I want a plain receipt to keep posting to Stock Adjustment, so that real stock gains still show as gains.

**Acceptance criteria**:
- **AC-1**: Books Stock Movement has an `is_opening_stock` check, off by default, shown only when the movement type is Material Receipt. A movement of any other type is saved with it off, even if the request sent it on.
- **AC-2**: Submitting a ticked Material Receipt debits Stock In Hand and credits Books Inventory Settings `opening_stock_equity` for its stock value, per location. It posts no Stock Adjustment line, so the P&L does not change.
- **AC-3**: A Material Receipt left unticked posts exactly as before (Stock In Hand against Stock Adjustment). Material Issue, Material Transfer and Manufacture post exactly as before. The only exception is AC-8's backdating refusal.
- **AC-4**: Only a user with Books Manager or System Manager may submit a ticked receipt. A Books User who submits one, through the UI or the API, is refused on the server with a message naming the role needed. A Books User may still save a ticked draft.
- **AC-5**: Every ticked row needs a rate above zero. The rate checked is the one stored after the item's default rate fills an empty or zero rate. So a row left at 0 for an item with a default rate of 50 saves at 50, and a row whose rate is still zero or less after that fill is refused when the receipt is saved.
- **AC-6**: On submit, a ticked row is refused when its item already has any stock ledger entry at that row's location from another document, whatever the batch and whatever the date. A ticked row is also refused when any of its serial numbers has a stock ledger entry from another document, at any location. A cancelled document's entries are deleted on cancel, so they do not count, and an amended copy of a cancelled opening receipt can reuse its serials. Two rows of the same receipt for the same item and location are allowed, because the receipt's own entries are only written in `on_submit`.
- **AC-7**: When two ticked receipts for the same item and location are submitted at the same time, one succeeds and the other is refused by AC-6. The AC-6 and AC-8 reads are locking reads taken after the item lock, so the second submit sees what the first committed. If MariaDB answers it with error 1020, the user is asked to try again and nothing is written.
- **AC-8**: Submitting any stock document (Material Receipt, Issue, Transfer, Manufacture, Shipment or Purchase Receipt, including one an invoice creates as its automatic transfer) is refused when one of its rows touches an item and location that has a submitted opening stock receipt dated at the same moment or later. The message names the opening receipt and its date and time. When the document is an invoice's automatic transfer, the message names the invoice instead of the transfer.
- **AC-9**: Submitting a ticked receipt while `opening_stock_equity` is empty is refused with a message pointing to Books Inventory Settings. Plain receipts never need it, so a site that leaves it empty keeps working.
- **AC-10**: Cancelling a ticked receipt reverses its equity entry. It is refused while any other submitted document has a stock ledger entry for one of its items at that location, so a cancelled opening can always be entered again. Otherwise the same stock availability check as a plain receipt applies.
- **AC-11**: When a backdated entry restates stock and `_repost` posts a ticked receipt again, the receipt still credits `opening_stock_equity`, never Stock Adjustment.
- **AC-12**: `opening_stock_equity` accepts only a ledger (not group) account with root type Equity. It cannot be cleared while any submitted opening stock receipt exists. It can be changed, and later postings and reposts use the new account.
- **AC-13**: The setup wizard fills `opening_stock_equity` with the chart's "Opening Balance Equity" account, matched by exact name only. A patch does the same for existing sites where the field is empty. If no account of that name exists, the field stays empty.
- **AC-14**: Opening stock receipts can be told apart. The Stock Movement list has an "Opening stock" column (showing "Yes" when ticked, blank otherwise), the list's filter dropdown offers "Opening stock", and the form shows the box (read only after submit) next to the movement type.
- **AC-15**: The demo shop sets `opening_stock_equity`, loads its stock with a ticked receipt and no longer makes the hand made Opening Balance Equity journal entry for stock, so the demo books post the same totals as before.
- **AC-16**: The RareBooks docs page for Stock Movement explains the Opening stock box. For shops that already loaded opening stock as a plain receipt, it gives the journal entry that corrects it (debit Stock Adjustment, credit Opening Balance Equity, for the receipt's amount and date).

## Decision

**Chosen option**: Option 1: An opening stock flag on the Material Receipt, credited to an equity account from Inventory Settings

A ticked Material Receipt credits Books Inventory Settings `opening_stock_equity` instead of Stock Adjustment. Only a Books Manager may submit one, only for an item and location with no earlier stock, and no stock document may later be dated before it.

**Implementation skills**: `frappe-app-dev` (`frappe/skills`, `.agents/skills/frappe-app-dev/`)

## Feature design

**Data model sketch**:

| DocType | Field | Type | Rules |
|---|---|---|---|
| Books Stock Movement | `is_opening_stock` | Check, default 0 | Label "Opening stock". `depends_on: eval:doc.movement_type=='MaterialReceipt'`. Not `allow_on_submit`. Placed beside `movement_type`. The /books filter dropdown (`frontend/src/utils/filterFields.ts`) already offers every Check field, so no filter setting is needed. |
| Books Inventory Settings | `opening_stock_equity` | Link to Books Account, optional | Label "Opening Stock Equity". In the accounts section after `stock_adjustment`. Validated as a ledger account of root type Equity. |

No new doctype and no field on Books Stock Ledger Entry. An opening entry is a ledger entry with `reference_type = "Books Stock Movement"` whose `reference_name` is a movement with `docstatus = 1` and `is_opening_stock = 1`. No new index. The query starts from the few submitted opening movements (`is_opening_stock = 1`), then reads their ledger entries for the rows' items through the existing `item` index.

**State transitions**: unchanged. Saved → Submitted → Cancelled. `is_opening_stock` is fixed once submitted. An amended copy of a cancelled ticked receipt keeps the tick (Frappe copies fields) and goes through every check again.

**API surface** (Frappe document lifecycle, no new whitelisted method):

| Action | Where | Key inputs | Effect | Auth | Key errors |
|---|---|---|---|---|---|
| Save / `preview` | `StockMovementController.calculate` and `validate` | `movement_type`, `is_opening_stock`, rows | `calculate` clears the flag when the type is not MaterialReceipt, and `preview` returns the cleared value so the form unticks (AC-1). `validate`, which runs after `calculate` has filled default rates, refuses a ticked row whose stored rate is ≤ 0 (AC-5). | Stock Movement write (Manager, User) | "Opening stock row {0} needs a rate above zero." |
| Submit a ticked receipt | `StockMovementController.before_submit` | rows' item, `to_location`, `serial_number`; session roles | In this order, first failure wins: (1) role check (AC-4) and (2) equity set (AC-9), both before `super().before_submit()` so a refused user takes no locks; (3) `super().before_submit()` locks the items and checks stock; (4) history and serial checks as locking reads (AC-6, AC-7) | Books Manager or System Manager | "Only a Books Manager can submit opening stock." · `OPENING_EQUITY_MISSING` "Set Opening Stock Equity in Books Inventory Settings." · "{0} already has stock history at {1}." · "Serial number {0} already has stock history." · on 1020: "Someone else changed this stock just now. Try again." |
| Submit any stock document | `StockTransactionController.before_submit`, after `validate_stock_available` | `transfer_rows()` item, `from_location`, `to_location`; document `date`, doctype, name | Backdating refusal (AC-8), one locking query for all rows | unchanged | "{0} at {1} has opening stock from {2} on {3}. Date this entry after it." For an automatic transfer (`invoice_transfer`), the message starts with the invoice name: "Invoice {0}: …" |
| Cancel a ticked receipt | `StockMovementController.before_cancel`, after `super()` | rows' item, `to_location` | Refuses while another submitted document has entries at that item and location (AC-10) | Stock Movement cancel (unchanged) | "Cancel the later stock entries for {0} at {1} first." |
| Post / cancel / repost | `stock_posting._post_stock_value` through a new `counter_account(transaction, settings)` | the transaction | Picks `opening_stock_equity` when `transaction.get("is_opening_stock")` is set (Shipments and Purchase Receipts have no such field), else `STOCK_COUNTER_ACCOUNTS` (AC-2, AC-3, AC-10, AC-11) | n/a (runs inside submit and cancel) | Throws the same `OPENING_EQUITY_MISSING` string as a backstop if the account is empty at repost time |
| Save Inventory Settings | `BooksInventorySettings.validate` | `opening_stock_equity` | `ACCOUNT_TYPES` gets `{"root_types": ("Equity",)}`, so `validate_account` checks root type and ledger. When `has_value_changed("opening_stock_equity")` and the field is now empty, refuse if `frappe.db.exists("Books Stock Movement", {"docstatus": 1, "is_opening_stock": 1})` (AC-12). | Books Manager, System Manager | "Opening Stock Equity is used by submitted opening stock receipts and cannot be cleared." |

**The two opening queries** (in a new `inventory/opening_stock.py`, both built with `frappe.qb` and `.for_update()`):
- *History (AC-6)*: ledger entries where `item` and `location` match a ticked row (`to_location`), excluding `reference_type = "Books Stock Movement"` with `reference_name = self.name`. Serials: ledger entries whose `serial_number` is one of the rows' parsed serials, with the same exclusion. One query each for all rows.
- *Backdating (AC-8)*: ledger entries joined on `reference_type = "Books Stock Movement"` and `reference_name` to movements with `docstatus = 1` and `is_opening_stock = 1`, where (`item`, `location`) is any (item, `from_location`) or (item, `to_location`) pair of the document's `transfer_rows()` and the entry's `date >= self.date`, excluding this document by `reference_type` and name. One query for all rows. When several match, the message names the one with the latest date. Dates are shown with `frappe.utils.format_datetime`.

**Value sourcing**:

| Action | Value produced / displayed | Source |
|---|---|---|
| Post (AC-2) | the credit account | `Books Inventory Settings.opening_stock_equity`, read by `counter_account` when `transaction.is_opening_stock` |
| Post (AC-2) | the amount per location | `valuation.transaction_location_values(transaction)`, the ledger entries' `value_change` (unchanged) |
| Post (AC-2) | each ledger row's location | the share's location from the same call (spec 0029, unchanged) |
| Submit check (AC-4) | whether the caller may submit | `frappe.get_roles()` contains "Books Manager" or "System Manager" |
| History check (AC-6) | earlier stock at item and location | `Books Stock Ledger Entry` by `item` and `location = row.to_location`, any batch, any date, excluding this movement by `reference_type` and name (query above) |
| History check (AC-6) | serial with a past | `Books Stock Ledger Entry` by `serial_number` in the serials parsed by `parse_serial_numbers(row.serial_number)`, excluding this movement |
| Rate check (AC-5) | the rate to test | `row.rate` after `populate_stock_rows` filled it in `calculate` |
| Backdating check (AC-8) | the opening receipt and its date | the backdating query above; the latest matching opening by date, formatted with `format_datetime` |
| Backdating check (AC-8) | the invoice to name for an automatic transfer | the invoice that `invoice_transfer` is submitting the transfer for (passed in or read from the transfer's invoice link) |
| Cancel guard (AC-10) | later entries at item and location | `Books Stock Ledger Entry` by `item` and `location = row.to_location`, from any document other than this movement |
| List and form (AC-14) | the "Opening stock" column | a column in `StockMovement.getListViewSettings` (fieldtype Check, label `t\`Opening stock\``, `display` returns `t\`Yes\`` when 1, else empty); the filter comes from the existing filter dropdown |
| Setup and patch (AC-13) | the default equity account | `Books Account` with name "Opening Balance Equity" and `is_group = 0`, exact name only |
| Settings clear check (AC-12) | whether opening receipts exist | `Books Stock Movement` exists with `docstatus = 1` and `is_opening_stock = 1` |

**Key invariants**:
- A submitted opening receipt is the first stock ledger entry for each of its items at each of its locations, and stays the first: AC-6 guards entries before submit, AC-8 guards entries after, and AC-10 keeps a cancel from leaving later stock with no opening.
- Because it is the first entry and incoming FIFO stock is worth quantity × rate, an opening receipt's stock value never changes on restatement, so `_repost` does not normally reach it. The equity choice inside `counter_account` is a defensive guarantee for any repost that does (AC-11).
- Post, cancel and repost choose the counter account through the one function `counter_account`. `_repost` may keep using `STOCK_COUNTER_ACCOUNTS` only to test whether a doctype posts stock value, never to pick the account.
- The rules rely on cancel deleting a document's stock ledger entries (`valuation.delete_entries`), so cancelled documents never count as history.
- `is_opening_stock` is 1 only on a MaterialReceipt.

**Security model**:
- Stock Movement permissions don't change: Books Manager and System Manager have full rights, Books User may create, write and submit, Books Cashier has none.
- Submitting a ticked receipt additionally needs Books Manager or System Manager, checked in `before_submit` on the server. It cannot be bypassed through the API or Data Import, since both run the controller.
- `opening_stock_equity` can be edited by whoever can edit Books Inventory Settings today (Books Manager, System Manager). Books User and Books Cashier can read it.
- No personal data. No analytics event is added (spec 0027 is not touched).

**Configuration required**: none. No site config or secrets. The only new setting is `opening_stock_equity`, filled by the setup wizard and the patch.

**Critical test scenarios** (Python in `test_books_stock_movement.py` unless noted):
- Happy path: a Manager submits a ticked receipt of two items. The ledger shows Stock In Hand debit and `opening_stock_equity` credit at the row location, no Stock Adjustment row, and the P&L total is unchanged. Verifies **AC-2**.
- Plain receipt, issue, transfer and manufacture: post exactly as an unticked fixture does today. Verifies **AC-3**.
- Type switch: saving an issue with `is_opening_stock = 1` stores 0. Verifies **AC-1**.
- Auth: a Books User saves a ticked draft, then is refused on submit. A System Manager succeeds. Verifies **AC-4**.
- Zero rate: using an item whose default rate is 0, a ticked row at rate 0 is refused on save, and a plain row at rate 0 still saves. With an item whose default rate is 50, a ticked row left at 0 saves at 50. Verifies **AC-5**.
- History: an item with a prior shipment at location A is refused. The same item at location B, which has no history, succeeds. A different batch of the item at A is still refused. A serial with a ledger entry from another document is refused. A serialized item with no history succeeds. Two rows of one receipt for the same item and location succeed. Verifies **AC-6**.
- Concurrency: two real database connections submit ticked receipts for the same item and location. The second waits on the item lock, then is refused by AC-6 or gets the "try again" message, and never posts. Verifies **AC-7**.
- Backdating: after an opening receipt dated D, a plain receipt, a shipment and a transfer dated before D (and one dated exactly D) for that item and location are refused, while one dated after D succeeds. A sales invoice with automatic stock transfer dated before D is refused with a message naming the invoice. Verifies **AC-8**.
- Missing account: a ticked receipt with the setting empty is refused. A plain receipt still submits. Verifies **AC-9**.
- Cancel: cancelling a ticked receipt with no later entries leaves the equity account balance at zero (reverted rows). The same receipt is then amended, with the same serials, and submitted again. With a later receipt of the item at that location, cancel is refused. Verifies **AC-10**, **AC-6**.
- Repost: call `stock_posting._repost({("Books Stock Movement", name)})` directly on a submitted ticked receipt. Its ledger rows still credit equity. Verifies **AC-11**.
- Settings: a non Equity account and a group account are refused. Clearing is refused when an opening receipt exists and allowed when none does. Verifies **AC-12**.
- Setup and patch: the standard chart fills the field. A country chart without the name leaves it empty. An account named "Opening Balance Equity" that is not an Equity ledger is skipped. The patch does not overwrite a value already set. Verifies **AC-13**.
- Import: a Books User creates a ticked draft through Data Import, and submitting it is refused. Verifies **AC-4**.
- Playwright (`frontend/tests/ui/stock-forms.spec.ts`): the box shows for Material Receipt only and unticks when the type changes, the list has the Opening stock column, the filter dropdown filters by it, and the box is read only after submit. Verifies **AC-1**, **AC-14**.
- Demo: `demo/shop.py` seeding gives the same Opening Balance Equity and Stock Adjustment balances as before. Verifies **AC-15**.

## Build plan

Tracer Bullet: the first task is a thin thread from the field through posting to a passing test, then the rules thicken it, then the UI, setup and docs.

1. Add `is_opening_stock` to Books Stock Movement and `opening_stock_equity` to Books Inventory Settings (doctype JSON, `bench migrate`, let Frappe regenerate the typing blocks), satisfies **AC-1**, **AC-12**
2. In `inventory/stock_posting.py`, add `counter_account(transaction, settings)`, reading `transaction.get("is_opening_stock")`, and use it in `_post_stock_value` in place of the direct `STOCK_COUNTER_ACCOUNTS[...]` read. Define the `OPENING_EQUITY_MISSING` message once and throw it here as a backstop. Add tests for post, cancel and a direct `_repost` call, satisfies **AC-2**, **AC-3**, **AC-9**, **AC-10**, **AC-11**
3. Add `inventory/opening_stock.py` with the history, serial, backdating and cancel guard queries (`frappe.qb`, `.for_update()`, one query per check for all rows), and a context manager that turns `QueryDeadlockError` into the "try again" message, in the same pattern as `pos_profiles.fresh_counter_read`, satisfies **AC-6**, **AC-7**, **AC-8**, **AC-10**
4. In `StockMovementController`: clear the flag for non receipts in `calculate`; in `validate`, refuse a ticked row whose filled rate is ≤ 0; add `before_submit` with the role and equity checks first, then `super().before_submit()`, then the history and serial checks; add `before_cancel` with the cancel guard after `super()`. Add a comment that two rows of one receipt pass because entries are written only in `on_submit`, so the check must not move there, satisfies **AC-1**, **AC-4**, **AC-5**, **AC-6**, **AC-7**, **AC-9**, **AC-10**
5. In `StockTransactionController.before_submit`, after `validate_stock_available`, run the backdating check for every stock document. In `invoice_transfer`, when submitting an automatic transfer, make a refusal name the invoice. Add the invoice test, satisfies **AC-8**
6. In `BooksInventorySettings`: add `opening_stock_equity` to `ACCOUNT_TYPES` as `{"root_types": ("Equity",)}`, and refuse clearing it while a submitted opening receipt exists, satisfies **AC-12**
7. Setup and existing sites: `setup_service.py` finds "Opening Balance Equity" by exact name (no type fallback) and uses it in `_update_inventory_settings` only if it is a ledger with root type Equity. Add `patches/set_opening_stock_equity.py` to `[post_model_sync]` in `patches.txt`. It fills the field only where it is empty and the same account check passes, and otherwise does nothing, so `bench migrate` never throws, satisfies **AC-13**
8. Frontend: in `frontend/models/inventory/StockMovement.ts`, add `is_opening_stock` to `quickEditFields` and `fileFields`, and an "Opening stock" column to `getListViewSettings` (fieldtype Check, label and "Yes" through `t`). Extend `frontend/tests/ui/stock-forms.spec.ts`, satisfies **AC-1**, **AC-14**
9. Demo: in `demo/shop.py`, set `opening_stock_equity` to the demo's Opening Balance Equity account (`self.equity`), tick `is_opening_stock` on the stock receipt, and remove only the stock `opening_entry` call and its comment (the other opening balances entry stays), satisfies **AC-15**
10. Docs (rarebooks-site): update `src/content/docs/inventory/stock-movement.mdx` (the box, who may submit, the history, backdating and cancel rules, how to fix a wrong opening by cancelling and amending, and the correcting journal entry for old receipts) and `src/content/docs/inventory/inventory-settings.mdx` (the new account), satisfies **AC-16**

## Consequences

**Positive**:
- A new shop's first P&L shows only trading results. Opening stock sits in equity where an accountant expects it.
- The counter account rule lives in one function, so post, cancel and repost can never disagree.
- The demo drops its hand made journal entry.

**Negative / tradeoffs**:
- AC-8 makes every stock document, including an invoice's automatic transfer, check for an opening receipt on submit: one more locking query per document, and a new refusal a user may meet when they backdate past their opening.
- A wrong opening receipt can only be cancelled before anything else moves that stock. After that, the fix is a correcting receipt or issue, not a cancel.
- A shop that forgets the tick still gets the old behaviour, and fixing it is the manual journal entry from the docs. There is no in app conversion.
- Changing `opening_stock_equity` later leaves older opening postings on the old account until something reposts them. That is the same as the other inventory accounts today, but it can split one balance across two accounts.
- Books User can no longer finish an opening load alone. A manager has to submit it.

**Neutral**:
- One migration (two fields) and one data patch. Reverting the commit is safe: existing opening postings stay on equity, and only a cancel or a rare repost would then post them to Stock Adjustment, which is the old behaviour.
- New translatable strings in Python and TS.

## Follow-up

- [ ] After shipping, check whether shops hit the AC-8 backdating refusal in practice (support chat); if it is common, revisit whether a same day entry should be allowed.

Decision record (context, options and rationale): [rationale.md](rationale.md). Verify steps: [verify.md](verify.md).
