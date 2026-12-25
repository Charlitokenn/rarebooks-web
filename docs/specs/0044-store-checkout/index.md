# 0044. Store checkout

**Date**: 2026-12-24
**Status**: Accepted

Amended by: specs [0045](../0045-online-orders-in-books/index.md) (2026-12-25: staff actions share the shop lock, the state transitions, the delete rule, and `books_store_preview` is gone) and [0046](../0046-store-ad-pixels/index.md) (2026-12-25: Purchase is told to the ad networks before the order page opens, in AC-3, AC-13, AC-14 and AC-23, and the privacy link in AC-2). The text below already reflects them.

Decision history (context, options and reasoning) lives in [rationale.md](rationale.md).

## Summary

This spec lets a guest turn their store cart into an online order. One page at `/checkout` asks for a name, a phone number, the delivery place when needed and a way to pay, then shows the final total beside Place order. The server checks everything again, saves a new Books Online Order, keeps its stock aside from other online buyers for the shop's hold time, links the buyer to a Customer, and opens a private thank you page that says how to pay. Staff work these orders in `/books` (spec 0045).

## Requirements

**User stories**:
- As a buyer, I want to order without an account, on one short page, so I can buy from my phone in a minute.
- As a buyer, I want to be charged exactly the total I saw, and be asked again when anything changed.
- As a buyer on a bad connection, I want to press Place order twice and still get one order.
- As a buyer, I want to come back to a page that tells me how to pay and where my order stands.
- As a shop owner, I want two online buyers never to be promised the same last unit, and fake orders to be limited.
- As shop staff, I want counter sales to work as they do today, whatever is on hold online.

**Acceptance criteria**:
- **AC-1**: Route and state. `StorePage` serves `/checkout` and `/checkout/` (GET, HEAD). `root_state()` decides first: `default` claims nothing, `closed` is the spec 0041 closed page, `open` draws the page. `/checkout/<anything>` is the store's 404. The page has `noindex`, the title "Checkout · <store name>", the usual store headers and English text. `/checkout`, `/checkout/` and `/order/` join the temporary address redirect (`REDIRECT_PATHS`, `REDIRECT_PREFIXES`).
- **AC-2**: Page. In one column (summary beside the form from about 768 px): the heading "Checkout"; a notices area; "Your details" (name, phone, second phone, optional); "Delivery" (area or street, directions or landmark, optional); "How do you want to pay?"; an optional order note; the summary; Place order; the line "We use your details only to handle this order." with a link to `/policies/privacy` when that policy or an ad pixel is set (spec 0046 AC-14). The buyer's fields are in the shell, so a new answer never clears them. The shell can't know the choice of delivery or pickup, which lives in the browser, so the Delivery part starts hidden and the payment part empty; both follow the AC-3 answer. Payment options show their label only, never their instructions. A single payment option is preselected; with more, none is. The form has `method="post"` and no submit button: Place order is a `type="button"`, disabled until the script is ready, so pressing Enter never puts buyer details in a URL.
- **AC-3**: Review. On load the script reads the cart, choice and order keys and calls `frappe_books.store.checkout.review(lines, fulfil, request_key)`. When `request_key` belongs to an order, the answer is `exists` (AC-13), with `ads`, the order's Purchase event or null (spec 0046 AC-10). Otherwise everything comes from `build_cart`, and the answer holds: the summary as escaped HTML (ordered lines with quantity, price and amount, the chosen delivery or pickup point with its address and hours, Subtotal, Delivery, Tax, Total); the payment radios as escaped HTML, keeping the buyer's pick when it is still offered (the last one reads "Pay on delivery" for a delivery and "Pay on pickup" for a pickup); `fulfil`, the choice in effect, which the script uses to show the Delivery part and sends with the order; `agreed`, the numbers the summary shows; `notices`; and `can_order`. The notices are the cart's own (spec 0043 AC-5, AC-6, AC-8: item removed, choice no longer offered, quantity lowered), plus "{0} can't be ordered right now and was left out." for each other line left out. `can_order` is true with at least one orderable line, a valid choice and at least one payment option. When it is false, the page shows why ("Your cart is empty.", "Nothing in your cart can be ordered right now.", "Choose delivery or pickup in your cart.", "This store isn't taking orders right now.") with "Back to your cart", and no Place order. Place order is disabled while a review or a try is pending. The page reviews again on `pageshow` and when another tab changes the cart or the choice, but not during a try.
- **AC-4**: Buyer fields. The server cleans each text (trim, drop control characters except line breaks in the note and directions, drop `<` and `>` so Frappe never rewrites the text) and checks it. For pickup, area and directions are ignored. All errors come back at once, per field, are shown at the field (`aria-describedby`, `aria-invalid`), and focus moves to the first. Nothing typed is lost.

  | Field | Rule | Message |
  |---|---|---|
  | Name | 2 to 100 characters | "Enter your name." or "Use at most 100 characters." |
  | Phone | required, AC-5 | AC-5 |
  | Second phone | optional, AC-5 | AC-5 |
  | Area or street | 3 to 200, for delivery | "Tell us where to deliver." or "Use at most 200 characters." |
  | Directions | at most 300 | "Use at most 300 characters." |
  | Note | at most 500 | "Use at most 500 characters." |
  | Payment | one offered option | "Choose how you want to pay.", or when it is gone "That way to pay is no longer offered. Choose another." |
