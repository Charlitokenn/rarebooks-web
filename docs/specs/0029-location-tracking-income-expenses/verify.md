# Verify: Location tracking for income and expenses · spec 0029 · updated 2026-11-30
_Steps derived from spec 0029 acceptance criteria. `/check verify` runs these; `/test` locks the durable ones._

Slice 1 (thin thread: the switch, the ledger `location`, expenses with their default chain, the P&L filter). Later slices append their steps here.

## UI / manual
- [ ] With one Books Location, tick "Track income and expenses by location" in Settings and save → refused with "Add a second location before tracking income and expenses by location." → AC-1
- [ ] With tracking on and two locations, delete one → refused with the same message → AC-1
- [ ] Tracking off: open a new expense → no Location field; the Expenses list has no Location column; the P&L has no Location filter → AC-1, AC-20
- [ ] Tracking on, as a user whose User Permission marks Shop A default: new expense → Location shows Shop A before saving (preview) → AC-3
- [ ] Tracking on, user with no location limit, Inventory Settings `default_location` = Shop B: new expense → Location is Shop B → AC-3
- [ ] Tracking on, no user default and no Inventory Settings default: save an expense with Location empty → "Pick a location." → AC-3
- [ ] Pick Shop A on an expense, then change Inventory Settings default → the picked Shop A is kept → AC-3
- [ ] Expenses list with tracking on → Location column shows each expense's location, and Location is offered in the filter (desktop and the phone filter sheet) → AC-13
- [x] Submit an expense at Shop A, then try to change its Location through the API → refused (update after submit) → AC-10
- [x] P&L: pick Shop A → only Shop A's income and expense rows; Shop B → only Shop B's; All locations → the same totals as before tracking; No location → only rows with no location → AC-11, AC-19
- [ ] P&L on a phone with tracking on → the Location chip is first and visible without scrolling → AC-11, AC-21
- [ ] As a user limited to Shop A, P&L with "No location" (`location: "__none__"`) → refused; the filter does not list "No location" → AC-11

