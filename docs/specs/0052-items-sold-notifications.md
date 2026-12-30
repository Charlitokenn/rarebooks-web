# 0052. Items sold notifications

**Date**: 2026-12-30
**Status**: In Progress

## Summary

When a sale is made at the point of sale, or an online order is fulfilled, managers get one push notification for each item sold: its picture, how many were sold, how many are left, what was paid and the discount given. A sale sends at most 5 of these, plus one with the sale's total. Phones and browsers that can't show a picture (every iPhone and iPad, Safari, and Firefox for the large one) get the same text without it. A new "Items sold" switch lets a busy shop turn them off and keep today's payment notifications.

## Context

Push notifications (spec 0026) tell an owner that money came in: "{party} paid {amount}", once per POS sale. They do not say what was sold, what is left, or what discount the cashier gave. An owner away from the shop has to open /books to find out, and hears about stock only when an item reaches its reorder level.

Forces on the design:

- **Pictures.** Chrome, Edge, Opera and Samsung Internet show a large picture in a notification. Safari on iPhone, iPad and Mac shows neither a large picture nor a custom icon, and Firefox shows only the icon. macOS system notifications show no large picture in any browser. A web page can't change this.
- **Item pictures are private files**, often several megabytes straight from a phone camera.
- **Payload size.** A push message holds at most 4096 bytes, so a picture can't travel inside it.
- **Checkout speed.** Adding up an item's stock with a locking read during checkout would make two tills selling the same item wait for each other.
- **Volume.** One sale can hold 30 items, sent to every manager on every device.

## Requirements

**User stories**:
- As a shop owner away from the shop, I want to see each item sold with its picture, amount, discount and what is left, so I can follow sales and restock without opening /books.
- As a Books Manager of a busy shop, I want to turn the item notifications off and keep the payment ones.
- As an owner, I want to know when goods leave the shop before the money comes.

**Acceptance criteria**:
- **AC-1**: Submitting a POS sale sends one push per different item sold, whether the sale is paid, partly paid or on credit. Fulfilling an online order does the same. The same item on several rows counts as one item, with its quantities, amounts and discounts added up. The delivery fee row of an online order is not an item sold.
- **AC-2**: The title is "Sold: {quantity} {unit} {item}". The body starts with what is left, then the money, in the wording of the *Texts* table, for example "10 pcs left. Paid TZS 54,000, discount TZS 6,000". The discount shows only when it is above 0.
- **AC-3**: The amount of an item is what the customer pays for it, after every discount and with tax, before loyalty points, in the currency of the invoice. When points paid for part or all of a settled sale, the text says "points used" and never "Paid". The discount is everything taken off that item: its line discount, a pricing rule or coupon discount, and its share of a sale discount.
- **AC-4**: What is left is the item's total stock at all locations, the same count as the Low stock push, in the item's stock unit. The quantity sold is in the stock unit too. It is read just after the sale is saved, so a sale made in the same moment may already be counted. An item without **Track Inventory**, or a shop with inventory off, shows no "left" part.
- **AC-5**: A sale sends at most 5 item pushes: the 5 items with the highest amount, then by name. Which other pushes go out follows the *Which pushes go out* table. No sale sends more than 6 pushes to a device, low stock pushes and the pushes of online orders (spec 0045) aside. The total or the rest push is sent first, then the items from the lowest amount to the highest, so the biggest usually lands on top; Google doesn't promise the order.
- **AC-6**: A push for an item with a picture shows it small beside the text and large when opened out, on browsers that support each. The large one shows the whole picture, never cut. With no picture, one that can't be read, an expired sign in, no answer within 3 seconds, or a browser that can't show pictures, the push still shows with the same text and, where icons are supported, the RareBooks icon.
- **AC-7**: Item pictures stay private. A device loads a small copy with the sign in of its user, who must be allowed to read the item; anyone else gets a refusal and no picture. A picture at an outside address is never fetched. The copies hold none of the photo's hidden data (such as where it was taken).
- **AC-8**: Books Notification Settings has a new checkbox "Items sold", in the Notifications tab after "Payment received". It is on for new shops, and the update turns it on for existing ones; an unset value counts as on. When it is off, pushes are exactly as before this spec, except for AC-10 and AC-13.
- **AC-9**: The pushes go to every device of the enabled Books Managers and System Managers who may open the sale (AC-13), except those of the user who submitted the sale or fulfilled the order, each in the recipient's language. Tapping one opens the invoice of a POS sale, or the online order.
- **AC-10**: A return (refund) or an amended sale sends no item push and no payment push at submit. Cancelling sends nothing. Paying a POS sale later sends only the payment push of spec 0026 AC-5, never the items again, and paying out a refund later sends nothing.
- **AC-11**: Nothing here can block, slow down or undo a sale. The item pushes are built and sent by a job queued after the sale is saved, so a rolled back sale sends nothing. If the job can't be queued or fails, the sale stays saved and one Error Log entry per sale says so. An error in the item part never takes the total push with it. Item pushes and their logs never name the customer.
- **AC-12**: Every new text is translated at runtime and has a Swahili translation.
- **AC-13**: A manager limited to some locations (spec 0029 AC-16) gets the item pushes, the rest push and the total push of a POS sale only when they may open that invoice, and those of an online order only when they may open that order.