- **AC-5**: Phone numbers. A number is parsed with the `phonenumbers` library, using the country in System Settings (`company_country()`, its Country `code` in capitals: Frappe stores `tz`, and the library knows only `TZ`) when it has no `+`. A number that starts with `00` is read as `+`. It must pass `is_possible_number`, and must not keep a leading 0 when its country only dials that 0 in front (`071234567` is one digit short, not a number that starts with 0). It is stored in E.164 form (such as `+255712345678`). A bad one answers "Enter a phone number we can reach you on, for example 0712 345 678." with the example built from the shop's country. With no country set, a number without `+` is refused with "Start the number with + and your country code."
- **AC-6**: Changed order. `place_order` runs `build_cart` again and compares its `agreed` with the one the browser sends, value by value. Any difference, up or down, places nothing and answers `changed` with a new review answer and one notice per change. The buyer must press Place order again. No amount from the browser is ever stored.

  | Change | Notice |
  |---|---|
  | Price | "Price of {0} changed from {1} to {2}." |
  | Quantity lowered (5 or fewer left) | "Only {0} left, so we lowered your quantity of {1} to {0}." |
  | Not enough stock, more than 5 left | "There isn't enough stock for your quantity of {0}. Lower it in your cart." (no count, as in spec 0043 AC-8) |
  | Line sold out or without a price | "{0} can't be ordered right now and was left out." |
  | Line no longer listed | "{0} is no longer available and was left out." |
  | Line back, or quantity higher | "{0} is now in your order, quantity {1}." |
  | Delivery or pickup choice gone | "Your earlier choice is no longer offered. Choose delivery or pickup in your cart." |
  | Pickup name, address or hours | "The pickup details changed. Check them below." |
  | Delivery fee | "The delivery fee changed from {0} to {1}." |
  | Tax only | "The tax changed from {0} to {1}." |
  | Total | "The total is now {0}." (last, whenever the total differs) |
- **AC-7**: The order. A placed order is one **Books Online Order** with its rows, saved in one transaction with its customer. It copies the prices, taxes, fee, pickup point, payment option and buyer details, so later changes to items or settings never change it. `date` is now, `hold_until` is `date` plus `hold_hours`, `status` is Open and `is_paid` is 0. It writes nothing to the ledger or stock, and creates no invoice or payment.
- **AC-8**: Last unit. Two buyers can't both order the last unit. `place_order` takes one lock per shop before it reads anything it decides on (see Key invariants), so orders are checked and saved one at a time, and each sees the holds of the one before. The loser gets AC-6's `changed` answer.
- **AC-9**: Holds. An order holds its rows' quantities while its status is Open and it is either paid or `hold_until` is in the future. A lapsed hold stops counting by itself, with no job. The item page, cart and checkout see that at once; the listing can show an item as sold out for up to 60 seconds longer, the life of its cache. `available_quantities(items)` returns total stock minus every hold. `available_quantities(items, location)` returns the smaller of (stock at the location minus the holds there) and (total stock minus every hold), so a delivery hold is never sold twice through a pickup point. The listing, item page, cart and checkout all follow, since they already call it.
- **AC-10**: The counter is not affected. POS sales, invoices, shipments and stock movements never read holds and never wait for the checkout lock. An order can therefore end up short; spec 0045 handles that.
- **AC-11**: Hold location. A pickup order holds at its point's `location`, a delivery order at `delivery_location`. With inventory off, `location` is still copied when set, and nothing is checked against it.
- **AC-12**: Customer. The order's `party` is the oldest Books Party with role Customer or Both whose `phone`, read by the AC-5 rule, equals the buyer's. `phone` is free text there, so the database first keeps only the parties whose digits (`REGEXP_REPLACE(phone, '[^0-9]', '')`) end in the same last 7 digits, and only those are parsed. The record is never changed, and nothing about it is shown to the buyer. With no match a Customer is created, named after the buyer, with the E.164 phone and role Customer. When that name is taken by any party, the name is "{name} ({phone})", then the same with " 2", " 3" and so on. Suppliers never match.
- **AC-13**: No double orders. The browser makes a random `request_key` (32 hex characters from `crypto.getRandomValues`) and saves it in `localStorage` as `books_store_order_key_v1` before the first try. `request_key` is unique on the order.
  - Pressing Place order again on the same page sends the same key. When an order has it, `place_order` answers `placed` with that order and `existing: true`, and changes nothing. Every `placed` answer also carries `ads`, as `exists` does, built after the order is saved so it can't undo one (spec 0046 AC-16). This is decided before the form and cart are checked. When `existing` is true and the buyer changed any field since the try whose answer was lost, the script shows the "You already placed order {number}." view below instead of going on, with "Your last changes are not in it. Message the shop to change it."
  - After a timeout (30 seconds), a network error or a 5xx answer, the page says "We couldn't tell if your order went through. Press Place order again. You won't order twice."
  - When the page is opened again with a key that belongs to an order, `review` answers `exists`. The page then shows only "You already placed order {number}." with **See your order** (does AC-14, then opens it) and **Start a new order** (removes the key only, then reviews). So the buyer's own hold never looks like a sold out item, and an old key never swallows a new order.
  - The key is removed after `placed`, and by the two buttons above.
