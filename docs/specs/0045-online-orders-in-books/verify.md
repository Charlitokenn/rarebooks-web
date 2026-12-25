# Verify: Online orders in Books · spec 0045 · updated 2026-12-25

_Steps derived from spec 0045 acceptance criteria and its Value sourcing table. `/check verify` runs these; `/test` locks the durable ones._

Before you start: set the country to Tanzania and turn inventory on. Open the store with a WhatsApp number, delivery for 5,000 billed as an item taxed 18%, two pickup points A and B at different locations, one payment option, and pay on delivery. Stock one taxed and one untaxed item at A. Place a few orders from the store. Have a Books Manager, a Books User limited to B, and a Books Cashier ready.

## UI / manual

- [x] Open `/books` before the store was ever opened, then after → "Online Orders" shows in Sales, after Sales Quotes, only after; it stays when you switch the store off → AC-1, AC-20
- [x] Open the list → Open orders only, newest first, no New button; clear the filter → every order; search an expired order by phone → it is found; with no orders → "No online orders yet." → AC-1
- [x] Look at one order in each state → the right pill and colour, also with the browser in another time zone → AC-3 (pill state source)
- [x] Open an order → read only, empty fields hidden, no token or request key; the buttons match the state → AC-2, AC-4
- [x] Mark as paid → the buyer's own method and today in the site's time zone are filled in; a non cash method needs a reference; a date before the order or after today is refused → AC-5 (dialog defaults source)
- [x] Mark as not paid, once with the hold running and once after it ended → payment fields cleared; the second becomes Expired → AC-6
- [x] Let a hold end, sell the stock to someone else, then try Mark as paid, Keep longer and Fulfil → "Not enough stock to bring this order back…"; restock → each works → AC-7
- [x] Keep longer twice → the hold is now plus the shop's hold hours, never earlier than it was → AC-8 (`hold_until` source)
- [x] Fulfil a prepaid pickup order with a taxed and an untaxed item, paid yesterday by a bank method → one invoice at the order's total, one shipment from A, one payment dated yesterday with that method, its account and reference; the order links to the invoice → AC-9, AC-10 (invoice, row, shipment and payment sources)
- [x] Fulfil a delivery order with "Not yet" from another location → the fee is its own taxed row, the invoice is Unpaid and carries that location → AC-9, AC-10 (fee row and location sources)
- [x] Fulfil an order placed while inventory was off, with inventory now on → it asks for a location, starting at your default → AC-9 (first location source)
- [x] Change the item's price and tax, add a pricing rule with a free item, and give the customer another currency, then fulfil → the invoice still has the order's rates, taxes, total and currency, and the loyalty points are earned → AC-10 (rate, tax, price list and loyalty sources)
- [x] Edit the tax rate itself, then fulfil → "The tax changed since this order was placed…" and nothing is saved → AC-11
- [x] Sell the shelf empty at the counter → the order lists what is short and names a location with enough; the limited user sees only theirs; Fulfil is refused → AC-12 (shortages and locations sources)
- [x] Cancel a paid order → a reason is needed, the refund warning shows, the payment fields stay, the buyer's page shows no reason → AC-13
- [x] Press WhatsApp, Call and Copy order link in each state → the right text, the buyer's number, and the private order link → AC-14 (contact sources)
- [x] Open one order in two browsers, act in one, then in the other → "This order was just…", nothing posted twice, and the screen reads the order again → AC-15
- [x] Cut the connection as you press Fulfil → the order is read again before any button shows → AC-15
- [x] Select several orders, one of them paid, and press Cancel orders → the count, and the paid one named with why; pick 101 → "Pick at most 100 orders." → AC-16
- [x] Place an order with push set up → one push to each person who may read it, with no buyer details; mark it paid → "Payment received" to the other Managers, once → AC-18, AC-19 (push sources)
- [x] Open Settings, Notifications → "New online order" is on; switch it off → no push → AC-18
- [x] Sign in as a Cashier, as the user limited to B, and on a locked site → no access; only B's orders; the lock notice → AC-21
- [x] Cancel the invoice of a fulfilled order → the warning names the order; the order becomes Cancelled with "Sale cancelled" → AC-22
- [x] Return the invoice instead → the order stays Fulfilled → AC-22
- [x] Change the customer of an open order → the typed name and phones stay → AC-23
- [x] Delete a fulfilled order, then one whose invoice was cancelled → refused; then deleted, and the invoice loses its link → AC-24
- [x] Read History after several actions → newest first, with the person's full name and the time; the job shows as Books → AC-25 (history source)
- [x] Do the main actions at 375 px in Kiswahili → no sideways scroll, dialogs are sheets, no English left → AC-26

## Commands

- [x] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_online_orders` → 34 pass, on MariaDB 11.8 → AC-4 to AC-13, AC-15 to AC-17, AC-21 to AC-25
- [x] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_online_order_pushes` → 3 pass → AC-18, AC-19
- [x] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_store_root` → 12 pass → AC-20
- [x] `cd frontend && npx playwright test --trace off online-orders` with the test bench variables set → all pass → AC-1 to AC-5, AC-8, AC-9, AC-12 to AC-16, AC-22, AC-23, AC-25, AC-26
- [x] Run the hourly job by hand with an unpaid order past its hold → it becomes Expired; a paid one does not → AC-17
