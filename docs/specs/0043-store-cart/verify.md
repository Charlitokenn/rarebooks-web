# Verify: Store cart · spec 0043 · updated 2026-12-24

_Steps derived from spec 0043 acceptance criteria and its Value sourcing table. `/check verify` runs these; `/test` locks the durable ones._

Before you start: set `books_store_preview` to 1 and clear the cache. Open a store with a WhatsApp number, delivery for 5,000 billed as an item taxed 18%, and two pickup points A and B at different locations. Turn inventory on.

## UI / manual

- [x] Open `/cart` and `/cart/` → "Your cart", the title "Cart · <store name>", `noindex` in the source; `/cart/x` and `/checkout` → the store's own not found page, status 404 → AC-1, AC-14
- [x] Switch the store off → `/cart` is the closed page with no cart link; on a store never opened → Frappe's own 404 → AC-1, AC-17
- [x] Open `/cart` on the temporary `.frappe.cloud` address → it moves to the primary address → AC-1
- [x] Add 2 of an item, open the cart from the header, then reload → the same lines, prices and total → AC-2, AC-3, AC-17
- [x] Change the item's rate and open the cart at once → the new price, with no wait for the kept list → AC-4 (price source)
- [x] With a store price list that holds the item → the list's price; disable the list → the item's rate → AC-4 (price source)
- [x] Unpublish one item in the cart and delete another → both gone, one message each, and gone from `books_store_cart_v1` → AC-5
- [x] With no choice made → nothing picked, "Choose delivery or pickup.", Checkout disabled, "Total before delivery" → AC-6, AC-12
- [x] Pick B, then disable B and reload → "Your earlier choice is no longer offered…"; with one choice left it is picked for you → AC-6
- [x] Set the delivery fee to 0 → "Free delivery" and "Free" → AC-6, AC-12
- [x] Put 4 of an item at A and none at B → "Only 4 left at A", then "Not available at B" → AC-7, AC-9 (pickup location source)
- [x] Turn inventory off → no stock line, and up to 20 can be ordered → AC-7 (inventory switch source)
- [x] Ask for 7 with 4 at A → the box shows 4 with a message, the key still holds 7; pick Delivery with 10 in stock overall → 7 again → AC-8
- [x] Ask for 10 with 8 in stock → "There isn't enough stock for this quantity. Try fewer.", and no 8 in the answer → AC-8, AC-20
- [x] Keep a sold out item and an item priced 0 in the cart → greyed, quantity kept, left out of the total with the note; Ask for price opens WhatsApp → AC-9
- [x] Add at 10,000, change the price to 12,000 → "Price changed from … to …" on the line and at the top; gone on the next visit → AC-10 (seen price source)
- [x] Change the price while the item is sold out, then put it back in stock → no message while sold out, then "Price changed from … to …"; an item that had no price never says "from 0" → AC-9, AC-10 (seen price source)
- [x] Keep 7 of an item with 3 in stock and no price, pass through its box and press plus → still 7, minus gives 6 → AC-9, AC-11
- [x] Type 0, 2.5 and 99, press minus and plus at the ends, then Remove → 1, 1, the limit, never outside it, then "Removed <item>." → AC-11
- [x] Give one item its own tax, one a tax from its group, and pick Delivery → Tax and Total match a draft sales invoice with the same rows and the fee item → AC-12 (tax and fee tax sources)
- [x] Empty the cart → "Your cart is empty." and a link back, and no request to `quote` → AC-13
- [x] Turn JavaScript off → "Turn on JavaScript to see your cart." with WhatsApp and Back to the store → AC-15
- [x] Block storage → "Your browser blocked the cart." and Order on WhatsApp → AC-16
- [x] Make `localStorage` null → the same message and link, and no script error → AC-16
- [x] Go offline and change a quantity → the load message, the lines as text, no prices; Order on WhatsApp lists the lines; back online Try again works → AC-16
- [x] Switch the store off while a cart is open, then change a quantity → the closed page → AC-16, AC-18
- [x] Open the cart in two tabs and change one → the other follows, and neither keeps asking → AC-3
- [x] Signed in as a Books Manager → the cart works, and the `quote` request carries no cookie → AC-3
- [x] Set the browser to Swahili → the cart is still all in English → AC-2 (message source)
- [x] Name an item and a pickup label `<script>alert(1)</script>` in the database → both show as text → AC-20
- [x] Watch the network on `/cart` → only the page, its pictures and POSTs to `quote`; the three keys hold no personal data → AC-19, AC-22
- [x] Use a 375 px wide screen → no sideways scroll, stacked lines, totals under them, every target at least 44 px → AC-21

## Commands

- [x] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_store_cart` → OK → AC-1, AC-2, AC-4 to AC-12, AC-14 to AC-18, AC-20
- [x] The same with `test_store_item_page`, `test_store_pages` and `test_store_root` → OK → AC-1, AC-10, AC-17, AC-19
- [x] `cd frontend && yarn test:ui online-store-cart --trace off` with `BOOKS_TEST_URL`, `BOOKS_FILTER_TEST_BENCH` and `BOOKS_FILTER_TEST_SITE` set → passes → AC-3, AC-5 to AC-17, AC-19, AC-21, AC-22
- [x] POST 51 lines to `/api/method/frappe_books.store.cart.quote` → 417; the 301st call in a minute from one address → 429 → AC-18
- [x] POST `fulfil` or `seen` as a list or text, or `lines` as an object → 417 → AC-18

## Acceptance criteria coverage

AC-1 to AC-22 each have at least one step above.
