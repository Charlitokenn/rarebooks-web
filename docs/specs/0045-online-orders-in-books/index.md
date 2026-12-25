# 0045. Online orders in Books

**Date**: 2026-12-25
**Status**: Accepted

Decision history (context, options and reasoning) lives in [rationale.md](rationale.md).

## Summary

Staff get a place in `/books` to work the orders buyers place in the online store: a list, a push notification for each new order, and buttons to mark an order paid, keep its items longer, fulfil it or cancel it. Nothing reaches the accounts until an order is fulfilled. Then one step posts the invoice, the stock and any payment together, exactly once and for exactly the total the buyer agreed to. This spec also removes the hidden store flag, so shops can go live.

## Requirements

**User stories**:
- As shop staff, I want to know within a minute that an online order came in, so I can prepare it.
- As shop staff, I want to turn an order into a sale with one action, on my phone, without typing it again.
- As a shop owner, I want online sales, money and stock to be right in my books, and never posted twice.
- As a shop owner, I want fake and unpaid orders to stop holding my stock.
- As a buyer, I want to pay the total I agreed to, and see where my order stands.

**Acceptance criteria**:
- **AC-1**: List. "Online Orders" sits in the Sales group of the sidebar, after Sales Quotes, for users who can read Books Online Order, once the site's store was opened (AC-20). It opens the list filtered to `status` Open, newest first. Clearing the filter shows every order. Columns: number, state (AC-3), buyer name, total, Delivery or Pickup, date. List search covers number, buyer name and phone, in every state whatever the filter, so a late payer's expired order is found. There is no New button. An empty list says "No online orders yet."
- **AC-2**: Order screen. An order opens in the normal form at `/books/edit/OnlineOrder/<number>`, read only, at any width. It shows the buyer, both phones, note, delivery place or pickup point, items, totals, the way to pay the buyer chose, `hold_until`, and, once set, the payment, cancel reason, note and sales invoice. Fields with no value are hidden. `token` and `request_key` never show. On open and after each action the screen calls `order_details` (see API), which says which actions apply now.
- **AC-3**: State shown. The list and form show one pill:

  | Order | Pill | Colour |
  |---|---|---|
  | Open, unpaid, hold running, pays now | Waiting for payment | amber |
  | Open, unpaid, hold running, `pay_on_delivery` | Pay on delivery, or Pay on pickup | blue |
  | Open, unpaid, `hold_until` passed | Hold ended | gray |
  | Open, paid | Paid | green |
  | Fulfilled | Fulfilled | green |
  | Expired | Expired | gray |
  | Cancelled, `is_paid` 0 | Cancelled | red |
  | Cancelled, `is_paid` 1 | Cancelled, was paid | red |
- **AC-4**: Which actions apply. The server decides, and refuses any other action with the AC-15 message.

  | Order | Actions |
  |---|---|
  | Open, unpaid | Mark as paid, Fulfil, Keep longer, Change customer, Cancel |
  | Open, paid | Fulfil, Mark as not paid, Change customer, Cancel |
  | Expired | Mark as paid, Fulfil, Keep longer, Change customer, Cancel |
  | Fulfilled, Cancelled | none; Fulfilled links to its invoice |

  Contact buttons (AC-14) show in every state. The main button is Fulfil for a paid or pay on delivery order, and Mark as paid otherwise. On a phone it sits in the footer, with the rest under More.