- **AC-14**: After placing. The script removes every item that is on the order, whole lines even when the quantity was lowered, from `books_store_cart_v1` and `books_store_seen_v1`, keeps items that weren't ordered and the delivery choice, then goes to `/order/<token>` with `location.replace`, so Back does not return to the form. With a Purchase to tell, it first takes the form out of the page, shows "Opening your order…" and gives the ad networks at most 2 seconds (spec 0046 AC-10, AC-11). With nothing to tell it goes on at once.
- **AC-15**: Thank you page. `/order/<token>` (GET, HEAD) finds the order by its 32 hex character random `token`, never by its number. An unknown token, or anything else under `/order`, is the store's 404. It shows "Thank you", the order number, the state (AC-16), the lines and totals as stored, the pickup point's name, address and hours or "We deliver to the address you gave us.", the buyer's phone as its last 3 digits, how to pay, and a WhatsApp button to the shop with "Hello, I placed order {number} for {total}: {link}". It never shows the name, full phone, address, note, customer, location or payment method. It is sent with `Cache-Control: private, no-store`, `Referrer-Policy: no-referrer` and `noindex`. The link does not expire. In `closed`, the closed page wins.
- **AC-16**: Live state. The page reads the order on each view:

  | Order | What the buyer reads |
  |---|---|
  | Open, unpaid, hold running, pays now | "Waiting for your payment." with the option's label and instructions, the exact total, "Write {number} as the payment reference." and "We keep your items until {time}." |
  | Open, unpaid, hold running, pays on delivery or pickup | "Order received. You pay {total} when you get your order." and "We keep your items until {time}." |
  | Open, unpaid, hold lapsed, or Expired | "We no longer keep these items for you. Message the shop before you pay." and no payment details |
  | Open, paid | "Payment received. The shop is preparing your order." |
  | Fulfilled | "Your order is complete." |
  | Cancelled | "This order was cancelled." and no payment details |

  `{time}` reads like "26 Dec 2026, 14:30" (`d MMM yyyy, HH:mm`, English), in the site's time zone.