**Which pushes go out** ("total" is today's "Payment received" push; "rest" means the items beyond the first 5):

| Sale | "Items sold" on, "Payment received" on | "Items sold" on, "Payment received" off | "Items sold" off |
|---|---|---|---|
| POS, 1 item, money taken equals the item's amount | the item | the item | as today |
| POS, 1 item, any other money taken (part paid, loyalty points) | the item and the total | the item | as today |
| POS, 2 to 5 items, money taken | the items and the total | the items | as today |
| POS, more than 5 items, money taken | 5 items and the total, which also counts the rest | 5 items and the rest push | as today |
| POS, nothing taken and nothing owed (points or a full discount), up to 5 items | the items | the items | nothing, as today |
| POS, nothing taken and nothing owed, more than 5 items | 5 items and the rest push | 5 items and the rest push | nothing, as today |
| POS on credit, up to 5 items | the items | the items | nothing, as today |
| POS on credit, more than 5 items | 5 items and the rest push | 5 items and the rest push | nothing, as today |
| Online order, up to 5 items | the items | the items | as today |
| Online order, more than 5 items | 5 items and the rest push | 5 items and the rest push | as today |

An online order's own pushes (placed, marked paid) stay exactly as in spec 0045, so this feature never adds a total to them.

**Texts** (the English strings are the translation keys; `{quantity} {unit}` is joined in code, and an empty unit is left out):

| Part | Paid in full | Paid in full, points used | Partly paid | Nothing paid yet |
|---|---|---|---|---|
| Item title | "Sold: {0}", with "{quantity} {unit} {item}" | same | same | same |
| What is left | "{0} left" | same | same | same |
| Money, no discount | "Paid {0}" | "{0}, points used" | "{0}, partly paid" | "{0}, not paid yet" |
| Money, with a discount | "Paid {0}, discount {1}" | "{0}, discount {1}, points used" | "{0}, discount {1}, partly paid" | "{0}, discount {1}, not paid yet" |
| Money, only free rows | "Free" | "Free" | "Free" | "Free" |
| Rest title | "More items sold: {0}", with the count | same | same | same |
| Rest body | "Sale total: {0}" | same | "Sale total: {0}, partly paid" | "Sale total: {0}, not paid yet" |
| Total body, when it counts the rest | "{0} paid {1}. More items sold: {2}" | same | same | not sent |

The parts of the item body are joined with ". ". Without a "left" part, the body is the money alone. An item given a full discount reads "Paid TZS 0, discount TZS 5,000". A sale that is not settled says partly paid or not paid yet, even when points were used.

## Options considered

### Option 1: Extend the current push path, and let the service worker load a small private copy (chosen)

A job after the sale builds the item pushes. Each carries the address of a small picture on the shop's own site, which the service worker (the script that shows pushes) loads with the user's sign in.

**Pros**:
- Reuses the devices, recipients, languages, sending and logging of spec 0026.
- Checkout gains no lock and no slow work.
- Nothing private becomes public.

**Cons**:
- No picture once the sign in has expired.
- One new address on the server that makes pictures.

### Option 2: Fix in place, inside the checkout

Build every message in the submit, as today's payment push does.

**Pros**:
- The stock count is exact at the moment of the sale.
- One job fewer.

**Cons**:
- Adds up the stock of every item in the cart during checkout, with locks if the count must be exact, so busy tills wait or fail.
- Preparing pictures there would slow the sale down.

### Option 3: Public picture copies in the push

Give each item a public copy, as the online store does, and put its address in the push.

**Pros**:
- Simplest for the device, and works with an expired sign in.

**Cons**:
- Makes public the pictures of items the shop never published.
- Needs copies stored and cleaned up for every item.

### Option 4: One push per sale that lists the items

**Pros**:
- The fewest notifications.

**Cons**:
- Room for one picture and about one line of text, which is what you asked to get away from.

## Decision

**Chosen option**: Option 1: extend the current push path, and let the service worker load a small private copy.

One job per sale, queued after the commit, builds and sends the item pushes; a new signed in address serves small copies of item pictures to the service worker.

**Implementation skills**: `code-style` (`frappe/skills`, `.agents/skills/code-style/`) · `frappe-code-review` (`frappe/skills`, `.agents/skills/frappe-code-review/`)

## Rationale

Most of what this needs exists: devices, recipients, languages, the sender and its logs. What is new is per item content and a picture. Both are heavy for a checkout and neither has to be exact to the second, so they belong in a job after the sale is saved. The cost is that the stock count can already include a sale made in the same moment, which is still true when you read it.

The picture is loaded by the worker, not simply named in the notification, because the worker can then check the answer and fall back to the RareBooks icon. A browser given a picture address that fails shows a blank or default icon. Loading with the user's sign in keeps private pictures private, at the price of no picture after the sign in expires.

The limit of 5, and the total that doubles as the summary, keep a big sale to 6 notifications. The total stays on the path it uses today, apart from the item job, so an error in the new code can't take the payment notification with it, except for a sale of one item, where the item push replaces it.

## Feature design

**Data model**: one new field, no new doctype.

| Doctype | Field | Type | Rule |
|---|---|---|---|
| Books Notification Settings (single) | `items_sold` | Check, label "Items sold", description "One notification for each item in a POS sale or a fulfilled online order." | default 1; placed after `payment_received`; also added to `EVENTS` in `sending.py` |

**Surface**:

| Name | Kind | Inputs | Output | Who | Errors |
|---|---|---|---|---|---|
| `notifications.pos_sale_submitted(invoice, amounts)` | hook, called by Books Sales Invoice `on_submit` after the counter payments | the submitted invoice, the amounts taken | queues the item job and, by the table, the total | server only | never fails the sale |
| `notifications.pos_sale_paid(invoice, amounts)` | existing hook, now called only for a later payment (`pay_pos_invoice`) | same | the total push | server only | never fails the payment |
| `notifications.online_order_fulfilled(order, invoice)` | hook, called at the end of `fulfil`, after the payment is posted | the order and its invoice | queues the item job | server only | never fails the order |
| `notifications.send_items_sold` | job, `short` queue, timeout 300 seconds | `invoice`, `seller`, `state` (`paid`, `points`, `partly`, `unpaid`), `tell_rest` | sends the item pushes and the rest push | server only | logged once |
| `/api/method/frappe_books.notifications.item_picture` | whitelisted `GET` | `item`, `size` (`small` or `wide`) | WebP bytes, inline, `Cache-Control: no-store`, `X-Content-Type-Options: nosniff` | signed in, may read that Books Item | 403 with no right; 404 with no item, no usable picture or an unknown `size` |

**When each hook runs**:
- `pos_sale_submitted` only for an invoice with `is_pos` and with neither `return_against` nor `amended_from`. `on_submit` also runs for normal invoices and for those of online orders.
- `pos_sale_paid` only without `return_against`.
- `pay_at_counter` stops pushing by itself, since the submit and a later payment share it. Its work moves to a helper that returns the payment names and the amounts taken; `on_submit` and `pay_at_counter` both use it, and each calls its own hook. `pay_at_counter` and `pay_pos_invoice` still return only the names.
- `notify` queues through the same guarded after commit callback as `online_orders.py`, in place of `enqueue_after_commit`, whose failure fails a request that is already saved. This covers payment and low stock pushes too.
- `pos_sale_submitted` decides on the total first, then queues the items, each under its own guard. If the item part fails, the total is sent as today.

**Push message**: the data of spec 0026 (`title`, `body`, `link`, `tag`) plus an optional `image`, the picture address without its `size`. `fcm.send` adds the key only when there is one. An old worker ignores it, and the new worker shows a push without it as before.

**Service worker**, on a push with an `image`:
1. Accept it only when it is on the same origin and its path is exactly `/api/method/frappe_books.notifications.item_picture`.
2. Fetch `small`, and `wide` only when `"image" in Notification.prototype`, at the same time, with `credentials: "same-origin"`, and stop both after 3 seconds.
3. Fetch with `cache: "no-store"`. Use an answer only when it is OK and its type starts with `image/`, as a `data:` URL.
4. Show the push with `icon` = small or the RareBooks icon, and `image` = wide or nothing. Any error in steps 1 to 3 still shows it.

**Pictures**: two copies, made by a new function in `store/pictures.py`. `small` is a 192 pixel square cut from the centre, at most 10 KB. `wide` is 1024 by 512 pixels with the whole picture fitted on white, at most 60 KB, since Android cuts a notification picture to about that shape. The job makes them before it sends, so the first device doesn't wait, and leaves `image` out when they can't be made. They are kept in the site's Redis cache for 1 hour under the item's `image` value and the size, so a changed picture is never served from an old copy, and the browser keeps none; after that the address makes them again. Permission is checked on every request, before the cache is read.

**Value sourcing**:

| Action | Value | Source |
|---|---|---|
| Item job | items, quantity, unit | the submitted Books Sales Invoice's `items`, grouped by `item`; sum of `quantity`; Books Item `unit` (the stock unit), for sold and for left; written with `format_quantity` |
| Item job | which rows to skip | for an online order, rows whose `item` is the order's `delivery_fee_item` |
| Item job | item amount | sum over its rows of `item_discounted_total` when the invoice has `discount_after_tax`, else of `item_taxed_total` |
| Item job | discount | sum over its rows of `accounting.invoice.row_discount(invoice, row)`, which already includes `sale_discount_share` |
| Item job | "Free" | every row of the item has `is_free_item` |
| Item job | money format | `store.pages.money_text(amount, invoice.currency)`, which leaves decimals out of a whole amount; the total push keeps its format and company currency, as in spec 0026 |
| Item job | what is left | one plain grouped `SUM(quantity)` of Books Stock Ledger Entry for the items shown; 0 with no rows; a negative count is shown as it is; never `_stock_on_hand`, which locks |
| Item job | whether to show it | Books Item `track_item`, and Books Accounting Settings `enable_inventory` |
| Item job | `state`, POS | set at submit from the invoice's balance after the counter payments (`settlement.reload_balance`): nothing outstanding is `points` when `loyalty.redemption_amount(invoice)` is above 0, else `paid`; less than `base_grand_total` is `partly`, else `unpaid` |
| Item job | `state`, online order | the order's `is_paid` at the end of `fulfil`: `paid` or `unpaid`. Never the invoice in memory, whose balance is older than the payment |
| Item job, POS total | who may open the sale | `may_get` of `sending.recipients`: `frappe.has_permission` to read the invoice, or the online order, for that user |
| Item job | the seller to skip | `frappe.session.user`, read when the job is queued and passed to it |
| Item job | `tell_rest` | for POS, true when no total push went out for this sale; always true for an online order. It matters only with more than 5 items |
| Item job | the sale total in the rest push | the invoice's `grand_total` and `currency` |
| Item job | link | `/books/edit/SalesInvoice/{name}`, or `/books/edit/OnlineOrder/{online_order}` when the invoice has one |
| Item job | tags | `sold:{invoice}:{item}` and `sold:{invoice}:more` |
| Item job | long names | the item name is cut to 60 characters in the title only; tag and picture address use the whole name |
| Item job | `image` | the picture address with the URL encoded item name, when Books Item `image` made both copies |
| Total push | whether one item replaces it | `items_sold` on, one different item, and the money taken equal to the item amount times `exchange_rate`, rounded with `money.rounded` |
| Total push | the count of the rest | different items minus 5, when `items_sold` is on and there are more than 5 |
| Picture address | the photo | the File whose `file_url` equals Books Item `image`; an address on another host has none, so it answers 404 |

**Key invariants**:
- The job reads the invoice again, and sends nothing when it is no longer submitted.
- Item pushes and their logs never hold the customer's name. The job is queued and logged in the way of `notifications/online_orders.py`: an after commit callback that catches its own errors, and only `store.locks.where` of an error in the log.
- The rules at submit read only the invoice already in memory. They add no stock query and no lock.
- The job builds every message, then calls `send_job` once, so failures are logged once per sale.
- An error with one item's picture leaves out that picture only.
- `fcm.py` stays the only module that talks to Google.

**Security model**: recipients are Managers who may read that sale, checked for each user, since a location limit can hide it (spec 0029 AC-16). The "left" count covers all locations, as the Low stock push already does. The picture address checks the right to read that item for the signed in user, allows no guest, takes an item name and never a file path or URL, and only answers with a picture it made itself. An item's `image` was already checked on save to be a file its editor may read. It writes to no record, so it also works on a locked site.

**Critical test scenarios**:
- A POS sale of 2 items, with a line discount on one, paid by cash and card: two item pushes with the right amounts, discounts and stock, and one total, verifies **AC-1**, **AC-2**, **AC-3**, **AC-4**, **AC-5**
- Each row of the *Which pushes go out* table, with both switches on and off, verifies **AC-5**, **AC-8**
- The same item on three rows, one of them free, gives one push with the sums, verifies **AC-1**, **AC-3**
- `discount_after_tax` on and off, and a sale discount: the item amounts add up to the grand total before points, verifies **AC-3**
- A sale in another currency with one item sends one push, verifies **AC-3**, **AC-5**
- A paid online order says "Paid", one fulfilled as not yet paid says "not paid yet", and neither counts the delivery fee or names the buyer, verifies **AC-1**, **AC-2**, **AC-11**
- A POS refund, an amended sale, a later payment and a later refund payment, verifies **AC-10**
- A rolled back sale, a queue that is down and a job that fails: the first sends nothing, the other two leave the sale saved, verifies **AC-11**
- The picture address as a guest, as a user who may not read the item, with an outside picture address, an SVG and a broken photo, verifies **AC-7**
- The worker with a picture, a 403, a slow answer, an address on another host, and no `image` support: the text always shows, verifies **AC-6**
- A Manager limited to another location gets no item, rest or total push for a sale, verifies **AC-13**
- A sale paid partly and one paid wholly with points, and a full discount, verifies **AC-3**, **AC-5**
- A real Android phone with Chrome, signed in and signed out, and a real iPhone, verifies **AC-6**

## Build plan

Each step works end to end before the next (Tracer Bullet).

1. The thread, text only: the `items_sold` field, `EVENTS`, the patch that calls `store_default_events`, the `pos_sale_submitted` hook, `send_items_sold` with the texts, amounts, discounts and stock, and the right to open the sale, and the tests for a paid sale, satisfies **AC-1**, **AC-2**, **AC-3**, **AC-4**, **AC-8**, **AC-9**, **AC-11**, **AC-13**
2. Which pushes go out: the limit of 5, the total that counts the rest, the rest push, a sale of one item, partly paid and credit sales, points and full discounts, returns, amended sales and later payments, satisfies **AC-5**, **AC-10**
3. Online orders: the `online_order_fulfilled` hook in `fulfil`, the delivery fee, the paid state and the link, satisfies **AC-1**, **AC-9**, **AC-11**, **AC-13**
4. Pictures: the two copies in `pictures.py`, the cache, `item_picture`, the `image` key in `sending.py` and `fcm.py`, and the worker, with Python and Playwright tests, satisfies **AC-6**, **AC-7**
5. Check that the Settings tab shows the new switch in its place, add the Swahili texts, and add "Items sold notification" to the glossary, satisfies **AC-8**, **AC-12**
6. The Notifications page in `rarebooks-site`, with a new screenshot of the settings tab and a note on which phones show pictures, satisfies **AC-6**, **AC-8**
7. Try it on a real Android phone and a real iPhone, satisfies **AC-6**

## Consequences

**Positive**:
- An owner sees what sold, for how much, at what discount and what is left, without opening /books.
- Large discounts and credit sales show up the moment they happen.
- A manager limited to some locations no longer hears of POS sales at the others.
- A refund no longer sends "Payment received". Reading the code, `pos_sale_paid` has no check for returns today, which goes against spec 0026 AC-5.

**Negative / tradeoffs**:
- iPhone owners get no pictures. Only a native app could change that.
- Existing shops get more notifications right after the update, up to 6 per sale. The switch is the only control.
- A sale of one item names the item but no longer the customer, unless the money taken differs from the item's amount.
- With tax added after the discount, the discount shown is before tax and the amount is with tax, so the two don't always add up to the shelf price.
- A lower price set by a pricing rule, or typed by the cashier, is not a discount here and shows none.
- With an expired sign in, pushes arrive without pictures.
- When an item reaches its reorder level, its Low stock push comes on top of the item push.

**Neutral**:
- One field, one patch, one job per sale, one new address. No new doctype and no new package.
- Google allows 240 messages a minute to one Android device, far above what a till can send.

## Follow-up

- [ ] Payment pushes outside the POS still reach Managers limited to other locations; give them the same check.
- [ ] Consider a setting for the limit of 5, or a lowest amount to notify about, if busy shops turn the switch off.
- [ ] Consider "Items sold" for normal invoices, sent when their stock ships.
