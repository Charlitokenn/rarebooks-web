# Review, v16-dashboard-features (store checkout), 2026-12-25

**Reviewed by**: Sonnet (author on Opus)
**Scope**: 48 files, commits 43e5f1db to f7b87e66 against 4a408477 (scope item 44, spec 0044)
**Verdict**: Changes requested

## Summary
The change turns the cart into an online order: two guest methods, a lock per shop, stock holds, a private thank you page and the browser script for them. The server side is careful and I found no oversell, no trust in a browser amount and no leak of buyer details to another guest. The one major problem is in the script: after an order is placed, the button stays live while the thank you page loads, and a second press makes a second order. The other findings are narrow.

## Major

### 🟠 A second press after "placed" makes a second order, `frappe_books/templates/store/checkout_script.html:157`, `:195` and `:199`
Browser half reproduced in headless Chromium with a stubbed server and a thank you page that took 4 seconds. Server half traced.

**Problem**: `place()` sets `placing = false`, enables the fields and calls `setBusy(false)` before it looks at the answer. For `placed`, `openOrder` removes the order key and calls `location.replace(url)`. The old page stays on screen and usable until the new one arrives. `lines` and `agreed` are still in memory. In my run, 1 second after the answer the address was still `/checkout`, the button was enabled, the key was gone and the cart was empty. A second press sent a second `place_order` with a new key and the same lines. The server finds no order for a new key, so it saves another one when stock allows, up to the limit of 3 per phone.

**Why it matters**: This breaks AC-13 and the story "press Place order twice and still get one order", exactly on the slow connection it was written for. The buyer sees no spinner and an active button, so a second tap is natural. The shop then holds double stock and may deliver twice. The browser test "pressing Place order twice quickly sends one try" misses it, because both clicks of `dblclick` land while the request is still pending.

**Suggested fix**: Once an answer is `placed`, keep the page locked: do not enable the button again, or clear `agreed` before leaving. Keep the existing path that shows "You already placed order" working. Add a browser test that holds the `/order/` response and presses the button again.

## Minor

### 🟡 Buyer input of any size is processed while the shop lock is held, `frappe_books/store/checkout.py:98` to `:102`
Timed on the two pure functions alone. The lock order is traced. I did not run a live request.

**Problem**: `read_buyer(buyer, ...)` is evaluated as an argument of `_place`, which is after `_lock_shop()`. Step 1 of the spec puts cleaning and checking before the lock. No length is checked before `_clean` walks every character. A request body may be 25 MB by default, and `_clean` alone took 4.8 seconds on 24 MB. `agreed["lines"]` also has no count limit: a forged list of 1 million lines (20 MB) took 1.9 seconds to read, and `_line_changes` (`checkout.py:459`) would then build one notice for each and send them all back.

**Why it matters**: Other buyers wait at most 5 seconds for the lock. A few such calls in a row make every real order answer "The store is busy". The limit of 60 calls an hour is per IP, which the spec says is easy to fake.

**Suggested fix**: Read and check the buyer before the lock. Refuse overlong field values early, and refuse an `agreed` with more than 50 lines.

### 🟡 A shop that already has a `WEB-` series of another kind can take no order, `frappe_books/patches/add_online_order_number_series.py:10` to `:12`
Traced, not run.

**Problem**: `_insert_if_missing` checks the name only. If a shop made its own series named `WEB-`, for invoices of web sales for example, the patch keeps it and still sets it as the online order default. `SeriesNamingMixin.autoname` then throws "not for Books Online Order" on every order.

**Why it matters**: Every buyer reads "We couldn't place your order. Message the shop." The Error Log holds only the error type and line numbers, so the cause is hard to find. `test_the_upgrade_gives_a_site_the_series_and_keeps_its_own_choice` covers only a free name.

**Suggested fix**: In the patch, set the default only when the `WEB-` series is for `OnlineOrder`, and otherwise make a series with another prefix or report it. Add that case to the test.

### 🟡 A local number with one digit missing is accepted, `frappe_books/store/buyer.py:79`
Run with phonenumbers 9.0.45 from the bench. The code follows the spec, so this is a gap in both.

**Problem**: With Tanzania as the country, `071234567` (one digit short of `0712 345 678`) passes `is_possible_number` and is stored as `+255071234567`. The leading 0 is kept as part of the number.

**Why it matters**: The phone is the only way the shop can reach the buyer. A dropped digit is a common typo. The order is taken, a customer is made with a number nobody can call, and the thank you page shows only the last 3 digits.

**Suggested fix**: When the country does not use a leading zero inside its numbers, refuse a parsed number that kept one. Amend AC-5 to match.

## Nits
- ⚪ `checkout.py:429`, when only one way to get the order is left, it is chosen for the buyer and Place order stays on, but the notice says "Choose delivery or pickup in your cart." The words follow AC-6 (traced).
- ⚪ `checkout.html`, the notices box is not a live region and has no name. It gets focus on a changed order, but what a screen reader then says is not certain, and notices from a later review are not announced (suspected).
- ⚪ `checkout_script.html`, `showExisting` moves focus to its title again on every cart change made in another tab (traced).
- ⚪ `docs/specs/0044-store-checkout/verify.md` records 48 Python and 19 browser passes; the files now hold 66 Python tests and 27 browser test calls, one of them run at two sizes (counted).
- ⚪ `frappe_books/store/AGENTS.md` still says checkout is not built. The spec lists this for `/sync`.

## Strengths
- The lock is the first query of a fresh transaction, and the key lookup, the phone limit, the cart and the insert all happen under it.
- Stored money comes from `build_cart` alone. The browser's `agreed` is used only to compare and to word the notices.
- Holds are worked out in one place and end by themselves. The counter never reads them or takes the lock.
- Errors are logged outside the `except`, with the type and line numbers only, after `form_dict` is emptied.
- A deleted order leaves only its number in Deleted Document.
- The thank you page is found by a random token, is sent with `no-store` and `no-referrer`, and names no buyer detail beyond 3 phone digits.
- The patch runs after model sync, and the setup wizard gives new sites the series default.

## Test coverage
Good on the server. The tests use real threads for the same key and the last unit, check the 5 second busy answer, the retry, the rollback and the private log. The browser tests cover lost answers, changes, keyboard, phone width and blocked storage. The gaps are the ones above: a second press while the thank you page loads, very large input, a taken `WEB-` name and a phone number one digit short.

## Checked by running
- Ruff 0.14.10 check and format check pass on `frappe_books`.
- The checkout strings I picked by file in `sw.po` are translated, none is fuzzy, and the placeholders match.
- The harness, the timing scripts and the phone checks ran in a scratch folder, with no server or database.

## Not checked
- I did not run the Python, node or Playwright suites. The 94 passes are the author's report.
- I used no live site or database, so the lock, the snapshot behaviour on MariaDB and the patch were not reproduced. For Frappe behaviour I read the installed 16.65.0 source.
- I did not look at the pages in a real browser on a phone or with a screen reader, and did not measure target sizes.
- I did not read `rationale.md`, did not review `main.pot`, and did not judge the quality of the Swahili.
- I did not report what the spec accepts: faked IP addresses, invented phone numbers holding stock, counter sales leaving an order short, and a typed phone linking to that customer.