- **AC-17**: Orderable check. Before saving, `assert_orderable()` checks that the chosen payment option is still enabled with an existing payment method (or pay on delivery is still on with one), that a fee above 0 still has a usable fee item (the spec 0040 AC-12 rule), and that a location is known when inventory is on. A payment option that is gone is the AC-4 field error, and that answer carries the current payment radios, so the buyer picks another without reloading. Any other failure answers `refused` with "This store can't take this order right now. Message the shop." and is logged once, without buyer details.
- **AC-18**: Abuse limits. `review` allows 300 calls a minute and `place_order` 60 an hour, per IP. A phone number may have at most 3 orders that are Open, unpaid and still holding; the next is `refused` with "You already have 3 orders waiting for payment. Message the shop to change them." A hidden field that people never see (`website`, out of the tab order and hidden from screen readers) must be empty, else `refused` with "We couldn't place your order. Message the shop." The hidden field is checked before the AC-13 key lookup; no real buyer's repeat ever fills it. Every `refused` answer and a 429 ("Too many tries. Wait a minute and try again.", or "Wait a while" in place of "Wait a minute" for `place_order`) show the shop's WhatsApp button when there is a number.
- **AC-19**: Failures. No JavaScript: a `<noscript>` block like the cart's. Blocked storage: the cart's message and its WhatsApp link. A failed review: "We couldn't load prices. Check your connection." with Try again. `closed`: the page reloads. A 404 or 417 from `place_order`: "We couldn't place your order. Message the shop."
  - The lock waits at most 5 seconds (then MariaDB error 1205, Frappe's `QueryTimeoutError`), then `refused` with "The store is busy. Press Place order again." It is not tried again on the server.
  - A deadlock (error 1020 included) or a customer name taken at that moment is rolled back and tried once more, then gets the same answer.
  - Any other error is rolled back, logged by the AC-20 rule, and `refused` with "We couldn't place your order. Message the shop."
  - Every answer but `placed` rolls back first, so a customer is never saved without their order.
- **AC-20**: Safety. Both methods are guest POSTs sent with `credentials: "omit"`, with typed arguments. A wrong type is Frappe's 417, more than 50 lines is 417, and bad lines are dropped by `clean_lines`. Text is escaped by `{% autoescape true %}`: a name, note or item of `<script>` never runs, in the store or in Books. Payment methods, locations, the fee item, tax names and rates, and stock counts above 5 never reach the browser. Buyer details never reach a log: `place_order` catches every error itself, empties `frappe.local.form_dict` (Frappe saves it with each Error Log), and logs only the error's type and its file and line numbers, never its text or local values. It also calls `frappe.clear_messages()`, or Frappe would send the error's text to the browser in `_server_messages`. `public_settings()["payment_options"]` rows gain `key` (the row's name) and nothing else.
- **AC-21**: Staff access. Books User, Books Manager and System Manager can read Books Online Order; Books Cashier can't. Nobody can create or write one through the API or Desk (spec 0045 adds its actions). Books Manager and System Manager can delete an order, except a Fulfilled one ("A fulfilled online order can't be deleted."). An order whose sale was undone is Cancelled, so it can be deleted too, which also clears the `online_order` link on its cancelled invoice (spec 0045 AC-24). Deleting an order leaves no buyer details behind. Frappe removes the Version rows itself (a background job after the commit), but saves a full copy in Deleted Document, written from `doc.as_json()` after `on_trash` with no hook of its own. By then Frappe has set `doc.flags.in_delete`, so the controller's `as_json` checks that flag and returns only the DocType and the order number. While location tracking is on, limited users see only orders at their locations, by the spec 0029 header rule; an order with no location (inventory off) shows only to staff with no location limit. `track_changes` is on.
- **AC-22**: Numbers. Orders are named by a Books number series with prefix `WEB-`, 4 digits, starting at 1 (`WEB-0001`). It can be changed in Books Defaults (`online_order_number_series`). New and existing sites get it. An existing site that already uses `WEB-` for another kind of document gets `WEB2-` instead, or the next free number.
- **AC-23**: Script. The store keeps one inline `<script>` tag. The checkout part is included in it only on `/checkout`, where the only requests are the POSTs to `review` and `place_order`. Text from the server that isn't a fragment goes in with `textContent`. Nothing the buyer types is saved in the browser. No PostHog or other analytics. The only other requests are to the ad networks of a shop that set a pixel, and only once an order is placed and the form is out of the page (spec 0046 AC-4, AC-10, AC-18).
- **AC-24**: Phone first. At 375 px there is no sideways scroll, every control is at least 44 by 44 px, and inputs use the right keyboard and autofill (`name`, `tel`, `street-address`) at 16 px so phones don't zoom. The look is the store's own.
- **AC-25**: No longer applies. It kept the store hidden behind `books_store_preview` until staff could work orders. Spec 0045 AC-20 removed the flag, and `root_state()` alone decides (AC-1).

## Decision

**Chosen option**: Option 1: a new Books Online Order, with holds worked out from open orders and one lock per shop while an order is placed.

`frappe_books/store/checkout.py` holds two guest methods, `review` and `place_order`, both built on spec 0043's `build_cart`. The order is a plain record with copied values. `catalogue.available_quantities` subtracts holds. The agreed prices win when spec 0045 makes the invoice, so pricing rules never apply to an online order.

**Implementation skills**: `frappe-app-dev` (`frappe/skills`, `.agents/skills/frappe-app-dev/`) · `mariadb-query-optimization` (`mariadb/skills`, `.agents/skills/mariadb-query-optimization/`) · `playwright-best-practices` (`currents-dev/playwright-best-practices-skill`, `.agents/skills/playwright-best-practices/`)

