# Review, v16-dashboard-features (spec 0028 per user POS profiles), 2026-11-30

**Reviewed by**: Sonnet 5.5 review subagent (fresh eyes, did not write the code)
**Scope**: 63 files, branch v16-dashboard-features vs 86368e4 (the commit before spec 0028), no uncommitted changes
**Verdict**: Blocked

## Summary
The change gives each user their own POS profile, shift, counter cash account and stock location, and links every POS invoice to its shift. The design is sound and most of it is careful: one counter lock per profile, sales counted by shift link instead of a date range, Decimal money, a server check on every write path, and a thorough test file. One thing will break production: the locked shift read forces an index by a name that fresh tables do not have, so on a newly installed site the POS fails. I checked this against the Frappe source in `/home/user/books-bench/apps/frappe`, so it is confirmed, not guessed. A second review on this branch found the same problem, and it is still in HEAD. The rest are minor gaps against the spec.

## Blockers
### 🔴 `FORCE INDEX (pos_profile_index)` names an index that fresh tables do not have, `frappe_books/commerce/pos.py:35`
**Problem**: The locked read in `open_shift_name(lock=True)` does `query.force_index("pos_profile_index")`. Frappe 16 names this index two ways. When it creates a table (`frappe/database/schema.py:68-71`, `get_index_definitions`) the index is named after the column, `pos_profile`. Only when it alters an existing table (`frappe/database/mariadb/schema.py:87-91`) is it named `pos_profile_index`. `pos_profile` is a new field on Books Pos Opening Shift in this branch. Sites that already exist get `pos_profile_index` from `bench migrate`. Any site that installs the app from now on (a new shop, the warm pool, CI, a new developer bench) gets a table created with the index `pos_profile`. MariaDB answers a `FORCE INDEX` on a key that does not exist with error 1176. Frappe raises it as a plain operational error, so `fresh_counter_read` does not catch it and the user sees HTTP 500.
**Why it matters**: On a fresh site every locked read fails. That is opening a shift, every POS sale (`link_pos_shift`), closing a shift, and reopening by cancelling a close. The whole POS is down on exactly the sites new customers get. The tests passed because they ran on a site that had been migrated.
**Suggested fix**: Drop the `force_index`. The locked query has no `ORDER BY` now, and an equality filter on `pos_profile` already picks that index. Check the plan with EXPLAIN on a table with several profiles and a few hundred shifts. If you still want a hint, look the real name up with `frappe.db.get_column_index("tabBooks Pos Opening Shift", "pos_profile")` (it matches by column, not by name) and cache it. Add a test that runs the locked query on a freshly created table, or asserts on EXPLAIN, so this cannot return.

## Major
None beyond the blocker.

## Minor
### 🟡 Settings location and cash account are not frozen for profiles that inherit them, `frappe_books/frappe_books/doctype/books_pos_settings/books_pos_settings.py:49-51`
**Problem**: The freeze on POS Settings `inventory` and `cash_account` runs only when no profile is named in Settings (`not self.pos_profile and not before.pos_profile`). But `profile_value` (`pos_profiles.py:80-88`) falls back to the Settings value when a profile leaves `inventory` or `cash_account` empty. So with a profile named in Settings, a manager can change Settings' `inventory` while a profile that inherits it has an open shift.
**Why it matters**: That profile's later sales ship from a new location in the middle of its shift. This is the very case AC-12 exists to stop ("its sales and its close use one location"). The cash account is safe because the shift stores it, but the location is not.
**Suggested fix**: Block a change to Settings' `inventory` or `cash_account` while any profile that does not set its own value has an open shift (or simply while any shift is open). Add a test.