- **AC-5**: Mark as paid. A dialog asks for the payment method (prefilled with the order's `payment_method`), the date (today by default), a reference (required unless the method's type is Cash) and a clearance date (only when the method requires one). The date can't be before the order's date or after today, in the site's time zone. It shows the full total, which can't be changed: paid means all of it, once, by one method. It sets `is_paid` and the payment fields, and posts nothing to the ledger. A paid order keeps its hold with no end.
- **AC-6**: Mark as not paid. After a confirm, it clears `is_paid` and the four payment fields. When `hold_until` has passed, the order becomes Expired in the same step.
- **AC-7**: Coming back after the hold. Mark as paid, Keep longer and Fulfil on an order whose hold ended (or is Expired) first check that the store can still sell the items: for each tracked item while inventory is on, what checkout could sell now must cover the order. As at checkout, that is `available_quantities(items)` over every location for a delivery order, and `available_quantities(items, location)` for a pickup order. An order with no location counts over every location. Fulfil then also needs the stock on the shelf (AC-12). If so, Mark as paid and Keep longer set `status` Open. If not, nothing changes and the answer is "Not enough stock to bring this order back: {item}, {available} left of {needed}.", one line per item, with a negative number shown as 0.
- **AC-8**: Keep longer. On an unpaid order it sets `hold_until` to now plus the shop's `hold_hours`, never earlier than it was. It can be used again.
- **AC-9**: Fulfil. A dialog shows the total and the customer. For an unpaid order it asks "Did you receive the money?" with "Yes, now" (then the AC-5 fields) or "Not yet", and nothing preselected; the server refuses an unpaid order with no answer. For a delivery order while inventory is on it also asks where to ship from, starting at the order's `location`, with the locations the user may see. A pickup order always ships from its own location (spec 0040 AC-17). An order with no location (placed while inventory was off) asks for one in both cases while inventory is on, starting at the user's default. The server refuses any other location: "Pick a location you can use." or, for a pickup, "This order ships from {0}." On confirm, one transaction makes and submits:
  1. one Books Sales Invoice for the order (AC-10);
  2. its Shipment, when inventory is on and a row is tracked, from the chosen location;
  3. one Books Payment for the full total, when the order is paid or the answer was "Yes, now".

  The order becomes Fulfilled, and its `location` becomes the one shipped from. "Yes, now" also stores the payment fields and `is_paid`. "Not yet" leaves the invoice Unpaid, to be paid on the invoice as today. If any part fails, nothing is saved and the order stays as it was.
