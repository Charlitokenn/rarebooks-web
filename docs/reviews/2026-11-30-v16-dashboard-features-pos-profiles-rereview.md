# Review, v16-dashboard-features (spec 0028 per user POS profiles), re-review, 2026-11-30

**Reviewed by**: Sonnet 5.5 review subagent (author on a different model)
**Scope**: 58 files (docs excluded), branch range 86368e4..HEAD, plus fix commit 4c2b84e; no uncommitted changes
**Verdict**: Changes requested

## Summary
Fix 4c2b84e is well aimed: every caller that holds the counter lock now passes `lock=True`, the preview and read paths correctly stay plain, and the COALESCE removal lets the query use the `pos_profile` index. The headline concern is the engine it was validated on. The local bench runs MariaDB 10.11, but CI and production target 11.8, where `innodb_snapshot_isolation` is ON by default: a locking read that meets a row committed after the transaction's snapshot fails with error 1020 instead of reading it. If that holds, the fix turns the silent corruption into an error, and the three new tests would fail on the CI database. Four earlier findings are unchanged. I could not run anything against a database (told not to), so the 11.8 behaviour and the lock scope below are reasoned from code and Frappe sources, not observed.

## Status of the earlier findings
| Earlier finding | Status | Evidence |
|---|---|---|
| Major: stale snapshot after the counter lock | Partly fixed | All four lock sites now read with `FOR UPDATE` (`books_pos_opening_shift.py:79`, `books_sales_invoice.py:201`, `books_pos_closing_shift.py:64`, `:83`, `:121`). Works where locking reads see the latest committed rows (10.11, where the tests were run). On 11.8 see new Major 1. |
| Minor: previews skip the AC-4 check | Still open | `check_preview_permission` (`permissions.py:12`) checks only create/write rights. Invoice `preview` (`accounting/invoice.py:97`) and opening shift `preview` (`books_pos_opening_shift.py:64`) never call `check_profile`; `check_profile` is not called from any preview. |
| Minor: opening shift cancel takes no lock | Still open | `before_cancel` is still `check_profile(self.pos_profile)` only (`books_pos_opening_shift.py:92`). |
| Minor: patch idempotence needs both fields empty | Still open | `patches/link_pos_shifts_to_profiles.py` `fill_opening_shifts` still has `cash_account = '' and pos_profile = ''`; docstring says "only empty fields", not the spec wording. |
| Minor: held sale list assumes one default | Still open (verify note, by spec) | Frontend untouched by the fix. |
| Nits (typing block, empty picker, demo/shop.py) | Still open | The fix touched only backend files and tests. |

## Major
### 🟠 1. Locking reads fail under MariaDB 11.8 snapshot isolation, so the fix and its tests are unproven on the target database, `frappe_books/commerce/pos.py:34-36`, `:131-132`
**Problem**: CI runs `mariadb:11.8` (`.github/workflows/ci.yml:45`), REPEATABLE READ. From 11.6.2 `innodb_snapshot_isolation` defaults to ON: a `SELECT ... FOR UPDATE` that reaches a row committed after the transaction's read view returns error 1020 (ER_CHECKREAD) rather than the newer row. Frappe maps 1020 to a deadlock error (`frappe/database/mariadb/database.py:28`), and its own drainer code says 11.6+ "rejects the locking read" under a repeatable read snapshot (`automation_engine/drainer.py:63`). The scenarios the fix targets are exactly that: the second open finds the first's new shift row, the sale finds the new closing row through the join, the close finds new invoice rows. The three new tests assert a `ValidationError` ("already open", "Open a POS shift for") or an expected amount of 10; on 11.8 I expect a deadlock/ER_CHECKREAD error instead. The author ran them on 10.11 (`mysqld 10.11.14` is the local server) where snapshot isolation does not exist.
**Why it matters**: On 11.8 the corruption is turned into a failed submit that the user must retry, with a "deadlock" style message, and CI is likely to go red on three tests. If I am wrong and the setting is off or Frappe lowers the isolation, the code is fine, so run the three tests on 11.8 first.
**Suggested fix**: Run `IntegrationTestPosCounterLock` against the CI image. If they fail, choose one: (a) catch the deadlock error in the three submit paths and raise a clear "another user changed this counter, try again" message, and let the tests expect that on 11.8; or (b) run these submits at READ COMMITTED, set before the transaction's first read (the drainer's `read_committed()` is a model), so the locking read and every plain read after the lock see the latest data. Also record in `frappe_books/AGENTS.md` that this line has two database behaviours.

