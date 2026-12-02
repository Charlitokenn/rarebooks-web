# Verify: Opening stock on a Material Receipt · spec 0031 · updated 2026-12-02
_Steps derived from spec 0031 acceptance criteria. `/check verify` runs these; `/test` locks the durable ones._

## UI / manual

Sign in to /books as a Books Manager unless a step says otherwise. Use a new item with Track Inventory for each step that needs "no history".

- [x] New Stock Movement, Movement Type **Material Issue** → no **Opening stock** box. Switch to **Material Receipt** → the box shows next to the type, unticked → AC-1
- [x] Tick the box, switch to **Material Transfer**, wait a moment, switch back to **Material Receipt** → the box is unticked again → AC-1
- [x] Tick the box, add a row for a new item at Stores, quantity 4, rate 10, save and submit → **View** > **Accounting entries** shows Stock In Hand debit 40 and Opening Balance Equity credit 40, and no Stock Adjustment row; the Profit and Loss report does not change → AC-2
- [x] Same as above without the tick → Stock In Hand debit 40, Stock Adjustment credit 40, exactly as before → AC-3
- [x] Submit a Material Issue, a Material Transfer and a Manufacture dated after any opening → each posts as before (Transfer posts nothing) → AC-3
- [ ] Sign in as a Books User, make a ticked receipt and save it → saved. Click **Submit** → refused with "Only a Books Manager can submit opening stock." Sign in as a Books Manager and submit the same draft → submitted → AC-4
- [x] As a Books User, call submit through the API (`POST /api/v2/method/run_doc_method` with `method: submit`) on a ticked draft → refused with the same message → AC-4
- [x] Ticked row for an item whose default rate is 0, rate left at 0 → save refused with "Opening stock row 1 needs a rate above zero." Same row unticked → saves. Ticked row at 0 for an item with default rate 50 → saves with rate 50 → AC-5
- [x] Item with a plain receipt at Stores dated last week → ticked receipt for it at Stores refused with "… already has stock history at Stores." The same item at another location → submits → AC-6
- [ ] Batch item: a plain receipt of batch A at Stores, then a ticked receipt of batch B at Stores → refused → AC-6
- [ ] Serialized item: receive serial S at a second location, issue it, then a ticked receipt with serial S at Stores → refused with "Serial number S already has stock history." → AC-6
- [x] Ticked receipt with two rows of the same new item at Stores → submits, stock is the sum → AC-6
- [x] Two browser tabs as two managers, each with a ticked draft for the same new item at Stores; click Submit in both at once → one submits; the other is refused with the history message or "Someone else changed this stock just now. Try again."; only one opening posts → AC-7
- [x] After an opening at date D for an item at Stores: a plain receipt dated before D, a plain receipt dated exactly D, a purchase receipt into Stores dated before D, and a transfer into Stores dated before D → each refused with "… at Stores has opening stock from SMOV-… on …. Date this entry after it." A receipt dated after D → submits → AC-8
- [x] Purchase invoice with automatic stock transfer into Stores, dated before D → refused with a message starting "Invoice PINV-…:" → AC-8
- [x] Clear **Opening Stock Equity** in Inventory Settings (while no opening receipt exists) → a ticked receipt is refused with "Set Opening Stock Equity in Books Inventory Settings."; a plain receipt submits → AC-9
- [ ] Cancel an opening receipt that nothing else touched → its accounting entries are reversed (equity back to 0). Duplicate it with the same serial numbers and submit → submits → AC-10, AC-6
- [x] Opening receipt, then any later receipt of the same item at Stores → cancelling the opening is refused with "Cancel the later stock entries for … at Stores first." → AC-10
- [x] After an opening exists, submit a plain receipt dated between two later documents (a backdated entry that restates stock) → the opening's accounting entries still credit Opening Stock Equity → AC-11
- [x] Inventory Settings: pick an Asset account, then a group Equity account for **Opening Stock Equity** → each refused. Clear it while a submitted opening exists → refused with "… cannot be cleared." Change it to another Equity ledger → saves → AC-12
- [x] Stock Movement list → an **Opening stock** column shows "Yes" on ticked receipts and blank on others; the Filter dropdown offers **Opening stock** and filters by it; a submitted ticked receipt shows the box ticked and read only → AC-14
- [x] rarebooks.cc docs: **Stock Movement** has an **Opening Stock** section with the rules and the correcting journal entry (debit Stock Adjustment, credit Opening Balance Equity); **Inventory Settings** lists **Opening Stock Equity** → AC-16

