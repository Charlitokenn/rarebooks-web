# Verify: Per user POS profiles · spec 0028 · updated 2026-11-30
_Steps derived from spec 0028 acceptance criteria. `/check verify` runs these; `/test` locks the durable ones. This covers Build plan steps 1 to 3; step 4 (upgrade patch, rollback report) adds its own steps when built._

Setup on a v16 site: POS on; two locations "Shop A" and "Shop B" with 5 of one tracked item each; profile A (location Shop A, Counter Cash Account "Shop A Counter", users: cashier u1); profile B (location Shop B, no counter account, users: cashier u2); POS Settings names no profile and has its own Counter Cash Account and Write Off Account.

## UI / manual
- [x] As u1, open /books POS → open a shift with 0 cash → the shift record shows POS Profile A and Counter Cash Account "Shop A Counter" → AC-5, AC-6
- [x] As u2 at the same time, open the POS → open a shift → succeeds while A's shift is open; it shows profile B and POS Settings' counter account → AC-5, AC-6
- [x] As u1, sell 1 item paid in cash; as u2, sell 2 → Shop A stock is 4, Shop B stock is 3; each invoice shows its POS Profile and POS Opening Shift (read only) → AC-8, AC-9
- [x] As u1, close A's shift counting 10 → expected cash is A's sales only (10), B's shift stays open; the closing journal credits "Shop A Counter" → AC-6, AC-7
- [x] As u2, close B's shift → expected cash is B's sales only; the journal credits POS Settings' counter → AC-6, AC-7
- [x] As u1 with A's shift closed, try to sell → "Open a POS shift for A before submitting a POS invoice." → AC-8
- [x] As u1, hold a sale; open the held list → it lists the held sale; as u2 the held list does not show it → AC-11
- [x] As u1 with A open, make a return of a sale B made → the refund links to A's shift, stock goes back to Shop A, its cash counts in A's close → AC-10
- [x] With A's shift closed, try a return as u1 → "Open a POS shift for A before refunding a POS invoice." → AC-10
- [x] Print a POS invoice of profile A when A has its own POS Print Template → that template is used, not POS Settings' profile's → AC-8
- [x] Set A to "Ignore Pricing Rule" and "Can Change Rate" off, B the other way → a sale under A ignores pricing rules and refuses a changed rate; under B it doesn't → AC-8
- [x] Give A a POS Customer → a new POS sale under A starts with that customer; under B with the Books Defaults POS customer → AC-8
- [x] Turn Point of Sale off in Inventory Settings while A and B have open shifts → "Close the open POS shifts for A, B before disabling Point of Sale." → AC-15

## Commands
- [x] As u1 through the API, save a POS invoice with `pos_profile` B → refused "You are not allowed to use POS profile B." → AC-4
- [x] As u1, call `get_open_shift` with `pos_profile` B, and `get_stock_location` with `is_pos` true and `pos_profile` B → both refused → AC-4
- [x] As u1, submit a closing shift for B's opening shift → refused; as a Books Manager → closes → AC-4, AC-7
- [x] As u1, `frappe_books.commerce.pos_profiles.get_pos_profiles` → only A, with location Shop A and its open shift; as a manager → the default counter (`null`) first, then every profile → AC-2
- [x] Submit a second opening shift for A while one is open → "A POS shift is already open for A." → AC-5
- [x] Save a draft POS invoice under A, then save it with `pos_profile` B → "This sale belongs to POS profile A." → AC-11
- [x] Add u1 twice to A's Users → "User u1 is listed more than once."; set A's Counter Cash Account to a receivable → refused → AC-1
- [x] On a site where no profile lists users and POS Settings names profile P: open, sell and close without sending a profile → every record carries profile P, POS Settings' counter is used → AC-2, AC-13
- [x] After A's shift closes, take a late cash payment of an A invoice (`make_payment`) → it defaults to "Shop A Counter" → AC-6
- [x] Amend a cancelled POS invoice of A → the amend keeps profile A, has no shift until submit, then links A's current open shift → AC-8
- [x] `bench --site <site> run-tests --module frappe_books.tests.test_pos_profiles` → OK (14 tests) → AC-1, AC-2, AC-4 to AC-11, AC-13