## Minor
### 🟡 2. Lock scope per profile is not guaranteed by the query, `frappe_books/commerce/pos.py:29-36`
**Problem**: The query is `... LEFT JOIN closing ... WHERE ... ORDER BY opening_date DESC LIMIT 1 FOR UPDATE`. `opening_date` is also indexed (`search_index: 1`), so with `LIMIT 1` the optimizer may walk that index backwards and filter by profile, locking every opening row it scans (all profiles) plus joined closing rows, until it finds a match; with no open shift (the normal case for an open and for the first sale check) that is the whole table. Even on the `pos_profile` index path it locks every historic shift of the profile (and their closing rows) on every sale, since the open/closed test is a residual filter. The two possible lock orders (date index versus profile index) are what turn cross profile blocking into deadlocks. Nothing in the tests uses two profiles.
**Why it matters**: A sale or close on profile A could wait on, or deadlock with, profile B, which is what the profile lock was meant to prevent, and the rows locked grow with shop history. Unverified: needs EXPLAIN on a table with several profiles and a few hundred shifts.
**Suggested fix**: Check EXPLAIN for both branches (profile set, and `IS NULL OR = ''`). If it is not a `ref`/`ref_or_null` on `pos_profile`, force the index, or lock only what is needed: keep the open shift on the locked profile row, or lock with a narrower query that has `docstatus = 1` and the closing check in a subquery. Add a test with two profiles where B's sale submits while A's counter lock is held.

### 🟡 3. Regression tests leave committed records behind, `frappe_books/tests/test_pos_profiles.py:520-527`
**Problem**: Cleanup cancels submitted docs, deletes their ledger entries and deletes the doc, but the cash journals the shifts create (`journal_entry` on opening and closing, cancelled by `on_cancel`) are never kept or deleted, so cancelled Journal Entry rows and their ledger entries stay committed, pointing at deleted shifts. The sale in the third test also submits stock and payment side effects; only the payments are kept, and I did not see stock ledger rows removed. If the cancel of a kept doc throws (for example a sale cancel after its shift closed), the rest of the cleanup is skipped and the profile and accounts leak. Number series counters also advance.
**Why it matters**: Test pollution of the shared test site, and later tests that sum journals or ledgers may see it.
**Suggested fix**: Keep the journal entries (read `journal_entry` from each shift) and any stock rows, delete them too, and wrap each cleanup step so one failure does not stop the others.

### 🟡 4. Previews still skip the AC-4 profile check (carried over), `books_pos_opening_shift.py:64`, `accounting/invoice.py:97`
Unchanged from the first review. Add `check_profile(normalise(self.pos_profile))` for POS documents in both previews, plus a test.

### 🟡 5. Opening shift cancel takes no lock (carried over), `books_pos_opening_shift.py:92`
Unchanged. Take `lock_counter` in `before_cancel` and re-check for a linked sale or closing shift with a locking read.

### 🟡 6. Frozen counter check reads plainly (new, narrow), `commerce/pos_profiles.py:116`
`validate_frozen_counter` calls `open_shift_name(profile)` without the lock, so a manager changing the location or cash account while an open is being submitted (AC-12) can pass. Acceptable if the profile row lock is also taken there; today it is not. Take `lock_counter(profile)` then the locking read when the changed value is a frozen field.

### 🟡 7. Patch idempotence wording (carried over), `patches/link_pos_shifts_to_profiles.py:27-33`
Unchanged; state the intent in the docstring or loosen to the spec condition.

## Nits
- ⚪ `books_sales_invoice.py:50-90`, regenerated typing block dropped `loyalty_points_amount` and `total_discount`, plus unrelated Prettier reflow (unchanged).
- ⚪ `frontend/src/utils/posProfiles.ts:46`, empty picker with zero allowed profiles (unchanged).
- ⚪ `commerce/pos.py:131`, `_read` is a thin wrapper; fine, but its docstring should say it exists to choose a locking read.
- ⚪ Fix commit trailer names a different model than the session attribution; cosmetic.

## Strengths
- Every lock holder is covered: opening before_submit, closing before_submit and before_cancel (reopen check), sale `link_pos_shift`, and the close's totals through `set_closing_amounts(lock=True)`; `preview`, `get_open_shift`, `get_pos_profiles`, `open_shifts` and the Settings check correctly stay plain and read only.
- Dropping COALESCE keeps the exact old semantics (`''` and NULL equal the default counter, a named profile matches only itself) and allows index use; `FOR UPDATE` after `LIMIT` is valid MariaDB syntax through pypika (`ORDER BY ... LIMIT 1 FOR UPDATE`), and Frappe's `get_query(for_update=...)` ignores permissions by default, matching the old `get_all`.
- `transacted_amounts` locks the invoices, payment references and payments it sums, so the close counts a sale committed during its wait; the lookups hit indexed fields (`pos_opening_shift`, `reference_name`, primary key).
- The new tests are well designed: they establish the second connection's snapshot with a read before the first commits, and the frappe context managers do not end the transaction on exit, so the snapshot really persists into the later block; they assert the outcome, not just the wait.

## Test coverage
30 tests in `test_pos_profiles.py`. The three new tests exercise the stale snapshot on a database where a locking read returns the newer row (10.11), not on the CI database (see Major 1). Still missing: two-profile lock independence (Minor 2), preview permission, cancel racing a sale, a cashier removed mid shift (AC-12 text).