## Commands

- [ ] `bench --site <site> migrate` on a site set up with the standard chart → Books Inventory Settings `opening_stock_equity` is "Opening Balance Equity"; running migrate again changes nothing; on a site that already had a value, it is kept → AC-13
- [ ] Run the setup wizard with a country chart that has no "Opening Balance Equity" (for example India) on a fresh site → `opening_stock_equity` stays empty → AC-13
- [ ] On a fresh local developer site, `bench --site <site> execute frappe_books.demo.shop.seed --kwargs '{"currency": "TZS"}'` → the opening receipt is ticked, there is no "Opening stock" journal entry, and the Opening Balance Equity and Stock Adjustment balances equal those of an earlier seeded `shots-tzs` site → AC-15
- [x] `bench --site <site> run-tests --app frappe_books --module frappe_books.frappe_books.doctype.books_stock_movement.test_books_stock_movement` → all pass → AC-1 to AC-12 (50 passed on books-test, 2026-12-02)
- [x] `bench --site <site> run-tests --app frappe_books --module frappe_books.frappe_books.doctype.books_setup_wizard.test_books_setup_wizard` → all pass → AC-13 (21 passed on books-test, 2026-12-02)
- [ ] `cd frontend && npx playwright test tests/ui/stock-forms.spec.ts --trace off` → the opening stock test passes → AC-1, AC-14
- [ ] On MariaDB 11.8 (CI), run the concurrency test → passes, the second submit refused either way → AC-7

## Value sourcing

- [x] Credit account: change **Opening Stock Equity** to a second Equity ledger, submit a new opening → it credits the new account, earlier openings stay on the old one → Value sourcing (post, credit account)
- [ ] Amount per location: a ticked receipt with rows at two locations → one Stock In Hand and equity pair per location, each for that location's value → Value sourcing (amount, row location)
- [ ] Role check: a user with only System Manager (no Books Manager) submits a ticked receipt → allowed → Value sourcing (submit check)
- [ ] History reads every batch and date at the row's `to_location`, not the default location: a row whose location was changed from Stores to another location with no history → submits → Value sourcing (history check)
- [x] Rate check reads the stored rate after the item default fills it (see the AC-5 step) → Value sourcing (rate check)
- [ ] Backdating names the latest opening: two openings of the item at two locations, a transfer between them dated before both → the message names the later one → Value sourcing (backdating check)
- [ ] Invoice name comes from the invoice that made the transfer, not from a transfer made by hand: a purchase receipt made from a purchase invoice (Create > Purchase Receipt) into the opening's location, dated before the opening → the message has no "Invoice …:" prefix → Value sourcing (invoice name)
- [x] Cancel guard counts entries from any other document at the row's location (see the AC-10 step) → Value sourcing (cancel guard)
- [x] List column reads `is_opening_stock` (see the AC-14 step) → Value sourcing (list and form)
- [ ] Setup default is matched by exact name and type only: rename "Opening Balance Equity" or make it a non Equity ledger on a scratch site, then run the patch with the field empty → it stays empty; Retained Earnings is never picked → Value sourcing (setup and patch)
- [ ] Settings clear check reads only submitted openings: with only a draft or cancelled opening, clear the field → allowed → Value sourcing (settings clear check)

## Not run on a real site

- AC-15 (the demo seed) and the AC-6 batch and serial steps were not run: demo-us is hosted, which the seed refuses, and batches and serial numbers are off there. The engineer accepted them on the code and the automated tests on 2026-12-02.

## Acceptance criteria coverage

- AC-1: UI steps 1, 2; Playwright command
- AC-2: UI step 3
- AC-3: UI steps 4, 5
- AC-4: UI steps 6, 7
- AC-5: UI step 8
- AC-6: UI steps 9 to 12, 17
- AC-7: UI step 13; MariaDB 11.8 command
- AC-8: UI steps 14, 15
- AC-9: UI step 16
- AC-10: UI steps 17, 18
- AC-11: UI step 19
- AC-12: UI step 20
- AC-13: migrate and setup wizard commands
- AC-14: UI step 21; Playwright command
- AC-15: demo seed command (not yet run: this container cannot create a fresh site)
- AC-16: UI step 22