## Commands
- [x] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_location_tracking` → 20 tests OK → AC-1, AC-2, AC-3, AC-10, AC-11
- [ ] `cd frontend && yarn test:ui tests/ui/location-tracking.spec.ts` → 4 passed → AC-1, AC-3, AC-11, AC-13, AC-20, AC-21
- [ ] After submitting an expense at Shop A: `frappe.get_all("Books Ledger Entry", {"voucher_no": <expense>}, ["location"])` → every row Shop A; after cancel, the mirror rows also Shop A → AC-2
- [x] `frappe.db.get_column_index("tabBooks Ledger Entry", "location", unique=False)` → an index exists → AC-2

## Value sourcing checks
- [x] Ledger row `location` = the expense header `location` (vary the header, check the rows follow) → AC-2
- [ ] Round off row `location` = the header location (post amounts that round, e.g. 10.005 + 10.005 against 20.01) → AC-2
- [ ] Reversal mirror row `location` = the reverted row's location, even if the header was changed after (it can't be) → AC-2
- [ ] Empty expense location: user's default User Permission → their only allowed location (one row, not default) → Inventory Settings `default_location` → refused; check each link of the chain by removing the one before → AC-3
- [ ] "Tracking on" on the server = Accounting Settings `enable_location_tracking`; on the client the screens follow the saved setting without a page reload → AC-1
- [ ] "User is limited" = any User Permission with `allow` Books Location; Administrator never → AC-11, AC-15
- [ ] Location filter options = `get_list("Books Location")` (a limited user sees only theirs) plus "All locations", plus "No location" only when not limited → AC-11

## Acceptance-criteria coverage
- AC-1 (switch, delete refusal, off hides and ignores) · covered by the first three UI steps and the tracking off check. The backfill queue is slice 6.
- AC-2 (ledger stamping, round off, reversal) · covered by the commands and value sourcing steps. Journal rows are slice 3, stock splits slice 2.
- AC-3 (expense default chain, import) · covered by the default chain steps and the Python import test. Invoices and payments are slices 2 and 3.
- AC-10 · covered by the update after submit step.
- AC-11, AC-19 · covered by the P&L steps.
- AC-13 (expense list) · covered by the list step. Invoice lists are slice 2.
- AC-20, AC-21 · partly covered (tracking off screens, phone chip); the full suite run is slice 6.

## Slice 2 and 3 (invoices, returns, stock, journals, payments, General Ledger) · added 2026-11-30

### UI / manual
- [ ] Tracking off: open a POS sale on profile B (inventory Shop B), submit → the form shows no Location field, yet the invoice, its ledger rows and its automatic Shipment's COGS rows are all at Shop B → AC-4, AC-8, AC-20
- [ ] Tracking on: on a POS sale, try to set Location to Shop A → the field is read only, and an API save with `location: Shop A` comes back as the profile's Shop B → AC-4
- [ ] Refund a POS sale made on profile A from profile B → the return's Location is Shop B, read only → AC-5
- [ ] Tracking on: make a credit note for a non POS invoice at Shop B and send `location: Shop A` → saved as Shop B, read only → AC-5
- [ ] Tracking on, user default Shop B: new sales invoice → Location Shop B; with no user default → Books Defaults `shipment_location`; new purchase invoice with no user default → `purchase_receipt_location`; with neither → "Pick a location." → AC-3
- [ ] Tracking on: submit a sales invoice at Shop B with "Make Shipment On Submit" → the Shipment's rows take stock from Shop B, not the Books Defaults shipment location → AC-6
- [ ] Tracking off: submit an invoice with no location → the Shipment uses Books Defaults as before → AC-6
- [ ] Bill a Shipment whose rows are all at Shop B → the new invoice's Location is Shop B; bill one with rows at Shop A and Shop B → "… moves stock at more than one location. Bill each location on its own invoice." → AC-6
- [ ] Make a Sales Invoice from a Sales Quote → its Location comes from the default chain → AC-6
- [ ] Submit a Shipment with one row at Shop A (1 × 10) and one at Shop B (2 × 10) → ledger has a Stock/COGS pair of 10 at Shop A and 20 at Shop B → AC-8
- [ ] Submit a Material Transfer from Shop A to Shop B → no ledger rows → AC-8
- [x] Tracking on: journal entry with rent 600 at Shop A, rent 400 at Shop B, cash 1000 at Shop A → P&L for Shop A shows rent 600, Shop B 400 → AC-7, AC-11
- [ ] Tracking on: journal with a bank row and no location, and no default chain → "Row 2: pick a location for <account>." → AC-7
- [ ] Tracking off: a new journal entry has no Location column; tracking on shows it on desktop and in the phone row editor → AC-1, AC-7
- [ ] Open a POS shift with opening cash on profile A → its cash journal rows are at Shop A (tracking on or off); close it → the closing journal too → AC-7
- [ ] Tracking on: pay two Shop A invoices → Location shows Shop A, read only; switch the references to two Shop B invoices → it becomes Shop B → AC-9
- [ ] Tracking on: pay a Shop A and a Shop B invoice with a write off → Location must be picked ("Pick a location." if empty and no chain); pick Shop B → the write off row is at Shop B → AC-9
- [ ] Sales Invoice, Purchase Invoice and Payment lists with tracking on → a Location column, filterable on desktop and in the phone filter sheet; with tracking off → no column → AC-13
- [ ] General Ledger with tracking on → Location filter (All locations, each location, No location for an unlimited user) and a Location column; Shop B shows only Shop B rows → AC-12
- [ ] As a user limited to Shop A, General Ledger with `location: "__none__"` → refused → AC-12

### Commands
- [x] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_location_postings` → 23 tests OK → AC-2 to AC-9, AC-12
- [ ] `cd frontend && node --test tests/location-models.test.mjs` → 7 pass → AC-1, AC-3 to AC-5, AC-7, AC-9, AC-13
- [ ] `cd frontend && yarn test:ui tests/ui/location-tracking.spec.ts` → 6 passed → AC-1, AC-7, AC-12, AC-13, AC-20
- [x] `frappe.db.get_column_index` on `tabBooks Sales Invoice`, `tabBooks Purchase Invoice`, `tabBooks Payment` and `tabBooks Journal Entry Account` for `location` → an index on each → AC-3, AC-7

