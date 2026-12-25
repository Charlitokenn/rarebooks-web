# Verify: Store checkout · spec 0044 · updated 2026-12-25

_Steps derived from spec 0044 acceptance criteria and its Value sourcing table. `/check verify` runs these; `/test` locks the durable ones._

Before you start: set `books_store_preview` to 1 and clear the cache. Set the country to Tanzania. Open a store with a WhatsApp number, a privacy policy, delivery for 5,000 billed as an item taxed 18%, two pickup points A and B at different locations, one payment option with instructions, and pay on delivery. Turn inventory on.

## UI / manual

- [x] Open `/checkout` and `/checkout/` → "Checkout", the title "Checkout · <store name>", `noindex` in the source; `/checkout/x`, `/order/x` and `/order/WEB-0001` → the store's own not found page, status 404 → AC-1, AC-15
- [x] Open `/checkout` on the temporary `.frappe.cloud` address → it moves to the primary address → AC-1
- [x] Place a pickup order for 2 items, one taxed, from an item page → the thank you page; the cart is empty and Back goes to the cart → AC-2, AC-3, AC-14, AC-15
- [x] Look at the ways to pay → the options' labels only, no instructions; "Pay on delivery" for a delivery, "Pay on pickup" for a pickup; with one option left it is picked for you → AC-2, AC-3 (payment options source)
- [x] Open the order in Desk → prices, tax, fee, total, pickup details and payment copied; `hold_until` is `date` plus the store's hold hours; `location` is the pickup point's, or the delivery location → AC-7, AC-11 (dates, location, pickup and payment copy sources)
- [x] Change the item's price and the pickup address after ordering → the thank you page still shows the old ones → AC-7, AC-15 (stored order source)
- [x] Press Place order on an empty form → a message at each field, focus on the first, nothing typed is lost; the phone example fits the shop's country → AC-4, AC-5 (phone region and example sources)
- [x] Order with `0712 345 678`, then with `+255 712 345 678` → one customer; a Supplier with that number is not used; a taken name gets the phone added → AC-5, AC-12
- [x] Raise a price, lower the stock, unpublish an item, or change the fee while the form is open, then press Place order → nothing is placed, each change is named, the new total is shown → AC-6 (old values source)
- [x] Turn the payment option off while the form is open → "That way to pay is no longer offered. Choose another." with the options left → AC-4, AC-17
- [x] Make the fee item Purchases only, then order a delivery → "This store can't take this order right now. Message the shop." and one Error Log with no buyer details → AC-17, AC-20
- [x] Two browsers order the last unit at once → one thank you page, the other is told the item can't be ordered → AC-8
- [x] Hold 4 of an item for a delivery with 2 at the delivery location and 5 at A → 3 left in the store and at A; after `hold_until` passes all are back; a paid order keeps its hold → AC-9 (held or not source)
- [x] With every unit on hold, sell one at the counter → the sale goes through → AC-10
- [x] Cut the connection as Place order is sent, then press it again → one order; edit a field in between → "You already placed order WEB-…." and "Your last changes are not in it…" → AC-13 (existing source)
- [x] Reload `/checkout` after a lost answer → "You already placed order WEB-…."; See your order opens it, Start a new order gives the form back → AC-13 (earlier order source)
- [x] Place a 4th unpaid order with one phone → refused; mark one paid → allowed → AC-18
- [x] Set an order to paid, Fulfilled, Cancelled, and past its hold → each shows its own words, with no way to pay → AC-16
- [x] Read the thank you page's source → no name, full phone, address, note, customer or location; the WhatsApp text names the order, total and link → AC-15, AC-20 (WhatsApp, money and time text sources)
- [x] Turn JavaScript off, then block storage → "Turn on JavaScript to place your order." and "Your browser blocked the cart.", each with WhatsApp → AC-19
- [x] Press Enter in a field → nothing is sent and the address stays `/checkout` → AC-2, AC-23
- [x] At 375 px → no sideways scroll, every control at least 44 px, the phone field opens the number keyboard → AC-24
- [x] Sign in as a Books Cashier, User and Manager → no access; read only; read and delete, but not a Fulfilled order. A deleted order leaves only its number in Deleted Document → AC-21
- [x] Change Online Order Number Series in Books Defaults → the next order uses it → AC-22

## Commands

- [x] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_store_checkout` → 48 pass, on MariaDB 11.8 → AC-1 to AC-22, AC-25
- [x] `cd frontend && npx playwright test --trace off online-store-checkout` with the test bench variables set → 19 pass → AC-1 to AC-4, AC-6, AC-8, AC-13 to AC-20, AC-23, AC-24
- [x] Turn `books_store_preview` off → `/checkout`, `/order/<token>`, `review` and `place_order` all answer 404 → AC-1, AC-25