## Rationale

Reasoning and options: see [rationale.md](rationale.md).

## Feature design

**Design source**: the current store look (specs 0041 to 0043): its partials, inline CSS, `brand_color`, buttons and totals box.

**Components** (`frappe_books/templates/store/`):
- New: `checkout.html` (shell and form), `checkout_summary.html` and `checkout_payment.html` (the `html` and `payment_html` of an answer), `checkout_script.html` (included by `cart_script.html` on `/checkout` only), `order.html`.
- Changed: `cart_script.html`, `style.css` (form fields and errors).
- Reused: `base.html`, header, footer, staff bar, `closed.html`, `not_found.html`.

**Data model sketch** (signed off by the engineer):

*Books Online Order* (new; not submittable; `track_changes: 1`)

| Field | Type | Required | Notes |
|---|---|---|---|
| `number_series` | Link Books Number Series | yes | AC-22 |
| `date` | Datetime | yes | |
| `status` | Select Open, Fulfilled, Cancelled, Expired | yes, default Open | indexed |
| `is_paid` | Check | default 0 | set by spec 0045 |
| `hold_until` | Datetime | yes | |
| `token` | Data (32), hidden | yes | unique |
| `request_key` | Data (32), hidden | yes | unique |
| `party` | Link Books Party | yes | AC-12 |
| `buyer_name` | Data | yes | after the AC-4 cleaning |
| `phone` | Data (20) | yes | E.164, indexed (the AC-18 count) |
| `second_phone` | Data (20) | no | E.164 |
| `note` | Small Text | no | |
| `fulfilment` | Select Delivery, Pickup | yes | |
| `delivery_area` | Data (200) | for delivery | |
| `delivery_directions` | Small Text | no | |
| `pickup_label`, `pickup_address`, `pickup_hours` | Data, Small Text, Data (200) | label and address for pickup | copied |
| `location` | Link Books Location | when inventory is on | staff only |
| `pay_on_delivery` | Check | default 0 | |
| `payment_label` | Data | yes | copied; "Pay on delivery" or "Pay on pickup" |
| `payment_instructions` | Small Text | unless `pay_on_delivery` | copied |
| `payment_method` | Link Books Payment Method | yes | staff only |
| `currency` | Link Currency | yes | |
| `subtotal`, `delivery_fee`, `delivery_tax_amount`, `tax_total`, `grand_total` | Currency, options `currency` | yes | |
| `delivery_fee_item` | Link Books Item | when the fee is above 0 | |
| `delivery_tax` | Link Books Tax | no | |
| `items` | Table Books Online Order Item | yes | |

*Books Online Order Item* (new, `istable: 1`)

| Field | Type | Required | Notes |
|---|---|---|---|
| `item` | Link Books Item | yes | indexed; each item once per order |
| `quantity` | Float | yes | whole, 1 to 20, in the stock unit |
| `unit` | Link Books Uom | no | copied |
| `rate`, `amount`, `tax_amount` | Currency | yes | copied |
| `tax` | Link Books Tax | no | copied |

Other changes: Books Number Series `reference_type` gains `OnlineOrder`; `NUMBER_SERIES` in `series.py` gains `("WEB-", "OnlineOrder", "online_order_number_series")`; Books Defaults gains that field; `setup.py` and a patch insert the series with start 1 (the others start at 1001).

Relationships: Books Party 1 to N orders; order 1 to N rows; Books Item 1 to N rows; Books Location 1 to N orders (optional). Frappe's link checks stop deleting an item, customer or location an order points to.

**State transitions**: this spec only creates Open. Every other change belongs to spec 0045: Open → Fulfilled, Cancelled or Expired; Expired → Open, Fulfilled or Cancelled; Fulfilled → Cancelled, only when its invoice is cancelled; and `is_paid`. Cancelled is final. Until spec 0045's hourly job sets Expired, an Open unpaid order past `hold_until` is treated as expired wherever it is read.

**API surface**:

| Endpoint | Method | Key inputs | Key outputs | Auth | Key errors |
|---|---|---|---|---|---|
| `/checkout` | GET, HEAD | none | shell and form | Guest | 404 under it |
| `/order/<token>` | GET, HEAD | token | thank you page | Guest with the link | 404 |
| `frappe_books.store.checkout.review` | POST | `lines: list` (req), `fulfil: dict` (opt), `request_key: str` (opt) | the review answer `{state: open, html, payment_html, fulfil, agreed, notices, can_order, reason}`; `{state: exists, number, url, items}`; `{state: closed}` | Guest, `@frappe.read_only()`, 300 a minute per IP | 404 in `default`, 417, 429 |
| `frappe_books.store.checkout.place_order` | POST | `lines: list`, `fulfil: dict` (from the review answer), `buyer: dict` (`name`, `phone`, `second_phone`, `area`, `directions`, `note`), `payment: str`, `agreed: dict`, `request_key: str` (all req), `website: str` (opt) | one of `{state: placed, existing, number, url, items}`, `{state: changed, ...}` with the review answer's other keys, `{state: invalid, errors: {field: message}, payment_html}`, `{state: refused, message}`, `{state: closed}` | Guest, 60 an hour per IP | 404 in `default`, 417 (also a bad `request_key`), 429 |
| `store.checkout.assert_orderable(cart, payment)` | Python | cart, option key | the copied payment and location values | internal | `NotOrderable` |
| `store.catalogue.available_quantities(items, location=None)` | Python, changed | items, location | `{item: Decimal}` after holds | internal | none |
| `store.catalogue.held_quantities(items)` | Python, new | items | `{(item, location): Decimal}` | internal | none |
| `store.totals.store_totals` | Python, changed | as spec 0043 | also each line's `tax_name`, and `fee_item`, `fee_tax_name`, `fee_tax` | internal, never sent out | none |

`agreed` is `{"mode", "point", "pickup": [label, address, hours] or null, "lines": [[item, qty, price], ...], "delivery_fee", "tax", "total"}`. `lines` holds only the lines being ordered, with `qty` as ordered, in cart order. Amounts are decimal strings.

**`place_order` step by step**:
1. Check the state, the `request_key` format (`^[0-9a-f]{32}$`) and `website`. Clean and check the text and phone fields (AC-4, AC-5), and keep any errors for step 4.
2. `frappe.db.rollback()` to drop the old snapshot (nothing is written yet), then take the lock with ``SELECT name FROM `tabDocType` WHERE name = 'Books Online Order' FOR UPDATE WAIT 5`` through `frappe.db.sql`, since Frappe's query builder can't set a wait. This must be the first query of the new transaction.
3. Check the state again. Look up `request_key`; when found, answer `placed` with `existing: true`.
4. Check the payment option, then answer `invalid` when there is any error. Check the open order cap (AC-18).
5. `build_cart`, then compare `agreed` (AC-6), then `assert_orderable` (AC-17).
6. Match or create the customer, insert the order with `ignore_permissions` (its controller calls `clear_catalogue()`), and answer `placed` with `existing: false`.
7. Frappe commits at the end of the request, which frees the lock. Every other answer rolls back first.

Failures in steps 2 to 6 follow AC-19.

**Value sourcing**:

| Action | Value produced / displayed | Source |
|---|---|---|
| Review | Payment options | `public_settings()["payment_options"]` `key` and `label`; plus key `on_delivery` when `pay_on_delivery` is on, labelled by the fulfilment |
| Review | Lines, choice, fee, tax, total, notes | `build_cart(clean_lines(lines), fulfil)` |
| Review, Place | `reason`, `can_order` | the AC-3 texts and rule |
| Review | `number`, `url`, `items` of an earlier order | the order with that `request_key` |
| Place | Old values in notices | the browser's `agreed`, used for wording only, after its numbers are parsed as Decimals; an unreadable one gives only "The total is now {0}." |
| Place | Phone region | `company_country()`, then Country `code`, in capitals |
| Place | Phone example | `phonenumbers.example_number_for_type` for that region (mobile), national format |
| Place | `date`, `hold_until` | `now_datetime()`; plus Books Store Settings `hold_hours` |
| Place | `token` | `frappe.generate_hash(length=32)` |
| Place | `location` | the pickup row's `location`, or `delivery_location` |
| Place | Pickup copies | the chosen row's `label`, `address`, `opening_hours` |
| Place | Payment copies | the option row's `label`, `instructions`, `payment_method`; or the AC-3 label and `pay_on_delivery_method` |
| Place | Row money and tax | `build_cart` lines and the extended `store_totals` |
| Place | `existing` | true when step 3 found the key, false after an insert |
| Place | `number`, `url`, `items` | the order's name; `/order/<token>`; the order's item names |
| Holds | Held or not | order `status`, `is_paid`, `hold_until` against `now_datetime()` |
| Thank you page | Everything but the shop's details | the stored order |
| Thank you page | WhatsApp number, store address in the link | `store_identity(public_settings())` |
| Thank you page | Money text, time text | `pages.money_text` with the order's `currency`; `format_datetime` in English, site time zone |