### 🟡 `pay_pos_invoice` does not check the caller's profile, `frappe_books/frappe_books/doctype/books_sales_invoice/books_sales_invoice.py:289-295`
**Problem**: The whitelisted method checks only the `submit` right. A cashier who is not allowed on profile B can take a cash payment for a POS invoice of profile B by calling it directly. The cash goes to B's counter account.
**Why it matters**: AC-4 says a profile the user may not use fails "even when called straight through the API". The spec names saves, submits, shifts and reads, so this is a gap around its edge, but it is a real hole in the "server decides" rule in AGENTS.md. The money lands in another shop's till.
**Suggested fix**: Call `check_profile(invoice_profile(doc))` before paying, and add a test.

### 🟡 The Sales Invoice preview and the opening shift preview skip the profile check, `frappe_books/accounting/invoice.py:97-106`, `frappe_books/frappe_books/doctype/books_pos_opening_shift/books_pos_opening_shift.py:63-67`
**Problem**: The spec's API table says `preview` also gets the AC-4 check. The closing shift preview does it (through `set_opening_shift`), but the invoice preview and the opening shift preview do not.
**Why it matters**: Low risk, since a preview saves nothing. A user can still read a disallowed profile's pricing switches and POS customer through it. It is a spec miss.
**Suggested fix**: Add `check_profile(normalise(self.pos_profile))` to both previews for POS documents.

### 🟡 Cancelling an opening shift takes no counter lock, `frappe_books/frappe_books/doctype/books_pos_opening_shift/books_pos_opening_shift.py:91-92`
**Problem**: `before_cancel` only calls `check_profile`. A sale submit locks the profile and links to the open shift. A cancel of that same opening shift does not take the lock, so it can commit between the sale's shift read and its commit. Frappe's link check cannot see a sale that has not committed.
**Why it matters**: A narrow race, but it can leave a sale linked to a cancelled shift, which no close would count.
**Suggested fix**: Take `lock_counter(self.pos_profile)` and a locked re-check for linked sales in `before_cancel`.

### 🟡 `lock_counter` is outside the snapshot guard, `frappe_books/commerce/pos_profiles.py:105-112`
**Problem**: The profile row (or the POS Settings single) is read with `FOR UPDATE` outside `fresh_counter_read`. If a manager saved that row while the request waited, MariaDB 11.8 raises error 1020, and the cashier gets a raw deadlock error (HTTP 500) instead of the translated "try again" message.
**Why it matters**: Rare, and POS Settings is saved more often than a profile. It is the same failure the guard was added for.
**Suggested fix**: Put the lock read inside `fresh_counter_read`.

### 🟡 A return made from the desk takes POS Settings' profile, `frappe_books/accounting/returns.py:33-35`
**Problem**: `pos_profile` and `pos_opening_shift` are not copied by the return mapper (as AC-10 asks), and only the POS sends the current profile. A "Make Return" on a POS sale from the /books desk form therefore normalises to the POS Settings profile. It needs that profile's open shift and puts the stock back in that profile's location.
**Why it matters**: A return of a sale from shop B, made on the desk, lands in shop A's stock and shop A's shift, or is refused with a message about the wrong shop. The old code did not need a shift for a return, so this is a new behavior.
**Suggested fix**: Decide what the desk should do. Either block the desk return of a POS sale with a message ("Make POS returns from the POS"), or send the user's profile when the form opens. Say which in the spec.

### 🟡 Held sale filtering has no frontend test, `frontend/src/utils/posProfiles.ts:84-98`
**Problem**: `heldSaleFilters` decides which drafts a cashier sees (AC-11), including the rule that old drafts with no profile belong to the POS Settings profile. No unit test or Playwright test covers it. `loadCurrentPOSProfile` is covered by the Playwright file, `heldSaleFilters` is not.
**Why it matters**: A wrong filter hides held sales from the cashier who saved them, or shows another shop's drafts.
**Suggested fix**: Add a node test for the three cases (default counter, the Settings profile, another profile).