### Value sourcing checks
- [ ] POS invoice `location` = `profile_value(pos_profile, "inventory")`, falling back to POS Settings `inventory` for the default counter (change the profile's inventory, the next sale follows) → AC-4
- [ ] Non POS return `location` = the original invoice's, whatever the client sends → AC-5
- [ ] Invoice from a transfer `location` = the transfer's single row location (only with tracking on) → AC-6
- [ ] Automatic transfer rows = invoice `location` when set, else Books Defaults (vary both) → AC-6
- [ ] Stock posting rows = each stock ledger entry's `location` share; round off at the largest absolute share → AC-2, AC-8
- [ ] Journal row ledger `location` = that row's `location`; round off at the largest income or expense row's location → AC-2, AC-7
- [ ] Cash journal rows = the shift's `pos_profile` inventory → AC-7
- [ ] Payment `location` = the single shared location of the invoices it settles now, else the pick, else the default chain (Inventory Settings `default_location`) → AC-9

### Acceptance-criteria coverage
- AC-2 · stock and journal stamping and round off covered above (expense side in slice 1).
- AC-3 · invoices and payments covered; the Import Wizard now offers `location` for sales and purchase invoices, payments and journal rows (`import_templates.json`).
- AC-4, AC-5, AC-6, AC-7, AC-8, AC-9, AC-12 · covered by the steps above.
- AC-13 · invoice and payment lists covered; the phone filter sheet step is manual.
- AC-14 to AC-18 · not in this slice (access, dashboard, backfill).

## Slice 4 (access: the Users table, the permission hooks, the combined reports guard) · added 2026-11-30

### UI / manual
- [ ] As a Books Manager who is not a System Manager, open a Books Location → a Users section with User and Default columns; the User picker lists other staff users (not only yourself) and offers no Create → AC-15
- [ ] As a Books User or Books Cashier, open the same location → no Users section → AC-15
- [ ] Add a user with Default ticked, save → one User Permission for that user and location, `apply_to_all_doctypes` 1, `is_default` 1 → AC-15
- [ ] Tick that user Default on a second location → "<user> already has <location> as their default location." → AC-15
- [ ] List the same user twice on one location → "<user> is listed more than once." → AC-15
- [ ] Remove a user listed on no other location → orange toast "<user> can now see every location." that stays until closed; their User Permission is gone → AC-15
- [ ] Remove a user still listed on another location → no toast → AC-15
- [ ] Make a desk User Permission for that location with `apply_to_all_doctypes` 0, then save the location → the desk row is still there → AC-15
- [ ] Open a POS shift on a profile at Shop A as cashier C, then remove C from Shop A → "Close the open POS shift for <profile> before removing <user> from this location." → AC-15
- [ ] Delete a location (no stock on it) that has users → its User Permissions are gone, desk ones too → AC-15
- [ ] Tracking on, signed in as a Books Manager limited to Shop A: the Expense, Sales Invoice, Purchase Invoice and Payment lists show only Shop A rows, none with no location; opening a Shop B or an unlocated one by URL is refused → AC-16
- [ ] Same user: a journal split across Shop A and Shop B is not in the Journal Entry list and won't open, yet its Shop A rows count in their P&L; a Shop A only journal is listed → AC-16
- [ ] Same user: a Material Transfer from Shop A to Shop B is not in the Stock Movement list → AC-16
- [x] Same user: saving an expense at Shop B is refused → AC-16
- [ ] Same user, with Books Defaults and POS Settings pointing at Shop B: Settings still opens and saves → AC-16
- [ ] Same user as a cashier listed on profiles at Shop A and Shop B → the POS offers only the Shop A profile → AC-16
- [ ] Same user: the Reports menu and the search palette have no Balance Sheet or Trial Balance; the dashboard has no Account balances card; the Chart of Accounts shows no balances → AC-17
- [ ] Tracking off, same limited user: their new expense with no location shows in their list, and the Balance Sheet and Trial Balance open as before → AC-16, AC-20

### Commands
- [x] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_location_access` → 22 tests OK → AC-15, AC-16, AC-17, AC-20
- [ ] As the limited user, `frappe.desk.query_report.run` for "Books Balance Sheet" and "Books Trial Balance", and `get_cash_balances` / `get_account_balances` → "Only users who can see every location can view this report." → AC-17
- [ ] `cd frontend && node --test tests/location-models.test.mjs` → 8 pass → AC-17, AC-20
- [ ] `cd frontend && yarn test:ui tests/ui/location-tracking.spec.ts` → 8 passed → AC-15, AC-21

### Value sourcing checks
- [ ] "User is limited" = any User Permission with `allow` Books Location; Administrator never (give Administrator a row: still unlimited) → AC-15
- [ ] Sync source = the Users table only: delete a /books owned User Permission in desk, save the location → it comes back; add one with `apply_to_all_doctypes` 1 in desk for an unlisted user, save → it is removed → AC-15
- [ ] Hooks on only while Books Accounting Settings `enable_location_tracking` is on (flip it, the same list changes) → AC-16, AC-20
- [ ] Menu and card hiding follow tracking on and the boot `books.locations.limited` together, never one alone → AC-17

### Acceptance-criteria coverage
- AC-15 · the Users table, sync, default, twice listed, last row warning, open shift and delete rules, field level access, and the staff user picker.
- AC-16 · header hooks, child row conditions, the save refusal, the settings links and the POS profile filter.
- AC-17 · the server guard on both reports and both balance methods, and the menu, search, card and Chart of Accounts hiding.
- AC-14, AC-18, AC-19, AC-21 (translations) · not in this slice (dashboard picker, backfill, polish).

## Slices 5 and 6 (the dashboard location picker, the backfill, polish) · added 2026-11-30

### UI / manual
- [ ] Tracking on, as an unlimited Books Manager, open the dashboard → a Location picker next to the period picker, set to "All locations", listing every location and "No location" → AC-14
- [ ] Pick Shop A → Cashflow, Profit and Loss, Top expenses, Best sellers and the four invoice cards reload with only Shop A figures; Account balances keeps its rows and reads "All locations, as of <date>" → AC-14
- [ ] Reload the page → the picker still shows Shop A; sign in as another user in the same browser → that user starts at their own pick, not Shop A → AC-14
- [ ] Pick "No location" → the cards show only entries without a location; then give yourself a limit on Shop A and reload → the picker shows "All locations", has no "No location", and no request is refused → AC-14
- [ ] As a user limited to Shop A whose remembered pick was Shop B → the picker drops back to "All locations" → AC-14
- [ ] "All locations" totals on the dashboard equal the totals with tracking off for the same period → AC-14, AC-19
- [ ] Tracking off → no picker, and the dashboard requests carry no `location`, even with a pick remembered from before → AC-1, AC-20
- [ ] On a phone (390 px wide), the picker shows under the header next to the period button; tapping it opens a "Location" sheet; picking a shop changes the button label; no sideways scroll → AC-14, AC-21
- [x] On a copy of a site with history, tick "Track income and expenses by location" → a `backfill_locations` job is queued (RQ dashboard or `bench --site <site> show-pending-jobs`) once per turn on, not on later saves → AC-1, AC-18
- [ ] After the job: POS invoices and their cash journals are at their profile's location; invoices with an automatic shipment are at its location; payments of those invoices are too; manual expenses and journals stay "No location" → AC-18
- [x] Balance Sheet and Trial Balance totals are the same before and after the job → AC-19

### Commands
- [x] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_location_dashboard` → 6 tests OK → AC-1, AC-14, AC-16, AC-19, AC-20
- [x] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_location_backfill` → 5 tests OK → AC-1, AC-18, AC-19
- [x] `bench --site <site> run-tests --app frappe_books` → no failures beyond those the same site already had before this change → AC-20
- [x] `cd frontend && node --test tests/location-models.test.mjs tests/dashboard.test.mjs` → all pass → AC-14
- [x] `cd frontend && yarn test:ui tests/ui/location-tracking.spec.ts` → 11 passed → AC-14, AC-20, AC-21
- [x] Run `bench --site <site> execute frappe_books.accounting.locations.backfill_locations` a second time → no ledger row, document or journal row changes (compare a count of empty `location` values before and after) → AC-18

### Value sourcing checks
- [ ] Dashboard picker memory = browser storage key `books:dashboard-location:<user>`; clear it → the picker starts at "All locations" → AC-14
- [ ] Picker options = `frappe.get_list("Books Location")` with the user's limit applied, plus "All locations", plus "No location" only when `books.locations.limited` is false → AC-14
- [ ] Ledger cards filter Books Ledger Entry `location`; Best sellers and the invoice cards filter the invoice header `location` (an invoice at Shop A with ledger rows elsewhere counts at Shop A) → AC-14
- [ ] Backfill, POS invoice = its `pos_profile` inventory; an invoice with no profile takes POS Settings' inventory → AC-18
- [ ] Backfill, stock posting = its stock ledger entry locations; a shipment from two shops is posted again as one pair per shop; a cancelled one takes its item rows' location only when they all agree → AC-18
- [ ] Backfill, invoice = its automatic transfer's rows when they agree; an invoice billing a transfer it didn't make stays empty → AC-18
- [ ] Backfill, payment = the one location of every invoice it settles; one settling a Shop A and an unlocated invoice stays empty → AC-18
- [ ] Backfill, cash journal = the profile of the opening or closing shift whose `journal_entry` names it → AC-18
- [ ] Backfill only fills empty values: set a document's location by hand first → the job keeps it → AC-18

### Acceptance-criteria coverage
- AC-1 · the turn on queue (once per turn on) and the ignored `location` with tracking off.
- AC-14 · the picker, its options, memory and drop back, the five methods' `location`, and the Account balances label.
- AC-18 · the six backfill steps, the chunked commit, only empty values, and the run twice check.
- AC-19 · "All locations" equals the combined totals; balances unchanged by the backfill.
- AC-20 · the full suite with tracking off shows no new failures (11 modules already fail on this test site, the same way with or without this change).
- AC-21 · every new label is a `t` tag or `_()`; the phone picker and sheet.
