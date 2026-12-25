# Review, v16-dashboard-features, 2026-12-25

**Reviewed by**: Claude Sonnet 5.6 (author on Claude Opus 5.6)
**Scope**: 32 files, TikTok and Meta pixels on the store (spec 0046), `51f2bcf2..HEAD`
**Verdict**: Changes requested

## Summary
The change adds TikTok and Meta pixels to the online store: three settings, server-built event data, one script partial, a buyer notice with an opt out, and a once-per-order Purchase. The server side is careful, and I found no way for an ad failure to undo an order, and no path that sends a buyer's details or an order token in the store's own events. The two things to fix first are an opt-out button that can turn tracking back on while it reads "Turn off", and privacy and once-only paths that no test would catch if they broke. I ran `ruff` 0.14.10 (clean) and `node --test tests/store-settings.test.mjs` (19 pass). I did not run the Python or Playwright suites.

## Major
### 🟠 The opt-out button can turn tracking on while it says "Turn off", `frappe_books/templates/store/ads_script.html:288`
**Problem**: `show()` runs at setup, after a click and on `storage`, but not on `pageshow`. The click handler (line 297) decides from the stored choice, not from the label. The privacy page has no ad settings, so the `pageshow` listener at line 321 is not added there either, although the comment at line 320 says a cached page hears of no change.
**Why it matters**: A buyer opens `/policies/privacy` (button: "Turn off ad tracking"), goes to another page in the same tab, turns tracking off from a second tab, then presses Back. The cached page can still read "Turn off ad tracking" with no status line. Pressing it removes `books_store_no_ads_v1`, so tracking is turned on against their choice (AC-5, AC-13). The page is sent `no-cache`, not `no-store`, so browsers may keep it for Back.
**Suggested fix**: Redraw the notice on a persisted `pageshow`. Also make the click act on what the button said when it was pressed.

### 🟠 No test fails if the Back button opt-out or the same-order record reuse breaks, `frappe_books/templates/store/ads_script.html:241` and `:321`
**Problem**:
- Playwright starts Chromium with `--disable-back-forward-cache` (in `playwright-core`'s default switches), and `frontend/playwright.config.ts` does not remove it. So no test ever sees a persisted `pageshow`. The `passOnChoice` call on Back (line 321, AC-5) is unproven. "Back after Checkout leaves a cart that can be checked out again" is a fresh load, and would pass without line 335. "A page the Back button brings back sends nothing again" (AC-7) is also unproven.
- AC-10 says a record with the same `id` is kept and never made again. If line 242 always built a new record, I can find no test that would fail. The only test that reaches `openOrder` with an existing record for the same order is "a reload during the wait", where both networks hang and it asserts nothing about Purchase.

**Why it matters**: These are the opt-out and the once-per-order guarantee. A regression would send data after a buyer said no, or count one sale twice.
**Suggested fix**: Test Meta told and TikTok hanging, reload, "See your order", then assert Meta got one Purchase in total. Test the Back paths with back/forward cache enabled for that test, or by dispatching a `PageTransitionEvent` with `persisted: true`.

## Minor
### 🟡 The Checkout link can go dead, `frappe_books/templates/store/ads_script.html:204`
**Problem**: `opening = true` is cleared only by a persisted `pageshow`. While it is set, every plain press is `preventDefault`ed (line 198).
**Why it matters**: On a slow phone a buyer presses Checkout, then presses the browser's Stop before the page arrives. The cart stays on screen and later taps do nothing until a reload. Without a pixel a second tap works (AC-16).
**Suggested fix**: Clear `opening` again after a short time following `location.assign`.

### 🟡 The store's context file now states rules that are no longer true, `frappe_books/store/AGENTS.md:55`
**Problem**: It still says the store pages carry no script but `cart_script.html`, and that the script's only network requests are the store's own POSTs. `ads.py`, the two ad templates and the two new storage keys are missing. The spec's Follow-up asks for this, and for amendments to specs 0040 to 0044, "on build"; neither is in the diff.
**Why it matters**: The next change to the store will be built on these rules.
**Suggested fix**: Update the store context file and amend the listed specs (`/sync`).

### 🟡 A test claims to cover AC-19, which it cannot, `frontend/tests/ui/online-store-ads.spec.ts:263`
**Problem**: AC-19 is proof with real ad accounts. This test uses stand-in network files, so it sees only the store's own calls and the first file addresses, not what TikTok's real file sends by itself. Its secret list also leaves out `request_key`, and the field count is taken when an event is told, not when a network file is first asked for.
**Why it matters**: The `covers` line suggests the staging proof is done. It is still open, as are the real file names behind `next` (lines 21 and 53) and whether TikTok honours a queued `revokeConsent`.
**Suggested fix**: Drop AC-19 from the comment and keep it on the staging checklist.

### 🟡 Late loading is untested, `frappe_books/templates/store/ads_script.html:277`
**Problem**: No test holds the `load` event or the idle moment and checks that no network file was asked for yet (AC-6). Calling `begin()` straight away would pass every test.
**Why it matters**: This is what keeps a pixel from slowing the first paint on a cheap phone.
**Suggested fix**: Hold a page resource so `load` does not fire, and assert `networks.asked` is empty until it does.

## Nits
- ⚪ `frappe_books/templates/store/ads_script.html:117`, a `false` from `load()` is kept for the page's life, so turning tracking off before the file is asked for and on again leaves that page sending nothing to that network.
- ⚪ `frappe_books/templates/store/ads_script.html:155`, opting out while Meta's file is still loading leaves the queued `init` in place, so the file may still run it and save its cookie; no event is sent.
- ⚪ `frappe_books/templates/store/ads_script.html:240`, only the last order is remembered: a stale tab still showing "See your order" for order A, after order B was placed elsewhere, sends A again (same event id) and drops B's unsent record.
- ⚪ `frappe_books/store/pages.py:161`, item events are built for signed-in staff too, then dropped by `with_ads`.

## Strengths
- The order is safe: `ads.purchase` runs after the retry loop and the undo, only for `placed`, through `quietly`, and only reads. The log line holds the error type and lines only.
- The buyer's fields and the order number are removed from the page before the networks' files are asked for (`clearPage()` then `begin()`), and `openOrder` stops any review still in flight.
- Ids are checked again when drawn, reach the page only through escaped attributes, and are never written into script text.
- Currency choice and rounding are Decimal until the last step, decided per network, and tested with exact values.
- The Purchase id is a hash of the token, and the server tests check that no buyer detail, order number, token or request key is in the answer.

## Test coverage
Python covers reading pasted ids, the settings rights and warning, which pages carry ad settings, currency and rounding, the Purchase answer, and server errors. `node --test` mirrors the id check. Playwright covers the sale end to end, broken and slow networks, the kept purchase and the opt out across two tabs. Missing: the Back button paths, reuse of a kept record for the same order, late loading, dropping a network whose id was removed (AC-12), and "logged at most once per request" with two failures in one request (AC-16). The AC-19 staging run is still open.