- **AC-10**: The invoice is the order. Its customer, items, quantities, rates and row taxes are the order's, with the delivery fee as its own row when above 0. It is in the order's currency at rate 1, whatever currency the customer has. Pricing rules, coupons, price lists, free items and POS rate limits never touch it, also when the user can't change POS prices. It is dated when it is fulfilled. The payment is dated `paid_on`. The customer earns loyalty points as on any sale.
- **AC-11**: Same total. The submitted invoice's `grand_total` must equal the order's, checked before anything is committed. If not, fulfil stops with "The tax changed since this order was placed. The buyer agreed to {0}, and the invoice would be {1}. Cancel this order, or make the sale by hand." and saves nothing.
- **AC-12**: Short stock. While an order can be fulfilled, the form lists each tracked item whose stock at the order's location is below its quantity: "{item}: {here} of {needed} at {location}." It adds "{other} has enough." for a location the user may see that has the whole quantity. This is stock on the shelf by the shipment's own rule (the balance now, capped by later entries), not less holds, so the form and the shipment never disagree. While an order has no location, no shortage is listed until one is picked, and Fulfil still checks it. Fulfil refuses a shortage at the chosen location with the same lines. There is no part fulfilment, and quantities can't be edited.
- **AC-13**: Cancel. A dialog asks for a reason (Buyer asked, Out of stock, Not paid, Fake order, Other) and an optional note, required for Other, at most 300 characters. For a paid order it warns "The buyer paid {0}. Give the money back yourself. Books posts nothing for it." The order keeps its payment fields. The hold ends at once. The buyer's page never shows the reason or note.
- **AC-14**: Contact. Three buttons: WhatsApp (opens `https://wa.me/<digits>` with the text below), Call (`tel:`), and Copy order link (the buyer's `/order/<token>` address, then "Link copied."). Staff press send themselves. The text is in English and holds no buyer details:

  | Order | Text |
  |---|---|
  | Waiting for payment | "Hello, this is {store}. We have your order {number} for {total}. Please pay so we can keep your items: {link}" |
  | Open, paid or pays on delivery or pickup | "Hello, this is {store}. We received your order {number} and are preparing it: {link}" |
  | Hold ended or Expired | "Hello, this is {store}. We no longer keep the items of your order {number}. Do you still want them? {link}" |
  | Fulfilled | "Hello, this is {store}. Thank you for your order {number}: {link}" |
  | Cancelled | "Hello, this is {store}. Your order {number} was cancelled: {link}" |
- **AC-15**: Exactly once, and only what staff saw. Fulfil and Cancel send whether the screen showed the order as paid (`money`, `was_paid`), and are refused when that changed meanwhile, so nobody cancels a paid order without the refund warning or fulfils a paid one as unpaid. Two people, two taps or a repeated request never post a second sale. The later action changes nothing and answers "This order was just {fulfilled, cancelled, marked as paid, marked as not paid}. Check it again." (or "This order expired. Check it again."), and the screen reads the order again. A database clash (deadlock or error 1020) is rolled back and tried once more, then answers "Something else changed at the same moment. Try again." After an action with no answer (timeout or lost connection), the screen reads the order again before it offers any button, so staff see whether it worked.
- **AC-16**: Many at once. The list has the Item list's Select mode. "Cancel orders" asks for one reason and note (AC-13) and cancels up to 100 picked orders. Paid, fulfilled and cancelled ones are skipped. The answer says "{0} orders cancelled." and names each skipped order with why: "Paid. Open it to cancel.", "Already fulfilled.", "Already cancelled." or, for one that is missing or that the user can't read, "Not found.". Once 100 are picked, no more can be ("Pick at most 100 orders.").
- **AC-17**: Expiry. An hourly job sets `status` Expired on Open, unpaid orders whose `hold_until` passed. It locks and checks each again first, so it never expires one just paid or extended, saves each on its own, and one failure doesn't stop the rest. Stock was already free (spec 0044 AC-9). It also runs on a locked site.
- **AC-18**: New order push. Within a minute of a placed order, each enabled user with Books User, Books Manager or System Manager who may read that order (location limits included) and has a registered device gets one push: title "New online order {number}", text "{total}, delivery" or "{total}, pickup at {point}", linking to the order. It holds no buyer details. A repeat of the same order sends nothing. A new switch "New online order" in Notification Settings, on by default for new and existing sites, turns it off. Other pushes keep their recipients. A push failure never stops or slows the order, and its log holds no buyer details.
- **AC-19**: Payment push. Mark as paid sends a push to Managers, except the one who did it: title "Payment received", text "Order {number}: {total}", linking to the order. It never names the buyer, unlike the push of other payments, since a customer made at checkout is named after the buyer, sometimes with their phone. Fulfilling an order that was already paid sends none. "Yes, now" at fulfil sends this same push once. The payment itself never sends its own. The existing switch controls it.
- **AC-20**: Going live. `books_store_preview` is removed everywhere, and a value left in a site's config does nothing. The shop's own switch decides (`store_enabled`, with spec 0040 AC-4). The Online Store screen and publishing show to those with the rights. The boot sends `books.store_opened` (`store_ever_opened`) in place of `store_preview`; the sidebar entry of AC-1 follows it. The first time a store is opened, the site's cache is cleared after the save is committed, so every user's sidebar and the public pages follow on the next load. A store already switched on goes live with the update.
- **AC-21**: Rights. Every action checks on the server that the caller can read this order (role and location) and can submit Books Sales Invoice; `cancel_orders` checks each order and skips those it may not read. A Cashier gets `PermissionError` everywhere. Users still can't write an order through the API or Desk. On a locked site actions fail with the usual lock notice.
- **AC-22**: Undone sales. Cancelling the invoice sets its order to Cancelled with reason "Sale cancelled". A return leaves the order Fulfilled. An amended invoice is a normal invoice with no link to the order: the server clears `online_order` when `amended_from` is set, before the check below, since Desk copies `no_copy` fields on an amendment. A return or amendment of any sales or purchase invoice keeps the currency and rate of the invoice it comes from while its party is the same. A different rate typed on an amendment stays, since amending is how a wrong rate is put right; a return never takes another rate. With another party it takes that party's currency, as today. In `/books`, cancelling such an invoice first warns "This also cancels online order {0}, and it can't be opened again." Nobody can set or change `online_order` on an invoice; only fulfil does.
- **AC-23**: Customer. While an order isn't Fulfilled or Cancelled, staff can pick another Books Party with role Customer or Both. The buyer's typed name and phones stay as they were.
- **AC-24**: Delete. As in spec 0044 AC-21, a Fulfilled order can't be deleted. Deleting a Cancelled one whose invoice was cancelled also clears the link on that invoice, so buyer details can always be removed.
- **AC-25**: History. The order shows a History block, newest first, with who did it and when: "Marked as paid" (with method and reference), "Marked as not paid", "Kept until {0}", "Customer changed to {0}", "Fulfilled", "Cancelled" (with the reason) and "Expired". A payment undone later stays readable here.
- **AC-26**: Phone and language. At 375 px there is no sideways scroll, dialogs open as sheets, and every action works. Each new text in `/books` and in a push is translated, with a Kiswahili translation.

## Decision

**Chosen option**: Option 1: Books Online Order stays a plain record until fulfil, and fulfil posts invoice, shipment and payment in one transaction.

Staff work orders only through whitelisted methods in a new module, `frappe_books/store/fulfilment.py`. Each takes an order's name, locks and reads the order itself, and never trusts a copy sent by the browser. The sales invoice carries a unique `online_order` link, and a flag set only by fulfil keeps the agreed prices.

**Implementation skills**: `frappe-app-dev` (`frappe/skills`, `.agents/skills/frappe-app-dev/`) · `mariadb-query-optimization` (`mariadb/skills`, `.agents/skills/mariadb-query-optimization/`) · `vue-best-practices` (`vuejs-ai/skills`, `.agents/skills/vue-best-practices/`) · `playwright-best-practices` (`currents-dev/playwright-best-practices-skill`, `.agents/skills/playwright-best-practices/`)

## Rationale

Reasoning and options: see [rationale.md](rationale.md).

## Feature design

**Design source**: the current Books UI: its list, form, status pills, dialogs and phone sheets.

**Data model sketch** (signed off by the engineer):

*Books Online Order* (from spec 0044) gains:

| Field | Type | Required | Notes |
|---|---|---|---|
| `paid_on` | Date | when `is_paid` | AC-5 |
| `paid_method` | Link Books Payment Method | when `is_paid` | `payment_method` stays the buyer's choice |
| `payment_reference` | Data (140) | when the method isn't Cash | |
| `payment_clearance_date` | Date | when the method requires it | |
| `cancel_reason` | Select Buyer asked, Out of stock, Not paid, Fake order, Other, Sale cancelled | when Cancelled | "Sale cancelled" is set only by AC-22 |
| `cancel_note` | Small Text | for Other | at most 300 |
| `sales_invoice` | Link Books Sales Invoice, virtual | no | read from the invoice, never stored |

*Books Sales Invoice* gains `online_order` (Link Books Online Order, nullable, `unique`, `read_only`, `no_copy`, shown only when set). *Books Notification Settings* gains `online_order` (Check, default 1), added to `EVENTS` with a patch that runs `store_default_events()`.

Relationships: order 1 to 0..1 invoice (the link is stored on the invoice only, so neither record blocks deleting the other for good); Books Payment Method 1 to N orders. One migration, one patch.

**State transitions**:
- Open → Fulfilled (fulfil), Cancelled (cancel), Expired (job, or mark as not paid after the hold ended)
- Expired → Open (mark as paid, keep longer), Fulfilled, Cancelled
- Fulfilled → Cancelled (only by cancelling the invoice)
- Cancelled is final. `is_paid` goes 0 → 1 → 0 only while Open (or from Expired, which reopens).

**API surface** (all in `frappe_books.store.fulfilment`, POST, session user, checked by AC-21):

| Method | Key inputs | Key outputs | Key errors |
|---|---|---|---|
| `order_details` | `name: str` | `{status, is_paid, hold_ended, actions: [str], shortages: [{item, needed, here, location, elsewhere}], locations: [str], payment_method, sales_invoice: {name, status} or null, whatsapp_url, phone, page_url, history: [{when, user, text}]}` | `PermissionError`, 404 |
| `mark_paid` | `name`, `payment_method: str`, `paid_on: str` (req), `reference: str`, `clearance_date: str` (opt) | the `order_details` answer | AC-5, AC-7, AC-15 texts |
| `mark_unpaid` | `name` | same | AC-15 |
| `keep_longer` | `name` | same | AC-7, AC-15 |
| `fulfil` | `name`, `money: str` (req: `paid`, `now`, `not_yet`), `payment: dict` (req for `now`: `payment_method`, `paid_on`, `reference`, `clearance_date`), `location: str` (opt) | same | AC-7, the AC-9 location texts, AC-11, AC-12, AC-15, and any refusal of the invoice, shipment or payment in its own words |
| `change_customer` | `name`, `party: str` | same | "Pick a customer." |
| `cancel_order` | `name`, `reason: str`, `was_paid: bool` (req), `note: str` (opt) | same | AC-13, AC-15 |
| `cancel_orders` | `names: list` (1 to 100), `reason`, `note` | `{cancelled: [name], skipped: [{name, reason}]}` | 417 above 100 |

Refusals are `frappe.throw` (HTTP 417). `actions` holds `mark_paid`, `mark_unpaid`, `keep_longer`, `fulfil`, `change_customer`, `cancel`, main action first. `money` must be `paid` for a paid order and `now` or `not_yet` for an unpaid one, else the AC-15 text.

Internal functions:

| Function | Role |
|---|---|
| `fulfilment.expire_orders()` | the hourly job (`hooks.scheduler_events`) |
| `fulfilment.sale_cancelled(invoice)` | called by `BooksSalesInvoice.on_cancel` when `online_order` is set |
| `store.locks.lock_shop()` | checkout's `_lock_shop`, moved so both use one |
| `inventory.stock.shelf_quantities(items)` | `{(item, location): Decimal}` now, by the rule of `_available_quantities` there; AC-12 only |
| `fulfilment.ship_location(order, picked)` | the one place that decides where an order ships from: pickup, the order's `location`; delivery, the picked one, else the order's; an order with none, the picked one. Checks AC-9's rules. Details, shortages, checks and invoice all use it |
| `notifications.online_order_placed(order)` | AC-18, called at the end of checkout's `_place` after the insert; queues the job |
| `notifications.online_order_paid(order)` | AC-19 |

**How an action runs**:
1. Check that the caller may read Books Online Order and submit Books Sales Invoice.
2. `frappe.db.rollback()` for a fresh transaction (nothing is written yet). `mark_paid`, `keep_longer` and `fulfil` then take the shop lock (`lock_shop()`, 5 seconds; a timeout answers "The store is busy. Try again."). Read the order with `for_update=True`. The locks come first, for the reason in spec 0044's invariants.
3. Check this order's permission, then its state (AC-4, AC-15). `hold_ended` is worked out now, under the lock.
4. Do the work. Save the order with `save(ignore_permissions=True)`, never `db_set`, so history and `clear_catalogue()` follow.
5. Frappe commits at the end of the request. Every error rolls back. A deadlock or error 1020 starts again once from step 2, with a fresh transaction and new locks. A lock timeout isn't tried again and gives the busy text.

`cancel_orders` locks its orders in name order, in one transaction.

**The invoice fulfil builds**: a new Books Sales Invoice with `flags.from_online_order = True`, inserted and submitted on the same object with `ignore_permissions`. In `BooksSalesInvoice`, that flag:
- skips `pricing.price` in `set_prices` and calls `populate_defaults()` alone;
- keeps the order's currency and exchange rate 1 in `_populate_currency` (which also learns to keep the currency and rate of `return_against` or `amended_from` while the party is the same, AC-22);
- makes `is_held_to_pos_limits()` false.

`validate` refuses an `online_order` without the flag. AC-11 is checked right after submit, in the same transaction, since submitting works the totals out again. A refusal rolls it all back.

**Value sourcing**:

| Action | Value produced / displayed | Source |
|---|---|---|
| Invoice | `party`, `currency`, `online_order` | order `party`, `currency`, `name` |
| Invoice | `date` | `now_datetime()` |
| Invoice | `account` (receivable) | the customer's default account, by today's `_party_account` rule |
| Invoice | `location` | `ship_location()`; set also while location tracking is off, since the shipment follows it. With inventory off: the order's, else today's default chain |
| Fulfil dialog | first location of an order with none | `locations.default_location(SALES_FALLBACK)` |
| Invoice | `price_list`, `coupons`, `is_pos` | empty, empty, 0 |
| Invoice | `make_auto_stock_transfer` | 1 when inventory is on, else 0; never the Books Defaults rule |
| Invoice | `make_auto_payment` | always 0; fulfil makes the payment itself |
| Invoice | `loyalty_program` | the customer's, filled by `populate_party_defaults` as today, so points are earned on submit |
| Invoice row | `item`, `quantity`, `unit`, `transfer_unit` | order row `item`, `quantity`, `unit`, `unit` |
| Invoice row | `rate`, `is_manual_rate` | order row `rate`; 1 |
| Invoice row | `tax` | order row `tax`, or `""` when it had none. Never `None`, which refills it from the item |
| Invoice row | income `account`, description, HSN code | the item, as today |
| Fee row | item, quantity, rate, tax | `delivery_fee_item`, 1, `delivery_fee`, `delivery_tax` or `""` |
| Shipment | everything | today's automatic transfer (`invoice_transfer`) at the invoice's `location` |
| Payment | base values | `map_invoice_payment(..., payment_method=paid_method, ignore_permissions=True)`: a new optional argument that skips `_settling_account` and `_settling_method`, so no default account is needed |
| Payment | `payment_method`, `reference_id`, `clearance_date` | `paid_method`, `payment_reference`, `payment_clearance_date` |
| Payment | `payment_account` | the method's `account`, else Books Defaults `sales_payment_account`, else "Set a default payment account in Books Defaults." |
| Payment | `date` | the invoice's `date` when `paid_on` is today, else midnight of `paid_on` |
| Payment | no push of its own | `flags.books_counter_payment`, always set by fulfil |
| Payment push | text, link, tag | `name`, `money_text(grand_total)`; `/books/edit/OnlineOrder/<name>`; `online_order_paid:<name>`. Sent after `mark_paid` and after `fulfil` with `now` |
| Mark as paid | Dialog defaults | order `payment_method`; today in the site's time zone |
| Keep longer | `hold_until` | the later of its value and `now_datetime()` plus Books Store Settings `hold_hours` |
| Details | `hold_ended` | `status` Open, `is_paid` 0 and `hold_until` not after now, or `status` Expired |
| Details | `shortages` | `shelf_quantities` at the order's location, `track_item`, `enable_inventory`; `elsewhere` is the first location by name that has enough and that the user may see |
| Details | `locations` | every Books Location, or the user's `allowed_location_names` when limited; empty with inventory off, or for a pickup that already has a location |
| Details | `sales_invoice` | the invoice whose `online_order` is this order |
| Details | `whatsapp_url` | order `phone` digits, the AC-14 text by state |
| Details | `history` | the order's Version rows (`track_changes`), read on the server and turned into the AC-25 texts; `user` is the full name, "Books" for the job |
| Contact | store name, link | `store_identity(public_settings())`; `<store url>/order/<token>` |
| Contact, push | money text | `pages.money_text(grand_total, currency)` |
| Pills | state | `status`, `is_paid`, `hold_until`, `pay_on_delivery`, `fulfilment`, all loaded with each list row. "Now" is the time in the site's zone (`boot.time_zone.system`), never the browser's |
| New order push | recipients | users with the three roles and a device, kept when `frappe.has_permission("Books Online Order", "read", doc=order, user=user)` |
| New order push | point name, link, tag | order `pickup_label`; `/books/edit/OnlineOrder/<name>`; `online_order:<name>` |
| AC-15 texts | what just happened | the order's `status` and `is_paid`, read under the lock |

**Key invariants**:
- One order gives at most one invoice: its row is locked, its status is checked under the lock, and `online_order` is unique.
- A Fulfilled order's invoice, shipment and payment were committed with it, or none of them exists.
- An invoice made from an order has the order's `grand_total`.
- `status`, `is_paid` and `hold_until` change only in `fulfilment.py`, always by a document save.
- An order that comes back to holding stock is checked under the shop lock, so it can't take the last unit another buyer was just promised. This widens spec 0044: `place_order`, `mark_paid`, `keep_longer` and `fulfil` take that lock, in the order shop, then order row, then items. The counter still never waits for it.
- Order pushes never run inside the action. The action only queues a job with the order's name after its commit; the job finds the recipients and sends. So checkout's lock waits for none of it, a rolled back order pushes nothing, and a failure to queue is caught. Both log only checkout's `_where` text (type and line numbers), since Frappe's default log records local values.
- Buyer details stay out of push texts, logs, analytics and URLs, except the buyer's own number in the WhatsApp and call links staff press.

**Security model**: Reading follows spec 0044 AC-21. Working an order needs that read right plus submit on Books Sales Invoice, so it gives nobody a new power. The fulfil flag is a Python flag a request can't set. Order pages hold personal data (name, phones, address), and staff now see the private page address too. The change history is the audit record for money marks.

**Configuration required**: none new. `books_store_preview` goes away.

**Critical test scenarios**:
- Happy path: a prepaid pickup order, one taxed item and one not: mark paid yesterday by a non cash method, fulfil today; invoice total, tax, stock at the point, payment date, method, account and reference all match, and the buyer's page reads complete; verifies **AC-5**, **AC-9**, **AC-10**, **AC-12**
- Delivery with a taxed fee, fulfilled "Not yet" from another location: a fee row, an Unpaid invoice, stock and `location` at the chosen place; a pickup order refuses another location; verifies **AC-9**, **AC-10**
- Prices hold: a matching pricing rule with a free item, a price list, a changed item price and tax, a customer in another currency, and a Books User who can't change POS prices with POS on; the total is the order's each time; verifies **AC-10**
- Total differs: a tax rate edited after the order refuses fulfil and leaves no invoice, shipment or payment; verifies **AC-11**
- Exactly once: two connections fulfil at once, then fulfil and cancel at once; one invoice exists and the loser gets the text; an aborted request that was saved shows Fulfilled after the reload; a failure in the payment leaves nothing; verifies **AC-9**, **AC-15**
- After the hold: the last unit held by a newer order refuses mark paid, keep longer and fulfil on the lapsed one; with stock back, each works; a lapsed delivery order comes back on stock held at another location, and a pickup order doesn't; a checkout racing a mark paid never promises the unit twice; verifies **AC-7**, **AC-8**
- Short: a counter sale empties the location; the form names a location with enough, a limited user sees only theirs, and fulfil is refused; verifies **AC-12**
- Stale screen: A's fulfil and cancel dialogs are open while B marks the order paid, then not paid; each of A's actions is refused; verifies **AC-13**, **AC-15**
- Locations: a limited user's API call with another location, a pickup with a different one, and an order with no location; stock dated later than now gives the same answer on the form and at fulfil; verifies **AC-9**, **AC-12**
- No default payment account: a paid order still fulfils with its method's own account; a return and a Desk amendment of an invoice for a foreign currency customer keep currency and rate, and an amendment to another party takes that party's currency; verifies **AC-9**, **AC-22**
- Undo: not paid before and after the hold ended; cancel of a paid order keeps its payment fields; cancelling the invoice cancels the order; an amended invoice has no link and prices as usual; an `online_order` sent through the API is refused; the cancelled order can be deleted; verifies **AC-6**, **AC-13**, **AC-22**, **AC-24**
- Job: expires only what it should, skips one paid while it ran, runs on a locked site; verifies **AC-17**
- Many: 3 unpaid and 1 paid order cancels 3 and names 1; 101 names is refused; verifies **AC-16**
- Push: recipients by role and location, no buyer details in either push, one per order and none on a repeat; a forced error still places the order and logs no name, phone or address; a paid order gives one payment push in all; verifies **AC-18**, **AC-19**
- Rights: a Cashier and a user limited to another location get `PermissionError` from every method; a direct write is refused; a locked site shows the lock notice; verifies **AC-21**
- Go live: with no config key, an open store is public and a never opened one is Frappe's own root; "Online Orders" shows after the first opening without a manual cache clear and stays when the store is off; verifies **AC-1**, **AC-20**
- Browser: list, every pill, form, dialogs, contact links and Select mode on desktop and at 375 px, in English and Kiswahili; history names the user; verifies **AC-1** to **AC-4**, **AC-14**, **AC-23**, **AC-25**, **AC-26**

## Build plan

Tracer Bullet: one prepaid pickup order goes from the list to a posted sale before anything is thickened. The flag goes last.

1. [x] **Thin thread, server**: the fields and migration, the shared shop lock, `order_details`, `mark_paid` and `fulfil` for a prepaid pickup order with its flag, invoice, shipment, payment, total check and rights; satisfies **AC-5**, **AC-9**, **AC-10**, **AC-11**, **AC-15**, **AC-21**
2. [x] **Thin thread, screen**: the `OnlineOrder` model, list, sidebar entry, pills, read only form, and the two dialogs; satisfies **AC-1**, **AC-2**, **AC-3**, **AC-4**
3. [x] **Fulfil in full**: unpaid orders, delivery with its fee, the location pick, shortages, clashes and lost answers; satisfies **AC-9**, **AC-12**, **AC-15**
4. [x] **The other actions**: not paid, keep longer, coming back after the hold, change customer, cancel, contact buttons; satisfies **AC-6**, **AC-7**, **AC-8**, **AC-13**, **AC-14**, **AC-23**, **AC-25**
5. [x] **Undone sales and delete**: the invoice cancel hook, amend, the guard on `online_order`, the link cleared on delete; satisfies **AC-22**, **AC-24**
6. [x] **Expiry and many at once**: the hourly job and Select mode; satisfies **AC-16**, **AC-17**
7. [x] **Pushes**: the new order push, its switch and patch, the payment push; satisfies **AC-18**, **AC-19**
8. [x] **Phone and Kiswahili**: footer, sheets, translations and the Playwright specs; satisfies **AC-26**
9. [x] **Go live**: remove the flag from `pages.py`, `boot.py`, `onlineStore.ts`, the router, sidebar, Item model, `api.ts`, CI, test helpers and READMEs; `store_opened`, the cache clear on first opening, and the deploy check below; satisfies **AC-20**

**Before you deploy**: list the stores this changes, and ask those owners. A store with `store_enabled` 1 goes public. One with only `store_ever_opened` 1 starts showing its closed page at the root address. Run this in each bench folder. It prints every site's name, with the fields that are on below it:

```bash
for config in sites/*/site_config.json; do
  site=$(basename "$(dirname "$config")")
  echo "$site"
  bench --site "$site" execute frappe.db.sql --args "[\"select field from tabSingles where doctype = 'Books Store Settings' and field in ('store_enabled', 'store_ever_opened') and value = '1'\"]" || echo "COULD NOT CHECK $site"
done
```

## Consequences

**Positive**:
- Books hold only real sales. Cancelling an order never needs a reversal.
- Fulfil reuses today's invoice, shipment and payment code, so reports, returns and loyalty work with no change.
- Shops can sell online from the day this ships.

**Negative / tradeoffs**:
- Money for a prepaid order isn't in the accounts until it is fulfilled, and then it changes the balance of the earlier paid date.
- Refunds of cancelled paid orders are only a reminder. Books doesn't track that the money went back.
- A tax rate changed between order and fulfil blocks the order.
- Fulfil holds the shop lock while it posts. If it waits on a busy counter sale, a buyer checking out can get "The store is busy."
- An order whose items are spread over several locations needs a stock movement first.
- A flood of fake orders is also a flood of pushes, until staff turn the switch off.
- Cancelling an order's invoice to correct it ends the order for good, and the buyer's page says so.
- The invoice code gains a second way to price a sale, which later pricing work must respect.

**Neutral**:
- One migration and one patch. `BooksSalesInvoice`, `invoice.py`, `payment.py`, `inventory/stock.py`, `checkout.py`, `sending.py` and the list view change.

## Follow-up

- [x] Amend spec 0044: other callers of the shop lock (Key invariants), the new state transitions, and the delete rule. Amend specs 0041 to 0043 where they say spec 0044 removes `books_store_preview`. Done 2026-12-25.
- [ ] Glossary: Online order and Hold, with keep longer, hold ended and expired.
- [ ] /sync: `fulfilment.py`, the lock order, the invoice flag and the new push in the store, notifications and frontend context docs.
- [ ] Spec 0046: Purchase fires when an order is placed, not when it is paid or fulfilled.
- [ ] Feature 49 docs: working orders, refunds by hand, short stock, tax changes, and going live.
- [ ] Later, if shops ask: a Ready step, refund tracking, part payments, a sidebar count, and usage events for these actions.
