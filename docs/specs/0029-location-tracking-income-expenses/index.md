# 0029. Location tracking for income and expenses

**Date**: 2026-11-30
**Status**: Accepted

Decision history: [rationale.md](rationale.md).

## Summary

Every ledger entry gets a `location` (a Books Location, the same one a shop's POS profile and stock already use), so the P&L, the General Ledger, the sales, purchase and expense lists and the dashboard can show one shop or all shops together. Sales invoices, purchase invoices, expenses and payments carry one location on the document and stamp it on every ledger row they post. Journal entries carry it per row, and stock postings take it from where the stock moved. It is off until a Books Manager turns it on in Accounting Settings, so a one shop site sees no change. Which shops a user may see is set on each location's Users table, and /books turns that into Frappe User Permissions. Users limited to some shops see only those shops, and cannot open the Balance Sheet or Trial Balance, which stay combined for the whole site.

## Requirements

**User stories**:
- As a shop owner (Books Manager) with two shops, I want the P&L for one shop or for both, so I know which shop makes money.
- As a Books User at one shop, I want my invoices and expenses to land at my shop without picking it every time, so recording stays quick.
- As a Books Manager, I want to split one rent bill across two shops in a journal entry, so shared costs land where they belong.
- As a shop owner, I want a shop manager (a Books Manager limited to one shop; only Books Managers can read the ledger and so the P&L) to see only their shop's numbers, so I don't share the other shop's figures.
- As a one shop owner, I want nothing to change unless I turn this on, so my screens stay as simple as today.

**Acceptance criteria**:
- **AC-1**: Books Accounting Settings has a "Track income and expenses by location" check (`enable_location_tracking`, off by default), shown in /books Settings to users who can write the settings.
  - Turning it on with fewer than two Books Locations is refused by the controller with "Add a second location before tracking income and expenses by location." While it is on, deleting a Books Location that would leave fewer than two is refused with the same message.
  - Turning it on (again) queues the backfill of AC-18.
  - Turning it off hides every location field, column, filter and the dashboard picker, and stops requiring a location. The server then ignores `location` filters and dashboard parameters, and the permission hooks of AC-16 add no condition. Saved locations, ledger values and User Permissions are kept.
- **AC-2**: Books Ledger Entry has a nullable, indexed `location` (Link Books Location). `LedgerPosting` stamps every row it inserts:
  - A document with a header `location` puts it on every row.
  - A journal entry puts each row's own location on that row's entry.
  - A stock posting puts each location's share on rows of that location (AC-8).
  - The round off row takes the header location. For a journal entry it takes the location of its largest income or expense row (blank if none), and for a stock posting the location with the largest absolute share. `EntryKey` carries the location in both `_add` and `_add_round_off`.
  - A reversal's mirror row copies the location of the row it reverses (`reverse_entries` adds `location` to the fields it reads).
- **AC-3**: Books Sales Invoice, Books Purchase Invoice, Books Expense and Books Payment have a header `location` (Link Books Location).
  - With tracking on, the controller's `before_validate` fills an empty location from the default chain. It then refuses to save with "Pick a location." only when the chain gives nothing. The client mirrors the default and the message at the field. This runs for every path: the form, the API, the Import Wizard and the control site bulk import (spec 0025).
  - The default chain is the saving user's default location (their User Permission marked default). Failing that, their only allowed location. Failing that, Books Defaults `shipment_location` (sales invoice) or `purchase_receipt_location` (purchase invoice), or Books Inventory Settings `default_location` (expense, and a payment with nothing to take from its invoices). That last one is a stock location reused as the money default.
  - The Import Wizard offers `location` as a column for these four doctypes and for Journal Entry Account rows.
  - Documents created in code take the location of the document they come from, passed explicitly: the automatic transfer, the payment made with an invoice, POS payments.
  - With tracking off, the field is hidden and stays empty, except as AC-4, AC-5 and AC-7 say.
- **AC-4**: A POS invoice's `location` is always set by the server from its `pos_profile`'s `inventory` (POS Settings' `inventory` for the default counter, as in spec 0028 AC-2), whether tracking is on or off. It is read only on the form, and a value sent by the client is overwritten.
- **AC-5**: A non POS return gets the original invoice's location from the server on every validate, overwriting what the client sent, and shows it read only. A POS return gets the refunding profile's location (spec 0028 AC-10), set in the controller so it overwrites the value the return mapper copied.
- **AC-6**: For a non POS invoice with a location, the automatic Shipment or Purchase Receipt moves stock at the invoice's location, replacing the Books Defaults transfer location (`invoice_transfer.default_location`). An invoice with no location behaves as today.
  - An invoice made from an existing Shipment or Purchase Receipt (`map_transfer_invoice`) defaults its location to the transfer's row location.
  - With tracking on, billing a transfer whose rows span more than one location is refused with "{0} moves stock at more than one location. Bill each location on its own invoice."
  - An invoice made from a Sales Quote uses the default chain.
- **AC-7**: Books Journal Entry Account rows have a `location` column. With tracking on, the controller refuses any row without a location: "Row {0}: pick a location for {1}." This covers bank and cash rows too, so cashflow per location is complete. The default chain of AC-3 fills empty rows first. `commerce/pos.py` `make_cash_journal` gains a `location` parameter and puts it on every row. Its callers in the opening shift and the closing shift pass their profile's location (`profile_value(profile, "inventory")`), whether tracking is on or off.
- **AC-8**: A stock posting (`stock_posting._post_stock_value`) sums the stock value per `location` of the stock ledger entries the transaction made.
  - When the total is not zero, each location with a nonzero share gets its own stock in hand and counter account pair for that share, in that share's direction. Opposite signed shares (a manufacture spanning two locations) are posted as they come. A location whose share is zero gets nothing.
  - `_validate_value_direction` keeps checking the total.
  - A transaction whose total is zero posts nothing, as today. So a transfer between locations still posts nothing, and COGS lands where the goods left.
  - `_repost` derives the same split. This holds whether tracking is on or off.
- **AC-9**: A payment's location is worked out again on every validate from the invoices it currently settles (sales and purchase alike). When every allocated invoice has the same, non empty location, the payment takes it, read only, set in the controller and in its `preview`. When they differ, any of them has no location, or there are none, the user picks it, and with tracking on the default chain of AC-3 fills it first. The location goes on every row the payment posts.
- **AC-10**: A submitted document's location (header or journal row) can't be changed by users. Correcting it means cancel and Duplicate, as for every submitted field (spec 0004). Only the backfill (AC-18) writes it after submit.
- **AC-11**: With tracking on, the Books Profit and Loss report has a Location filter:
  - "All locations" (an empty filter, the default). For a user with no limit it gives the same totals as today.
  - Each location the user may see (`["location", "=", value]`).
  - "No location" (`["location", "is", "not set"]`), shown only to users with no location limit and refused on the server for others.
  - The filter is passed through `get_profit_and_loss` to `_statement` and `_ledger_sums` as an optional argument, so the Balance Sheet and Trial Balance keep calling them without it.
- **AC-12**: With tracking on, the Books General Ledger report has the same Location filter and a Location column.
- **AC-13**: With tracking on, the Sales Invoice, Purchase Invoice and Expense lists show a Location column and can filter by it, on desktop and in the phone filter sheet.
- **AC-14**: With tracking on, the dashboard shows a location picker next to the period picker. It lists "All locations", each location the user may see, and "No location" for users with no limit.
  - The pick is remembered per user in this browser. A remembered location the user may no longer see is dropped back to "All locations".
  - Cashflow, Profit and loss, Top expenses, Best sellers and the paid and unpaid invoice cards follow it through a `location` parameter.
  - The Account balances card ignores the picker and is labelled "All locations".
- **AC-15**: The Books Location form in /books has a Users table (Books Location User: `user`, `is_default`) at permlevel 1, which only Books Manager and System Manager can read and write.
  - Saving the location makes the User Permission rows that /books manages for that location (`allow` Books Location, `for_value` the location, `apply_to_all_doctypes` 1) match the table exactly, with `is_default` from the table. It adds, updates and removes them with `ignore_permissions`, after the controller has checked the caller's write right on Books Location, and then clears the user permission cache. User Permission rows made in desk with `apply_to_all_doctypes` 0 are left alone.
  - A user ticked default on two locations is refused with "{0} already has {1} as their default location."
  - Removing a user from the last table they are in shows an orange warning: "{0} can now see every location."
  - Removing a user from a location while a POS profile at that location has an open shift that user opened is refused with "Close the open POS shift for {0} before removing {1} from this location."
  - Deleting a location deletes its User Permission rows. Frappe's user rename follows the Link.
  - A user in no table has no limit and sees every location. Administrator is never limited.
- **AC-16**: A user with a location limit sees only documents and ledger entries of their locations, in lists, forms, reports and the dashboard. While tracking is on:
  - Documents and ledger entries with no location are hidden from them through a `permission_query_conditions` and `has_permission` hook on Books Ledger Entry, Sales Invoice, Purchase Invoice, Expense and Payment.
  - Documents whose location is only on their rows get a list condition on their child rows: Journal Entry on Journal Entry Account `location`, Shipment and Purchase Receipt on their item rows, and Stock Movement on `from_location` and `to_location`. Such a document is visible only when every row location it has is one of the user's. So a journal split across Shop A and Shop B is visible to neither limited user, even though its ledger rows count in each user's P&L. The form check matches, because Frappe's `has_user_permission` already walks the child rows.
  - Opening another location's document is refused by Frappe, and so is saving one with a location they may not use.
  - The Books Location links on the settings doctypes are set to `ignore_user_permissions` (Books Defaults `shipment_location` and `purchase_receipt_location`, Books Inventory Settings `default_location`, Books Pos Settings `inventory`), so reading them never fails for a limited user.
  - With tracking off, the hooks add no condition, so a limited user's own new documents (which have no location) stay visible.
- **AC-17**: A user with a location limit is refused the Books Balance Sheet and Books Trial Balance on the server with "Only users who can see every location can view this report." The refusal sits in their report `execute` before any data is read. The same guard is on `reports/dashboard.py` `get_cash_balances` (the Account balances card) and `reports/financial_statements.py` `get_account_balances` (Chart of Accounts balances). The menu hides the two reports and the dashboard hides the Account balances card for them.
- **AC-18**: The backfill `accounting/locations.py` `backfill_locations()` runs only as a background job queued when tracking is turned on. The upgrade patch stamps nothing, so a site's history is never stamped before its owner turns tracking on. The backfill fills only empty values, in chunks of 500 documents with a commit after each chunk, and writes with `frappe.db.set_value` (submitted and cancelled documents alike, their reverted ledger rows too), so it can run again safely. In order:
  1. POS invoices, from their profile.
  2. Stock postings, from their stock ledger entries. One whose entries span more than one location goes through the `_repost` routine, so it is split as AC-8 says. A cancelled one, whose stock ledger entries are gone, takes the location of its item rows when they all agree.
  3. Other invoices, from their automatic transfer's location.
  4. Payments, when every invoice they settle has the same, non empty location.
  5. Journal entries made by `make_cash_journal`, from the profile of the opening or closing shift whose `journal_entry` names them.
  6. Each document's ledger rows, from its value.

  Anything else stays empty and shows as "No location". With zero or one Books Location the backfill does nothing, because tracking can't be on.
- **AC-19**: For a user with no location limit, the Balance Sheet, Trial Balance and the P&L with "All locations" show the same numbers before and after this change and the backfill.
- **AC-20**: With tracking off, every screen and test behaves as today, apart from the POS, stock and POS journal values that AC-4, AC-7 and AC-8 always stamp. This includes a user with a location limit.
- **AC-21**: Every new label and message is translated (`t` tags, `_()` with placeholders). The Location form's Users table, the filters and the dashboard picker work on a phone.

## Decision

**Chosen option**: a `location` column on Books Ledger Entry, stamped at posting from the document (header for invoices, expenses and payments, per row for journal entries, per stock row for stock postings), using Books Location as the location and Frappe User Permissions for access, behind an Accounting Settings switch.

**Implementation skills**: `frappe-app-dev` (`frappe/skills`, `.agents/skills/frappe-app-dev/`) · `frappe-code-review` (`frappe/skills`, `.agents/skills/frappe-code-review/`) · `mariadb-query-optimization` (`mariadb/skills`, `.agents/skills/mariadb-query-optimization/`) · `vue-best-practices` (installed, for the picker and filters)

**Decisions made in design (RECOMMEND items)**:
- **Round off row location**: the header location. For a journal entry, its largest income or expense row's location, and for a stock posting the largest share's location. The runner up was leaving it empty, which would make round off cents show as "No location" in every shop's P&L.
- **Default chain for a new document**: user default, then their only allowed location, then the existing Books Defaults or Inventory Settings location, applied in the controller. The runner up was a new Books Defaults field, but the existing transfer locations already say "this shop" for most sites.
- **Hiding empty locations from limited users**: a `permission_query_conditions` and `has_permission` hook per doctype, off while tracking is off. The runner up was Frappe's strict user permissions, which is one site wide switch and would also hide unrelated empty links (an item with no default location).
- **Where the dashboard and report get the location list and flags**: a boot block `books.locations` (`enabled`, `limited`, `default`), with the options from `frappe.get_list("Books Location")`, so user permissions apply. The runner up was a new whitelisted method, an extra request on every page.
- **Backfill as one function, run only when tracking is turned on**: `accounting/locations.py` `backfill_locations()`. It is idempotent because it touches only empty values. The runner up was stamping at upgrade, which would put a one shop site's whole history at that shop before a second shop exists.

## Rationale

Reasoning and options: see [rationale.md](rationale.md).

## Feature design

**Data model sketch**:

| Entity | Field | Type | Rule |
|---|---|---|---|
| Books Ledger Entry | `location` | Link Books Location, nullable | indexed; stamped by `LedgerPosting`; written after insert only by the backfill |
| Books Sales Invoice | `location` | Link, nullable | filled from the default chain and then required with tracking on (controller); server set on POS invoices and returns; not `allow_on_submit` |
| Books Purchase Invoice | `location` | Link, nullable | as sales invoice (no POS case) |
| Books Expense | `location` | Link, nullable | as sales invoice |
| Books Payment | `location` | Link, nullable | from its invoices when they agree (read only); else picked; required with tracking on |
| Books Journal Entry Account (row) | `location` | Link, nullable | every row required with tracking on |
| Books Location | `users` | Table Books Location User, permlevel 1 | synced to User Permission on save |
| Books Location User (new child) | `user` (Link User, required), `is_default` (Check) | | one row per user per location (unique in table); one default per user across locations |
| Books Accounting Settings | `enable_location_tracking` | Check, default 0 | on needs 2+ Books Locations |
| Books Defaults, Books Inventory Settings, Books Pos Settings | their Books Location links | `ignore_user_permissions` 1 | AC-16 |

Relationships: Books Location 1 : N each document and ledger entry. Books Location 1 : N Books Location User. User N : M Books Location through those rows, mirrored 1:1 into User Permission rows with `apply_to_all_doctypes` 1. No new stock fields: Books Stock Ledger Entry already has `location`. Indexing: Frappe adds the index on the Link with `search_index`; look it up by column (`frappe.db.get_column_index`), never by a fixed name (frappe_books AGENTS.md gotcha).

**State transitions**: none new. The location follows the document's draft, submitted and cancelled states: editable in draft, frozen on submit (AC-10), reversed with the ledger rows on cancel (AC-2).

**API surface** (whitelisted Python; all keep type annotations):

| Method | Change | Key inputs | Key outputs | Auth | Key errors |
|---|---|---|---|---|---|
| `reports/dashboard.py` `get_cashflow`, `get_profit_and_loss`, `get_top_expenses`, `get_best_sellers`, `get_invoice_summary` | add param | `period: str`, `location: str \| None = None` (`"__none__"` for No location; plus `doctype` for invoice summary) | as today, filtered; the param is ignored with tracking off | read on the queried doctypes (get_list) | a location the user may not see returns nothing; `__none__` from a limited user refused |
| `reports/dashboard.py` `get_cash_balances`, `reports/financial_statements.py` `get_account_balances` | guard | | as today | unlimited users only | AC-17 message |
| Books Profit and Loss, Books General Ledger script reports | new filter | `filters.location: str \| "__none__" \| None` | rows filtered; GL adds a Location column | report read | `__none__` from a limited user refused |
| Books Balance Sheet, Books Trial Balance | guard in `execute` | | | unlimited users only | AC-17 message |
| Payment `preview` | fills `location` | payment doc | location from invoices (AC-9) | as today | |
| Books Accounting Settings save | validate | `enable_location_tracking` | queues `backfill_locations` on turn on | write on settings | AC-1 message |
| Books Location save and delete | sync | `users` rows | User Permission rows | write on Books Location | AC-15 messages; AC-1 delete refusal |
| boot `books.locations` | new | | `enabled`, `limited`, `default` | logged in | |
| `commerce/pos.py` `make_cash_journal` (internal) | add param | `posting_date`, `rows`, `remark`, `location` | journal with every row at `location` | internal | |

**Value sourcing**:

| Action | Value | Source |
|---|---|---|
| Ledger row insert | `location` | the voucher's header `location`; a journal row's `location`; a stock posting's stock ledger entry `location` (AC-8) |
| Round off row | `location` | header location; for a journal entry the largest Income or Expense row's location; for a stock posting the largest absolute share's location |
| Reversal mirror row | `location` | the reverted row's `location` |
| Empty document location in `before_validate` | `location` | `frappe.permissions.get_user_permissions(frappe.session.user)["Books Location"]` (the default row, else the only row), else Books Defaults `shipment_location` or `purchase_receipt_location`, else Books Inventory Settings `default_location` |
| POS invoice | `location` | `pos_profiles.profile_value(pos_profile, "inventory")` (spec 0028) |
| Return | `location` | original invoice `location` (non POS); refunding `pos_profile` inventory (POS) |
| Invoice from a transfer | `location` | the transfer's single item row location |
| Automatic transfer rows | stock location | invoice `location` when set, else `invoice_transfer.default_location` as today |
| Cash journal rows (shift open and close) | `location` | the `location` argument, from the shift's `pos_profile` inventory |
| Payment | `location` | the single distinct, non empty `location` of its currently allocated invoices, else user input, else the default chain |
| "Tracking on" anywhere | flag | Books Accounting Settings `enable_location_tracking` (server); boot `books.locations.enabled` (client) |
| "User is limited" | flag | the user has any User Permission with `allow` Books Location (Administrator never) |
| Location filter options | list | `frappe.get_list("Books Location")` (user permissions applied) plus "All locations", plus "No location" when not limited |
| Dashboard picker memory | picked location | browser storage, keyed by user (like spec 0028's profile pick), dropped when no longer allowed |
| P&L "All locations" totals | sums | ledger `get_list` with no location filter (today's query) |
| Backfill, POS journal | location | the opening or closing shift whose `journal_entry` is the journal, its `pos_profile` inventory |
| Backfill, cancelled stock posting | location | its item rows' location when they all agree, else empty |

**Key invariants**:
- Every ledger row of one document has the same location, except journal entries (per row) and stock postings (per stock location).
- With tracking on, no new ledger row from a sales or purchase invoice, expense, payment or journal entry has an empty location.
- A document's ledger rows and its stored `location` never disagree; users can't change it after submit.
- User Permission rows with `allow` Books Location and `apply_to_all_doctypes` 1 are owned by the Books Location Users tables: after any Location save they match exactly.
- For a user with no limit, the P&L with "All locations" equals the sum of every location plus "No location" for the same period.
- Reports read through `frappe.get_list`, with no raw SQL and no `ignore_permissions` (frappe_books AGENTS.md). The only `ignore_permissions` writes are the User Permission sync and the backfill.

**Security model**:
- Books Manager: edits Books Location (and so its Users table), the settings switch, and sees all locations unless given a limit. Only Books Manager and System Manager read Books Ledger Entry, so only they see the P&L, General Ledger and dashboard money cards, as today. A per shop finance view is a Books Manager with a limit.
- Books User and Books Cashier: read Books Location (not its Users table); record documents only at their allowed locations (Frappe user permission checks on the Link at save).
- Limited users see only their locations' documents and ledger rows, no empty location rows while tracking is on, no document with a row at another location, and no Balance Sheet, Trial Balance, Account balances card or Chart of Accounts balances (AC-16, AC-17). All of this is checked on the server.
- User Permissions also apply to POS profiles (their `inventory` link) and stock documents, so a limited cashier sees only their shop's profiles and stock moves. `get_pos_profiles` reads Books Pos Profile User with `get_all`, so it must also drop profiles whose location the user may not see.
- No regulated data. Changes to the Users table are recorded by Frappe's version history on the Books Location document (track changes on).

**Configuration required**: none (no new keys or secrets; the switch is a settings field).

**Critical test scenarios**:
- Happy path: tracking on, Shop A and Shop B. An expense at B, a sales invoice at A (its automatic shipment takes stock from A) and a POS sale on B's profile. The P&L filtered to A shows only A's income and COGS, B shows the expense and the POS sale, and "All locations" equals today's query. Verifies **AC-2**, **AC-3**, **AC-4**, **AC-6**, **AC-8**, **AC-11**, **AC-19**.
- Journal split: rent 600/400 across A and B lands 600 in A's P&L and 400 in B's. A row with no location and an empty chain is refused. A user limited to A sees the 600 in the P&L but can't see or open the journal. Verifies **AC-7**, **AC-16**.
- Payment: settling two A invoices takes A read only. Settling an A and a B invoice with a write off needs a pick, and the write off lands there. Changing the allocation to two B invoices switches it to B. Verifies **AC-9**.
- Defaults and import: an expense imported through the Import Wizard by a user whose default is B gets B. With no chain value it is refused. Verifies **AC-3**.
- Failure case: turning tracking on with one location is refused, and a stock transfer A to B posts no ledger rows. Billing a Shipment whose rows span A and B is refused. Verifies **AC-1**, **AC-6**, **AC-8**.
- Auth/permission: a user limited to A can't see B's invoices or B's or empty location ledger rows, can't pick B, and is refused the Balance Sheet, Trial Balance, `get_cash_balances` and `get_account_balances`. Verifies **AC-15**, **AC-16**, **AC-17**.
- Tracking off with a limited user: their new expense (no location) still shows in their list. Verifies **AC-16**, **AC-20**.
- Sync: a desk User Permission with `apply_to_all_doctypes` 0 survives a Location save. Removing a user mid shift on that location's profile is refused. Verifies **AC-15**.
- Backfill: on a copy of a site with POS sales, expenses and a cancelled Shipment, turning tracking on fills POS invoices, their cash journals and stock postings (the cancelled one from its rows), leaves expenses empty, and leaves the Balance Sheet unchanged. Running it twice changes nothing. Verifies **AC-18**, **AC-19**.
- Off: with tracking off, the existing Python and Playwright suites pass unchanged. Verifies **AC-20**.

## Build plan

Tracer Bullet: the first slice runs one document type end to end (posting, switch, P&L filter, UI); each next slice widens it to more documents, then access, then the dashboard and the backfill.

1. **Thin thread: expenses to the P&L.**
   - `enable_location_tracking` with its two location check (including the delete refusal).
   - `location` on Books Ledger Entry with its index.
   - `LedgerPosting` carries the location in `EntryKey`, the round off row and `reverse_entries`.
   - `location` on Books Expense, with the controller default chain and required rule (new `accounting/locations.py`: `tracking_enabled`, `default_location`, `require_location`, `is_limited`).
   - The P&L Location filter (server through `_statement`/`_ledger_sums`, and `Report.vue`).
   - The boot `books.locations` block, the Expense form and list column, and Import Wizard support for `location`.
   - Python tests and one Playwright test.

   Satisfies **AC-1** (without the backfill queue), **AC-2**, **AC-3** (expense), **AC-10**, **AC-11**, **AC-13** (expense).
2. **Invoices and stock.**
   - `location` on Sales and Purchase Invoice: POS from the profile, returns set on the server, invoices made from a transfer.
   - The automatic transfer at the invoice's location.
   - Stock postings split per stock location, with `_repost`.
   - List columns and filters.

   Satisfies **AC-3**, **AC-4**, **AC-5**, **AC-6**, **AC-8**, **AC-13**.
3. **Journals and payments.**
   - The Journal Entry Account row location and its every row rule.
   - `make_cash_journal`'s location and both shift callers.
   - The payment location from its invoices, recomputed on validate and in `preview`, with code made payments passing it.
   - The General Ledger filter and column.

   Satisfies **AC-7**, **AC-9**, **AC-12**.
4. **Access.**
   - Books Location User and the permlevel 1 Users table on the Location form.
   - The User Permission sync, the default, last row and open shift rules, and the delete clean up.
   - The permission hooks on the five header doctypes and the four child row doctypes, all off while tracking is off.
   - `ignore_user_permissions` on the settings links.
   - The Balance Sheet, Trial Balance, `get_cash_balances` and `get_account_balances` guard.
   - `get_pos_profiles` filtered by allowed locations.

   Satisfies **AC-15**, **AC-16**, **AC-17**.
5. **Dashboard.** The location picker (with "No location" for unlimited users) and its browser memory, the `location` parameter on the five dashboard methods (ignored with tracking off), and the Account balances label. Satisfies **AC-14**.
6. **Backfill and polish.**
   - `backfill_locations()` in its six steps, chunked, and queued when tracking is turned on.
   - The before and after comparison test and the run twice test.
   - Translations, and Playwright on desktop and phone.
   - The full suite with tracking off, including a limited user.

   Satisfies **AC-1**, **AC-18**, **AC-19**, **AC-20**, **AC-21**.

## Consequences

**Positive**:
- A per shop P&L, General Ledger and dashboard from one indexed column, read with plain `get_list` filters.
- Access uses Frappe's own User Permissions, so every list, form and future report respects it, with hooks only for empty locations and child row doctypes.
- One shop sites see nothing new until they switch it on, and their history isn't stamped until then.
- Every row is stamped, so the deferred balance sheet per location needs no second backfill.

**Negative / tradeoffs**:
- User Permissions on Books Location reach every doctype linking it (POS profiles, stock moves, stock ledger), so a limited user loses sight of other shops' stock too. A transfer between shops, and a journal split across shops, are visible only to unlimited users.
- A shop with a storeroom and a shop floor as two Books Locations reports them as two P&L locations.
- One bill for two shops needs two documents, or a journal entry. Every journal row, bank rows included, needs a location once tracking is on.
- Stock value per location isn't in the ledger: a transfer between shops moves stock but posts nothing, so stock in hand per location comes from the stock reports, not the ledger.
- A manufacture spanning two locations posts opposite signed pairs per location.
- History before tracking is turned on stays partly "No location" (manual invoices, expenses, journals) until someone fixes it with cancel and duplicate.
- A limited user can't see the Balance Sheet, Trial Balance or account balances at all.
- Removing a user's last location row makes them unlimited. The warning in AC-15 is the only guard.

**Neutral**:
- One migration (new fields, a child doctype and the `ignore_user_permissions` flags). No data patch.
- `invoice_transfer.default_location`, `stock_posting._post_stock_value` and `make_cash_journal` change behaviour for every site, including with tracking off (AC-6 only when an invoice has a location; AC-7 and AC-8 always).

## Follow-up

- [ ] Fix "No location" history in bulk (a Manager tool to set the location on old submitted entries), if the backfill leaves too much unlocated.
- [ ] Location on the GSTR reports, if a shop ever files per branch (kept combined now).
- [ ] A side by side P&L with one column per location, if comparing shops in one view is wanted (only the filter now).
- [x] Docs page for location tracking in `rarebooks-site` (`/settings/location-tracking/`), and its entry in the documentation link map (spec 0015). Done in spec [0032](../0032-docs-locations-pos-push/index.md).
- [ ] A read only finance role (P&L without Books Manager's write rights), if shop managers should see their numbers without managing the books.