**Key invariants**:
- The lock is the first query of a fresh transaction. MariaDB fixes what a transaction sees at its first plain read, so a read before the lock would miss the order just saved by the request it waited for.
- `place_order` and the staff actions that can hold stock again (`mark_paid`, `keep_longer` and `fulfil`, spec 0045) take this lock, through `store.locks.lock_shop()`, for at most 5 seconds of waiting. `place_order` takes no item lock. The staff actions take their locks in the order shop, order row, items. The counter never waits for the shop lock.
- What is stored equals what the buyer last saw: `agreed` matched, and `grand_total` = `subtotal` + `delivery_fee` + `tax_total`.
- Stock and holds are read from the database under the lock, never from a cache. Only the listing is cached, and `clear_catalogue()` clears it after the commit.
- Availability is worked out only in `available_quantities()`, and holds only in `held_quantities()`.
- One `request_key` gives at most one order, backed by a unique index.
- Every insert, change of `status`, `is_paid` or `hold_until`, and deletion of an order calls `clear_catalogue()` from the controller.
- Buyer details never appear in a log, an error message, a URL or an analytics event.

**Security model**: Guests can create an order only through `place_order`, and read one only with its token (128 random bits). The order page is written as if the link will be forwarded. Staff read by role and location (AC-21). `payment_method` and `location` are ordinary fields to staff and never reach a guest. The IP limit trusts `X-Forwarded-For`, as the cart's does, so it only slows abuse; the phone cap and hold time bound what one number can do, not a script that invents numbers. Such a script could keep the shop's whole online stock on hold and renew it. Counter sales would still work. This is accepted; staff can cancel up to 100 unpaid orders at once (spec 0045 AC-16). The orders hold personal data (name, phones, address, note): nothing is removed on a timer, and a Manager can delete an order when a buyer asks, unless it is Fulfilled (AC-21). Its Customer record is deleted separately.

**Configuration required**: none new.

**Critical test scenarios**:
- Happy path: a pickup order for 2 items, one taxed, placed from item page to thank you page; the order, rows, totals, hold and new Customer match, and the cart is empty; verifies **AC-1**, **AC-2**, **AC-3**, **AC-7**, **AC-11**, **AC-14**, **AC-15**, **AC-22**
- Last unit: two real database connections order the last unit at once; one is `placed`, the other `changed`, and one order exists; a lock held longer than 5 seconds gives the busy answer; a failure after the customer insert leaves neither customer nor order; verifies **AC-8**, **AC-19**
- Holds: stock 2 at D and 5 at S, a delivery order of 4 held at D: the total is 3, S gives 3 and D gives 0 or less; after `hold_until` all of it is back; a paid order keeps its hold; verifies **AC-9**
- Counter: with every unit on hold, a POS sale and a shipment go through, also while another connection holds the checkout lock; verifies **AC-10**
- Changed: price up, price down, quantity lowered, item unpublished, 10 asked with 8 left, fee, tax and pickup address changed; each places nothing and names the change; a tampered `agreed` never changes a stored amount; verifies **AC-6**
- Double submit: the same key sent twice in turn and at once gives one order and the same `url`; a request aborted after the server saved, then retried, does too; when a field was edited in between, the page says the changes are not in the order; when the first request never reached the server, the retry is a normal order with the edits saved; reopening the page after that for the last unit shows "You already placed order", and both buttons do what they say; verifies **AC-13**
- Phones and customers: `0712 345 678`, `+255 712 345 678` and `00255712345678` match one customer; a Supplier with that phone doesn't; two customers with it give the oldest; a taken name gets the phone added; the matched record is unchanged; verifies **AC-5**, **AC-12**
- Form: each field's limit and message; a name of `A & B` is stored as typed; `<script>` in every field shows as harmless text in the store and in Desk; verifies **AC-4**, **AC-20**
- Limits: the 4th open unpaid order for a phone is refused, and allowed again once one is paid or lapsed; a filled `website` is refused; the 61st call gets 429; verifies **AC-18**
- Settings changed: the payment option disabled while the form is open (the text typed stays and the new options show), the fee item changed to Purchases; verifies **AC-17**
- States: each AC-16 row; payment details are gone when lapsed or cancelled; a wrong token and an order number are 404; the page source holds no name, full phone, address or location; verifies **AC-15**, **AC-16**, **AC-20**
- Permissions: a Cashier gets `PermissionError`, a User reads but can't write or delete, a Manager can't delete a Fulfilled order, a limited user sees only their location, and no order without one; after a delete, Deleted Document holds only the order number and no Version row is left; verifies **AC-21**
- Private errors: an error forced in the customer insert leaves an Error Log and an answer with no name, phone, address or note anywhere, `_server_messages` included; verifies **AC-19**, **AC-20**
- Browser: 375 px and desktop, no JavaScript, blocked storage, failed review, Enter pressed in a field before and after the script loads (no buyer detail in any URL), only the two POSTs, one script tag; verifies **AC-19**, **AC-23**, **AC-24**
- Never opened: `/checkout`, `/order/<token>` and both methods answer as if the store didn't exist; verifies **AC-1**