### 🟡 An unrelated change is mixed into this branch, `frappe_books/subscription/remote.py:118-131`
**Problem**: `control_ping` now returns `host` (spec 0014 AC-23), and `test_subscription_remote.py` changed with it. It has nothing to do with spec 0028.
**Why it matters**: It makes the diff harder to review and to revert on its own. The change itself looks fine: the answer is signed and an unsigned call gets no host.
**Suggested fix**: Say so in the PR description, or split it into its own commit range.

### 🟡 `verify.md` is stale, `docs/specs/0028-per-user-pos-profiles/verify.md:78`
**Problem**: The coverage list still says "AC-14 ... not built yet (step 4: upgrade patch)", while the patch, its tests and the open shifts report exist. Line 32 says 14 tests and line 62 says 19, while the file now has 31. The spec status is still "In Progress".
**Why it matters**: The verify file is the proof people read before merge. It under reports what was built.
**Suggested fix**: Update the AC-14 line and the counts, and tick step 4.

### 🟡 The locked shift read walks the profile's whole shift history, `frappe_books/commerce/pos.py:30-43`
**Problem**: With the date order gone, the locked query scans every opening shift of the profile (and joins each one's closing rows), and the open/closed test is only a filter. Under REPEATABLE READ each sale submit locks all of them, plus gap locks next to the profile's index entries.
**Why it matters**: Grows with shop history (a daily shift for three years is about a thousand rows locked per sale). Writes of draft shifts for a neighbouring profile can wait on the gap. Unverified without two live connections.
**Suggested fix**: Narrow the locked read to candidate rows, for example by storing the open shift name on the locked profile row, or filter `docstatus = 1` and `closing.name IS NULL` through an index.

## Nits
- ⚪ `frappe_books/commerce/pos_profiles.py:115`, `fresh_counter_read` turns a refused read into a message but does not make the read fresh. A name like `refused_read_means_try_again` says what it does.
- ⚪ `frappe_books/frappe_books/doctype/books_sales_invoice/books_sales_invoice.py:50-90`, the regenerated typing block dropped `loyalty_points_amount` and `total_discount` (and other files had import lines reflowed). It is noise in a spec 0028 diff.
- ⚪ `frappe_books/patches/link_pos_shifts_to_profiles.py:6`, the patch imports `SETTINGS` from app code. A patch should stay stable if that module is renamed, so use the literal doctype name.
- ⚪ `frontend/models/baseModels/POSProfile/PosProfile.ts:18-24` and `frontend/src/utils/pos.ts:8-12`, Prettier only reflows, unrelated to the feature.

## Strengths
- One counter lock for open, close, reopen and sale submit, with the locked reads and the close's totals handled for MariaDB snapshot isolation and a clear translated "try again".
- Cash is counted by shift link (`pos_opening_shift`), not by a date window, and all money stays Decimal with `rounded`. The close credits the account its opening debited, and a late payment uses the shift's stored account.
- `check_profile` runs in the controllers (`validate`, `before_submit`, `before_cancel`) so a direct API call is refused, and the profile on a held sale cannot be changed.
- The upgrade patch uses direct SQL in batches, processes the latest shift first so overlap goes to the later one, and only fills empty fields. It is covered by tests including cancelled shifts and a missing counter account. The `open_shifts_report` for rollback is a nice touch.
- The tests are broad (31 Python tests, 6 Playwright tests) and each marks the AC it covers.

## Test coverage
Covered well: two profiles selling and closing side by side, profile and counter lock races (open, sale, close), permissions (a cashier on another profile), fallback with no listed users, late cash payment account, returns under the refunding profile, amend, held sale profile, frozen location and cash account, turning POS off, the shift lists, the patch and its edge cases, and the picker flow on desktop and phone.
Not covered: the locked shift query on a freshly created table or its plan (this is how the blocker got through), a Settings change of location with an inheriting profile open, `pay_pos_invoice` by a user of another profile, previews with a disallowed profile, a cancel of an opening shift racing a sale, a desk return of a POS sale, and `heldSaleFilters`.
