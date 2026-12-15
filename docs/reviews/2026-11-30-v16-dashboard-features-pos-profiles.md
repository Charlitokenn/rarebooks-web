# Review, v16-dashboard-features (spec 0028 per user POS profiles), 2026-11-30

**Reviewed by**: Sonnet 5.5 review subagent (author on a different model)
**Scope**: 58 files (docs excluded), branch range 86368e4..HEAD, scoped to spec 0028
**Verdict**: Changes requested

## Summary
The change threads a profile through shifts, invoices, payments, stock and the POS UI, and follows the spec closely: one shared `pos_profiles.py`, `check_profile` in controllers, nullable fields, an idempotent SQL patch, and good Python tests (27). The headline risk is that the counter lock is probably not enough under MariaDB REPEATABLE READ: the check that follows the lock reads a snapshot taken before it, and the two connection tests only prove the second connection waits, not what it sees afterwards. A few spec items (preview checks, AC-4 on preview) are unfinished.

## Major
### 🟠 Counter lock may be followed by a stale snapshot read, `frappe_books/commerce/pos.py:18` (used from `books_pos_opening_shift.py:76-79`, `books_sales_invoice.py:198-201`, `books_pos_closing_shift.py:61-64`)
**Problem**: `lock_counter` takes `SELECT ... FOR UPDATE` on the profile row, then `open_shift_name` runs a plain (consistent) read. By `before_submit`, the transaction has already done plain reads (document load, `check_profile`, `validate`), so under REPEATABLE READ its snapshot predates the wait. After the first transaction commits, the second one's `open_shift_name` still sees the old snapshot: it does not see the other's new opening shift (two open shifts for one profile), nor a just-submitted closing shift (a sale linked to a closed shift, which the close never counted). MariaDB 11.8 `innodb_snapshot_isolation` only errors on locking reads of changed rows, and the profile row itself is not modified, so nothing flags it.
**Why it matters**: This is the exact invariant of AC-5 and AC-8 (one open shift, no sale linked to a closing shift). The failure is a rare race, but it silently corrupts shift totals.
**Suggested fix**: Read the open shift with a locking read while the lock is held (for example `for_update` on the shifts query, or re-read through a locking select), and extend the two connection tests so the second connection waits, then proceeds after the first commits, and asserts it fails with "already open" or "no open shift" instead of only timing out. If I am wrong about the snapshot (Frappe sets READ COMMITTED somewhere I did not find), the extended test will show it.

## Minor
### 🟡 Preview methods skip the AC-4 check, `accounting/invoice.py:97`, `books_pos_opening_shift.py:64`
**Problem**: The spec's API table lists `preview` of sales invoice and opening shift under "plus AC-4 check". Invoice `preview` runs `_populate_pos_defaults` with the sent `pos_profile`, so a user not allowed on profile B can read B's POS customer and rules. The opening shift `preview` does no profile check (closing shift preview does, through `set_opening_shift`).
**Why it matters**: Small information leak and a gap against the written contract; no ledger effect.
**Suggested fix**: Call `check_profile(normalise(self.pos_profile))` in both previews for POS documents, and add a test.

### 🟡 Opening shift cancel takes no counter lock, `books_pos_opening_shift.py:92`
**Problem**: `before_cancel` only checks the profile. A cancel racing an invoice submit on the same profile relies on Frappe's link check, which does not see the other transaction's uncommitted invoice.
**Why it matters**: A sale could link to a shift being cancelled. Narrow, and the cancel path was unlocked before this change too.
**Suggested fix**: Take `lock_counter(self.pos_profile)` in `before_cancel`, then re-run the link check or the open-shift read as above.

### 🟡 Patch idempotence relies on both fields being empty, `patches/link_pos_shifts_to_profiles.py:27-33`
**Problem**: Shifts are filled only when `cash_account` and `pos_profile` are both empty; the spec says "shifts whose `cash_account` is empty". Idempotent and safe on a first run, but a shift that has a profile and an empty cash account (Settings had no cash account) is never revisited, and `fill_closing_shifts` only copies a non-empty profile. This matches the tests but differs from the spec wording.
**Suggested fix**: Keep as is if intended, and say so in the patch docstring or loosen to the spec condition.

### 🟡 Held sale list assumes one default, `frontend/src/utils/posProfiles.ts:80-92`
**Problem**: For the Settings profile the list includes unprofiled drafts (right). For a profile that is not the Settings one, drafts with no profile are hidden even though the server counts them as Settings' profile, which is also correct; but a user allowed only on a listed profile never sees legacy unprofiled drafts, and nothing says so. Acceptable by spec; noting it for the verify pass.

## Nits
- ⚪ `books_sales_invoice.py:50-90`, the regenerated typing block dropped `loyalty_points_amount` and `total_discount`; also unrelated Prettier reflow in `Invoice.ts`, `pos.ts` and `POS.vue` widens the diff.
- ⚪ `frontend/src/utils/posProfiles.ts:46`, with zero allowed profiles (POS off) the picker opens empty; show a message or leave the POS.
- ⚪ `demo/shop.py` is listed in the spec's change list but untouched; it works through controllers with the Settings profile, so confirm with the seed test.

## Strengths
- One module (`pos_profiles.py`) owns allowed profiles, checks, values and the lock; no `pricing.pos_setting` or `counter_cash_account` reads remain outside it, and POS Settings reads are limited to the intended shared fields (`default_account`, `write_off_account`).
- Permission checks sit in controller `validate` and `before_cancel`, plus whitelisted `get_open_shift`, `get_stock_location` and `get_sale_shortfalls`, so API calls are refused, not just hidden.
- The payment counter account comes from the invoice's shift, so late cash payments clear the right account; the close credits the account the opening debited.
- The patch uses batched direct SQL, skips cancelled shifts, resolves overlaps to the latest opening, and has a fixture test plus a rollback report.
- Remembered pick is stored per user, validated against the server list, and storage failures are caught.

## Test coverage
Good: 27 Python tests cover side by side profiles, permissions, normalising, returns, amends, frozen fields, patch, report and two lock tests; Playwright covers the picker and phone view. Gaps: the lock tests prove waiting, not the post-release outcome (see the Major); no test for preview permission; no test that a cashier removed mid shift is refused on the next sale (AC-12 text).