## Build plan

Tracer Bullet: one pickup order travels from the cart to a thank you page, with its hold, before anything is thickened.

1. [x] **Thin thread, record**: both DocTypes, permissions, the number series with its patch, `clear_catalogue()` and the `as_json` cut on delete in the controller; satisfies **AC-7**, **AC-21**, **AC-22**
2. [x] **Thin thread, order**: routes, redirects, the shell with name, phone and payment, `review`, `place_order` with the lock, the `agreed` check, `request_key`, a simple customer match, pickup only, and a bare thank you page; satisfies **AC-1**, **AC-3**, **AC-8**, **AC-13**, **AC-14**, **AC-20**, **AC-23**, **AC-25**
3. [x] **Holds**: `held_quantities`, the new `available_quantities` rule, the two connection tests and the counter tests; satisfies **AC-8**, **AC-9**, **AC-10**, **AC-11**
4. [x] **Buyer and customer**: every field with its checks, delivery, phone parsing, matching and names; satisfies **AC-2**, **AC-4**, **AC-5**, **AC-12**
5. [x] **Changes and refusals**: change notices, `assert_orderable`, the phone cap, the hidden field, rate limits, the lock wait, the retry, rollbacks and private error logging, the `exists` answer; satisfies **AC-6**, **AC-13**, **AC-17**, **AC-18**, **AC-19**, **AC-20**
6. [x] **Thank you page**: all states, payment details, WhatsApp text, headers; satisfies **AC-15**, **AC-16**
7. [x] **Look and phone**: styles, fallbacks and the Playwright specs; satisfies **AC-2**, **AC-19**, **AC-23**, **AC-24**

## Consequences

**Positive**:
- The total a buyer agrees to is the total stored, down to each line's tax.
- One lock settles the last unit, double submits, the phone cap and customer matching, and no counter sale ever waits for it.
- Holds free themselves without a job, so a missed scheduler run can't block stock.
- Online orders never touch the books until staff act.

**Negative / tradeoffs**:
- A shop can sell held goods at the counter and leave an online order short.
- Orders in one shop are placed one at a time. Each takes well under a second, but a very large sale would queue.
- Fake orders can hold stock for the hold time and leave junk Customers. A script that invents phone numbers can hold all of a shop's online stock until staff cancel its orders.
- Anyone who types a customer's phone number has their order linked to that customer. Staff should check before relying on the link.
- Buyers with one phone and several real unpaid orders are stopped at 3.
- A buyer whose shop closes its store sees the closed page in place of their order.
- Personal details of unfulfilled orders stay until a Manager deletes them.
- Shop promotions made with pricing rules don't show online.

**Neutral**:
- Two DocTypes, one migration and one patch.
- `cart.py`, `totals.py`, `catalogue.py` and the shared script change, and the pinned `public_settings()` test gains `key`.

## Follow-up

- [x] Amend specs 0041 (AC-1, Configuration, Follow-up), 0042 and 0043 (Configuration): `books_store_preview` is removed by spec 0045, not this one. Amend 0043 AC-19 for the checkout requests.
- [x] Spec 0045: remove `books_store_preview`; cancel many orders at once, to free stock held by fake orders; the list, actions, push and the job that sets Expired; orders left short by a counter sale; paying or fulfilling a lapsed order (check stock again); the invoice keeps the order's rates and taxes, skips pricing rules, and matches `grand_total`.
- [x] Spec 0046: InitiateCheckout is sent from `/cart`, on the press of Checkout, and Purchase once per order from `/checkout`. The thank you page never loads a pixel, since its address is the key to the order.
- [ ] Glossary: say that a hold is worked out from open orders and binds the online store only.
- [ ] /sync: add `store/checkout.py`, the templates, the fourth browser key and the lock rule to `frappe_books/store/AGENTS.md`.
- [ ] Feature 49 docs: holds, counter sales, how customers are matched, and deleting an order when a buyer asks.
