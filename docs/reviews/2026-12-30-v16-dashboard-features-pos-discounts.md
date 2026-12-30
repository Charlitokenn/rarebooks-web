# Review, v16-dashboard-features, 2026-12-30

**Reviewed by**: a different model from the one that wrote the code
**Scope**: 74 files, feature 51 (spec 0050) only. 70 in rarebooks-web from b7bc1678, 4 in rarebooks-site (59b828c to b976e65: 3 docs pages and the screenshot script)
**Verdict**: Approve with nits

## Summary
This adds a discount button on each POS cart line, a discount on the whole sale, two limits for cashiers, and a resend of writes the database rolled back. The server side is careful. The split adds up, returns take their share from the original, and the save and the cart warning use the same limit function. I found no blocker or major. I found three small edge cases and two nits.

## Minor
### 🟡 With discount after tax, the sheet accepts a line amount that the save refuses, `frappe_books/accounting/invoice.py:389`
**Problem**: The sheet and spec 0050 treat the taxed total as what a line discount comes off. The save still caps a line amount at the untaxed row amount. Take a POS sale with Apply Discount After Tax on, one line of 100,000 with 18% tax, and a line discount of 110,000. The preview gives a grand total of 8,000 and an empty `discount_limit_message`. The save then says "Item discount amount cannot exceed the row amount." I ran this on a copy of a local site. A sale discount of 110,000 on the same cart saves.

**Why it matters**: The cashier sees no warning, can open Pay, and is refused only at the end. With a maximum amount set, the sheet note can also offer more than the row amount. The cap is older than this feature. Only very large discounts reach it.

**Suggested fix**: Cap the line amount at what the line discount really comes off (the taxed total when discounts apply after tax). Or make the sheet use the row amount as the highest value.

### 🟡 Enter does nothing on the buttons in the discount sheet, `frontend/src/components/POS/DiscountEditor.vue:2`
**Problem**: The root element has `@keydown.enter.prevent="commit"`. It catches Enter from every child, not only from the input. Preventing Enter on a button cancels its click. So a user who tabs to 10%, None or Remove discount and presses Enter gets nothing. `commit` only acts when an input has focus.

**Why it matters**: Keyboard users expect Enter to press a button. Space still works, so there is a way through. I checked the browser behaviour with the same handler on a bare button in headless Chromium (Enter gave 0 clicks, Space gave 1). I did not run it in the app.

**Suggested fix**: Handle Enter only when it comes from the input.

### 🟡 The POS can still take a sale discount off after it is left, `frontend/src/utils/posSaleDiscount.ts:51`
**Problem**: `setOpen(false)` stops the preview flag when the POS is left. The second watcher never looks at that flag. It still runs while the POS is kept alive in the background. Take a held sale with a fixed amount discount that is still in the cart, then open the same sale in the Sales Invoice form and change its customer to one with another currency. The watcher calls `set(null)` on it.

**Why it matters**: AC-24 says only the POS takes a sale discount off, and the form keeps it. The path needs the user to leave the POS with the sale still loaded, so it is rare. I traced this in the code. I did not run it.

**Suggested fix**: Make the watcher do nothing while the POS is not open.

## Nits
- ⚪ `frontend/src/pages/POS/MobilePOSCart.vue:223`, on a sale in another currency the new Sale discount row shows its button text in the sale's currency and its figure in the company's currency (the other phone totals already did this)
- ⚪ `frappe_books/series.py:122`, `unused_names` now reads and sets the session variable once for each number, which adds queries for a large batch of serial numbers. One wrap around the whole draw would do

## Strengths
- One server function gives both the save refusal and the cart warning, so the two cannot drift apart.
- The split uses running totals, never reads a share from the client, and keeps the sign rules of returns in one place.
- A client cannot mark a row as free or ruled to skip the limits, since pricing resets both first.
- The resend only reacts to `QueryDeadlockError`, and `call()` needs an explicit opt in. A lost connection is never sent again.
- The counter read turns snapshot isolation off for the number alone and turns it back on in `finally`.

## Test coverage
What I ran, with no change to the repo:
- `yarn test`: 1012 of 1012 passed. `yarn typecheck`, `yarn lint`, `ruff check` and `ruff format --check` passed.
- `test_sale_discount`: 45 of 45 passed. I used a copy of the local `books.local` database and site folder, migrated, on MariaDB 10.11 with `innodb_snapshot_isolation` on. CI uses 11.8.
- The whole Python app: 79 unit tests passed, and 1690 integration tests gave 10 failures and 20 errors. I ran the six modules that the failures came from, one at a time, on this branch and on b7bc1678 (the old code ran on the same migrated database). Each module gave the same failure and error counts on both. I did not compare them test by test. The extra errors of the full run did not show when the modules ran alone, so I put them down to the local data and test order.

I did not run the Playwright tests. I did not check the Swahili wording as a native reader, or the new screenshots.

I read the first 140 lines and the test names of `test_sale_discount.py`, and only parts of the node and browser tests.

The 3 docs pages match the behaviour in the code as far as I traced it.

Gaps: I found no test for a line amount above the row amount with discount after tax, Enter on a button inside the sheet (the keyboard test presses Enter in the field and on the cart button), or the sale discount watcher while the POS is left.