## Value sourcing
- [x] POS load: `get_pos_profiles` reflects the Users rows, POS Settings' profile and the manager right; remove u1 from A → u1's list falls back to POS Settings' profile → AC-2
- [x] Open shift `pos_profile` = the POS's current profile; `cash_account` = the profile's, else POS Settings' (change the profile's account between two shifts and check each stored value) → AC-6
- [x] Close shift: profile and counter account come from the opening shift, even if the profile's account changed after it opened → AC-6, AC-7
- [x] Close shift expected amounts: payments of invoices linked to the shift only, not the time range (a B sale inside A's time range is not counted) → AC-7
- [x] Close shift write off account: POS Settings' for both A and B → AC-6
- [x] POS invoice `pos_profile`: the POS's current profile; `pos_opening_shift`: set at submit to that profile's open shift → AC-8
- [x] POS invoice location, customer, pricing switches, print template: from its profile, else POS Settings (clear A's value and check the fallback) → AC-8
- [x] Any POS call without a profile: read as POS Settings' profile → AC-2
- [x] POS return: the refunding POS's profile and shift, not the original's → AC-10
- [x] Print: the printed invoice's profile template, else POS Settings' profile's → AC-8

## Step 3: picker, frozen counters, shift lists (added 2026-11-30)
- [x] As u1 (listed only on A), open /books POS → no picker, the header badge reads "A", no "Switch profile" → AC-3
- [x] As an unlisted cashier on a site whose POS Settings names no profile → the header reads "Default counter" → AC-2, AC-3
- [x] List u1 on A and B, open the POS → the picker lists A and B, each with its location and "Shift open" or "No open shift" → AC-3
- [x] Pick B → the header reads "B" and the open shift dialog (if any) is B's; reload → the POS opens on B with no picker → AC-3
- [x] "Switch profile" → the picker shows with B ticked; Cancel keeps B; pick A → the header reads "A", items and stock follow A's location → AC-3, AC-9
- [x] With an item in the cart, "Switch profile" → the toast "Hold or clear this sale before you switch profile." and no picker → AC-3, AC-11
- [x] Remove u1 from B while B is remembered, reload → the picker shows again → AC-3
- [x] Same steps at phone width (390 wide) → the picker is a bottom sheet, the subtitle line shows the profile, the ⋯ menu has "Switch profile" → AC-3
- [x] With A's shift open, change A's Inventory or Counter Cash Account on the profile form → "Close the open POS shift for A before changing its location or cash account."; adding a user to A saves → AC-12
- [x] With the default counter's shift open, change POS Settings' Inventory or Counter Cash Account → refused naming "the default counter" → AC-12
- [x] With POS Settings naming P and P's shift open, change POS Settings' POS Profile → "Close the open POS shift for P before changing the POS profile." → AC-12
- [x] Cancel an opening shift that has sales → Frappe's link check refuses; close it instead → AC-12
- [x] The POS Profile form shows Counter Cash Account (placeholder "POS Settings' Counter Cash Account") and the Users table → AC-1
- [x] Opening and closing shift lists show a POS Profile column and filter by it → AC-15
- [x] `yarn test:ui tests/ui/pos-profiles.spec.ts` → 6 passed → AC-3
- [x] `bench --site <site> run-tests --module frappe_books.tests.test_pos_profiles` → OK (19 tests) → AC-1 to AC-13, AC-15

## Acceptance-criteria coverage
- AC-1 … Users table and counter account checks (Commands)
- AC-2 … get_pos_profiles, no profile normalising, value sourcing
- AC-3 … step 3 UI steps (picker, remembered pick, header, switch) and `tests/ui/pos-profiles.spec.ts`
- AC-4 … API refusals (Commands)
- AC-5 … two shifts at once, second shift for A refused
- AC-6 … counter accounts on open, close and late payment
- AC-7 … close counts by shift link, anyone allowed may close
- AC-8 … shift link at submit, profile driven values, amend
- AC-9 … stock leaves each profile's location
- AC-10 … returns under the refunding profile
- AC-11 … held drafts keep their profile, held list filter
- AC-12 … step 3 frozen location, cash account and POS Settings profile steps
- AC-13 … site with no listed users
- AC-14 … not built yet (step 4: upgrade patch)
- AC-15 … turn POS off guard, shift list profile column and filter
- AC-16 … every new string uses `_()` (server) or `t` (POS picker, header, switch toast)
