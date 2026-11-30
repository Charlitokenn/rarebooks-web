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
- [ ] Submit an expense at Shop A, then try to change its Location through the API → refused (update after submit) → AC-10
- [ ] P&L: pick Shop A → only Shop A's income and expense rows; Shop B → only Shop B's; All locations → the same totals as before tracking; No location → only rows with no location → AC-11, AC-19
- [ ] P&L on a phone with tracking on → the Location chip is first and visible without scrolling → AC-11, AC-21
- [ ] As a user limited to Shop A, P&L with "No location" (`location: "__none__"`) → refused; the filter does not list "No location" → AC-11

## Commands
- [ ] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_location_tracking` → 20 tests OK → AC-1, AC-2, AC-3, AC-10, AC-11
- [ ] `cd frontend && yarn test:ui tests/ui/location-tracking.spec.ts` → 4 passed → AC-1, AC-3, AC-11, AC-13, AC-20, AC-21
- [ ] After submitting an expense at Shop A: `frappe.get_all("Books Ledger Entry", {"voucher_no": <expense>}, ["location"])` → every row Shop A; after cancel, the mirror rows also Shop A → AC-2
- [ ] `frappe.db.get_column_index("tabBooks Ledger Entry", "location", unique=False)` → an index exists → AC-2

## Value sourcing checks
- [ ] Ledger row `location` = the expense header `location` (vary the header, check the rows follow) → AC-2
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
