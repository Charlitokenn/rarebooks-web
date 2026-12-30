# Verify: Items sold notifications · spec 0052 · updated 2026-12-30

_Steps derived from the acceptance criteria of spec 0052. `/check verify` runs these; `/test` locks the durable ones._

Start with a site where push is set up, POS and inventory on, and two Books Managers. The seller makes the sales. The other one, the receiver, has turned on notifications. Give one item a photo and leave one without.

## UI / manual

- [ ] Sell 2 items at the POS, one with a line discount, and pay in full → the receiver gets one push per item with the right quantity, stock left, amount and discount, and one total → AC-1 to AC-5
- [ ] Look at the seller's own device → it gets none of them → AC-9
- [ ] Sell one item and pay in full → one push only, for the item → AC-5
- [ ] Sell 7 different items → 5 item pushes for the highest amounts, and the total names 2 more items → AC-5
- [ ] Sell on credit, then partly paid, then wholly with points → "not paid yet", "partly paid", "points used" → AC-3, AC-5
- [ ] Pay the credit sale later → only the payment push → AC-10
- [ ] Refund a sale, pay out a refund, amend a sale, cancel a sale → no item push and no payment push from any of them → AC-10
- [ ] Fulfill a paid online order with a delivery fee, then one that is not paid → a push per item, the fee is not one, and nothing names the buyer → AC-1, AC-2, AC-11
- [ ] Tap a push of a POS sale, then one of an online order → the invoice opens, then the order → AC-9
- [ ] Limit the receiver to another location and sell → no push of that sale, the total included → AC-13
- [ ] Open **Settings**, **Notifications** → "Items sold" sits after "Payment received" and is on. Turn it off and sell → only the total push, as before → AC-8
- [ ] Switch the receiver to Swahili and sell → the texts are in Swahili → AC-9, AC-12
- [ ] Real Android phone with Chrome, an item with a photo → the photo shows small, and large and uncut when you open the push → AC-6
- [ ] The same phone after its sign in has expired → the same text with the RareBooks icon → AC-6
- [ ] Real iPhone, installed on the Home Screen → the same text, no picture → AC-6

## Value sources

- [ ] An item in stock at two locations → "left" is the sum of both. An item without **Track Inventory** → no "left" → AC-4
- [ ] A sale discount with **Apply Discount After Tax** off, then on → the item amounts add up to the grand total → AC-3

## Commands and server

- [ ] Open the `item_picture` address of an item signed out → refused, with no picture → AC-7
- [ ] `bench --site <site> migrate` on a site from before this feature → "Items sold" is on → AC-8
- [ ] Stop the queue and make a POS sale → the sale is saved, and one Error Log entry without the customer's name → AC-11
- [ ] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_items_sold_pushes`, and the same for `test_push_notifications` → pass
- [ ] `cd frontend && yarn test:ui push-notifications` with a test bench and site → pass → AC-6, AC-8
