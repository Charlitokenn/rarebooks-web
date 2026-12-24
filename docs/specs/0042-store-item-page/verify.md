# Verify: Store item page · spec 0042 · updated 2026-12-24

_Steps derived from spec 0042 acceptance criteria and its Value sourcing table. `/check verify` runs these; `/test` locks the durable ones._

Before you start: run `bench --site <site> migrate`, set `books_store_preview` to 1, clear the cache, and open a store with a WhatsApp number.

## UI / manual

- [ ] Open published items named `a/b`, `100%`, `x?y` and `x.png` from their cards → each opens its own page as `text/html` → AC-1
- [ ] Switch the store off and open `/item/x` → the closed page, status 200, no script → AC-1
- [ ] Open an unpublished item, a name in the wrong letter case, `/item` and `/item/x/y` → status 404, "This item is not available.", and Back to the store works → AC-2
- [ ] Publish an item, then open it at once → its page shows → AC-2
- [ ] Open an item with a picture, then one without → the picture or the box drawing, the price with its unit, the title `<name> · <store name>`, and no cost, barcode or internal description in the source → AC-3
- [ ] As a Manager write a two line store description on a published item → buyers see both lines → AC-4
- [ ] Open the same item as a Books User → no Store description field; 2001 characters are refused for a Manager → AC-4
- [ ] Set a tracked item's stock to 12, 3, 0.5 and 0, reloading each time → "In stock", "Only 3 left", "Sold out", "Sold out", with no wait for the kept list → AC-5
- [ ] Turn inventory off → no stock line, and the most you can add is 20 → AC-5
- [ ] Type 0, 2.5 and 99 as the quantity, then press minus and plus at the ends → 1, 1, the limit, and it never leaves the range → AC-6
- [ ] Add 2 and 2 again with 3 in stock → the cart holds 3, "You have the most you can add." → AC-7
- [ ] Put `{oops` in `books_store_cart_v1`, reload and add → no count at first, then a clean cart with the new line → AC-7
- [ ] Block storage in the browser and open an item → "Your browser blocked the cart." and Order on WhatsApp → AC-7
- [ ] Turn JavaScript off → Order on WhatsApp in place of the quantity and Add to cart, no Share, no count → AC-8, AC-9
- [ ] Add an item, visit the home, a group, search and a policy, then press Back → the count is right on each → AC-9
- [ ] Open an item priced 0 → Ask for price on WhatsApp, no Add to cart → AC-10
- [ ] Follow the back link from a grouped item, one with no group and one in a group named `_more` → the right list each time → AC-11
- [ ] Tap Ask about this item → the message holds the item name and a link on the store's own address → AC-12, AC-15
- [ ] Tap Share on a phone, then in a browser with no share sheet → the sheet opens, or "Link copied."; closing the sheet shows no error → AC-13
- [ ] Look under the description → up to 4 other items of the group, sold out last; nothing when the item is alone → AC-14
- [ ] Set an item's name and store description to `<script>alert(1)</script>` in the database → both show as text → AC-16
- [ ] View the source of an open store page → exactly one inline script, no outside file → AC-17
- [ ] Open `/item/a%2Fb` on the temporary `.frappe.cloud` address → it moves to the primary address with the name intact → AC-18
- [ ] Use a 375 px wide screen → no sideways scroll, two cards per row, every target at least 44 px → AC-19
- [ ] Change the item's rate in the store's price list and wait a minute → the page shows the new price → AC-3 (price source)
- [ ] Clear the store name → the title uses the Print Settings company name → AC-2, AC-3 (store name source)

## Commands

- [ ] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_store_item_page` → OK → AC-1 to AC-5, AC-8, AC-10 to AC-12, AC-14 to AC-17
- [ ] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_store_root` → OK → AC-1
- [ ] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_store_pages` → OK → AC-16, AC-18
- [ ] `cd frontend && yarn test` → passes → AC-4
- [ ] `cd frontend && yarn test:ui online-store --trace off` with `BOOKS_TEST_URL`, `BOOKS_FILTER_TEST_BENCH` and `BOOKS_FILTER_TEST_SITE` set → passes → AC-3 to AC-9, AC-13, AC-17, AC-19
- [ ] `curl -sI <site>/item/<name>` → `Cache-Control: private, no-cache` and `Vary: Cookie` → AC-16

## Acceptance-criteria coverage

AC-1 to AC-19 each have at least one step above.
