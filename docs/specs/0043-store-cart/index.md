# 0043. Store cart

**Date**: 2026-12-14
**Status**: Accepted

Amended by: specs [0044](../0044-store-checkout/index.md) (2026-12-24: the checkout requests in AC-19, and how holds count) and [0045](../0045-online-orders-in-books/index.md) (2026-12-25: `books_store_preview` is gone, 0045 AC-20, and an online order's invoice skips pricing rules, 0045 AC-10). The text below already reflects them.

Decision history (context, options and reasoning) lives in [rationale.md](rationale.md).

## Summary

This spec builds the buyer's cart at `/cart`. The cart itself stays in the buyer's browser, as spec 0042 set up. The page is a plain shell drawn on the server, and its small script sends the cart lines to one guest method. That method checks every price, stock level and tax live and sends back the cart already drawn as HTML (escaped on the server). The buyer chooses delivery or a pickup point on the cart, sees the subtotal, delivery fee, tax and total, can change quantities or remove lines, and is told plainly when a price changed, a quantity was lowered, or an item can't be ordered. Checkout (spec 0044) uses the same totals function, so the total the buyer sees is the total they are asked to pay.

**Item name** (corrected 2026-12-24, agreed by the engineer while building): the item's identity and the text buyers see are the Books Item `name` (labelled Item Name, always set and unique). `item_code` is a separate optional field with no uniqueness check, and the store never reads it. Where this spec says "item code", read the Item Name.

## Requirements

**User stories**:
- As a buyer, I want to see everything I added, with today's price, and change quantities or remove items, so I know what I am about to order.
- As a buyer, I want to choose delivery or a pickup point and see the fee, the tax and the total before checkout, so the total is never a surprise.
- As a buyer, I want to be told when a price changed since I added the item, when there is less stock than I asked for, or when an item can't be ordered, and never be charged for something I didn't see.
- As a buyer who comes back tomorrow, I want my cart still there.
- As a buyer with an empty cart, I want a quick way back to the store.
- As a shop owner, I want the cart to refuse nothing silently and send no data about buyers anywhere.

**Acceptance criteria**:
- **AC-1**: Route and state. The store page renderer (spec 0041 `StorePage`) also claims `/cart` and `/cart/`. Spec 0041 AC-1 decides the state first. In `default` nothing is claimed (Frappe's own 404). In `closed`, `/cart` is the spec 0041 AC-4 closed page (HTTP 200). In `open`, the cart page is drawn. `/cart/<anything>` answers the spec 0042 AC-2 store not found page (404). GET and HEAD are served. The renderer builds its own werkzeug `Response` with `mimetype="text/html"` (as spec 0042 AC-1 does). The page carries `<meta name="robots" content="noindex">`, the `<title>` "Cart · <store name>" (store name rule of spec 0042 AC-2), the spec 0041 AC-19 headers, `frappe.local.lang = "en"`, and the staff bar. On a temporary `.frappe.cloud` name, `redirect_to_primary` (spec 0038) moves `/cart` and `/cart/...` to the primary address (`/cart` added to `REDIRECT_PATHS`, `/cart/` to `REDIRECT_PREFIXES`), so the cart storage is always read on one address.
- **AC-2**: Page shell. The server draws the staff bar, the header, the heading "Your cart", a notices area, an empty cart region (`data-cart`, not itself a live region), one status line that is a polite live region (the only one), a hidden "Loading your cart…" line, the empty state of AC-13 (rendered `hidden`), the fallback blocks of AC-14 to AC-16, and the footer. Every message the script shows comes from `_()` in Jinja, put in `data-msg-*` attributes (the spec 0042 AC-17 rule). The shell carries no CSRF token: the quote call is always made as Guest (AC-3), so Frappe's CSRF check (which only applies to a session that holds a token) never refuses it, even for signed in staff.
- **AC-3**: The quote call. On load, the script reads the three browser keys (data model below). With no valid line it shows the empty state and makes no request. Otherwise it sends `fetch("/api/method/frappe_books.store.cart.quote", {method: "POST", credentials: "omit", headers: {"Content-Type": "application/json"}, body: JSON.stringify({lines, fulfil, seen})})` (Frappe reads a JSON body only when the request says it is JSON) and reads the answer from the `message` field Frappe wraps it in. It puts `message.html` into the cart region, appends `message.notices` to the notices area (they stay for the whole page view, AC-5, AC-6, AC-8, AC-10), and sets the header count (spec 0042 AC-9) from `message.count`. Write back: the script removes from `books_store_cart_v1` only the items listed in `message.dropped` (AC-5), writes `message.fulfil` (a null removes the key, AC-6), writes `message.seen` once per page view (AC-10), and writes a key only when its value changed. Quantities are never written back by the server (AC-8). An answer is thrown away when any of the three keys changed after its request was sent (a newer tap or another tab), and a fresh quote follows. While a quote is pending, the cart region has `aria-busy="true"` and Checkout is disabled. After the HTML is swapped in, focus returns to the same control on the same line (by `data-item`). The request times out after 10 seconds. The script quotes again on `pageshow` (Back button), on a `storage` event for any of the three keys (another tab changed them), after a fulfilment choice (AC-6), and 400 ms after the last quantity change or Remove (AC-11). Removing the last line shows the empty state with no request.
- **AC-4**: Live checks. `quote` calls `frappe_books.store.cart.build_cart(lines, fulfil)`, which checks every line again, live, never from the 60 second catalogue; spec 0044 calls the same function, so cart and checkout share every rule below. It checks listed state (the four spec 0041 AC-6 conditions, read with one `frappe.get_all` on Books Item for the line codes; MariaDB compares names without regard to letter case, so each returned `name` is then compared to the requested string exactly in Python, and a line matches only when they are equal). The key's `item` is the Books Item `name` (the unique Item Name), and `store_prices` and `available_quantities` are keyed by it. It reads prices with `store_prices(items)` (spec 0041), and stock with `available_quantities(items, location)` (AC-7). It reads the inventory switch (Books Accounting Settings `enable_inventory`) and each item's `track_item`. Every number the cart shows comes from this call.
- **AC-5**: Items no longer listed. A line whose item is not listed (unpublished, deleted, renamed, no longer sold, batch or serial tracked, or a code that differs in letter case) is listed in the answer's `dropped`, which the script removes from the key. The answer's `notices` carry "{0} is no longer available and was removed from your cart." once for each such item, and the notice stays for that page view.
- **AC-6**: Delivery or pickup. Under the lines, a fieldset "How do you want to get your order?" offers radio choices. "Delivery" appears when `offer_delivery` is on, with the fee from `delivery_fee` formatted as in spec 0041 AC-8, or "Free delivery" when it is 0. Then, only when `offer_pickup` is on, one choice per enabled pickup point, "Pickup at {label}", with its address and opening hours (from `public_settings()["pickup_points"]`, in row order). When the saved `books_store_fulfil_v1` choice is no longer offered (delivery turned off, pickup turned off, or the point disabled or removed), it is dropped and the notices carry "Your earlier choice is no longer offered. Choose delivery or pickup again." This notice shows even when the next rule then picks the one remaining choice. When exactly one choice exists, it is picked and returned in `fulfil` for the buyer (spec 0040 AC-23). Otherwise the saved choice is used. When there is none, nothing is preselected: the cart shows "Choose delivery or pickup." and Checkout stays disabled, and the answer's `fulfil` is null (the script removes the key). When no choice exists at all (a store that is open cannot be in this state, spec 0040 AC-3, but a direct database edit can), the fieldset is left out, the cart shows "This store isn't taking orders right now." and Checkout stays disabled. Choosing a radio saves `{"v":1,"mode":...,"point":...}` and quotes again.
- **AC-7**: Stock for the choice. For a tracked item while inventory is on, the whole available amount `n` is `available_quantities(items, location)` for the item, first rounded to 6 decimal places and then rounded down to a whole number (`ROUND_FLOOR`; 0 when the item has no ledger rows), so a float sum like 4.9999999 counts as 5. Before a choice is made, and for delivery, `location` is None, so the total across all locations is used (the spec 0040 AC-17 listing rule). For pickup, it is the chosen point's `location`. The limit follows spec 0042 AC-5 exactly, so no count above 5 ever leaves the server: `n` of 0 or less is sold out (AC-9), `n` from 1 to 5 gives a limit of `n` and the line "Only {0} left" ("Only {0} left at {1}" for pickup), and `n` above 5 gives a limit of 20 and no stock line. An untracked item, or any item while inventory is off, has a limit of 20. `available_quantities` gains the optional `location` argument (a `location` filter on Books Stock Ledger Entry, an indexed column); holds from spec 0044 are subtracted inside it for both forms.
- **AC-8**: Too many. Two cases, and neither puts a count above 5 in the page.
  - (a) `n` from 1 to 5 and `qty` above `n`: the line is lowered to `n` for this answer only. The quantity box, the amount and the totals use `n`, and the notices carry "Only {0} left, so we lowered your quantity of {1} to {0}."
  - (b) `n` above 5 and `qty` above `n` (possible only when `n` is below 20): the quantity is kept, the line is marked "There isn't enough stock for this quantity. Try fewer." and is treated as not orderable (AC-9) until the buyer lowers it. No number is shown.
  In both cases the key keeps the buyer's own quantity, so trying a pickup point with less stock and going back never shrinks the cart. Checkout applies the same rules through `build_cart`. When the buyer edits the quantity, the new value is saved as usual.
- **AC-9**: Lines that can't be ordered. A listed line that is sold out for the choice (`n` of 0 or less), whose price is 0 or less, or that is in AC-8 case (b), stays in the cart with its quantity unchanged. It is shown greyed with "Sold out", "Not available at {0}" (pickup), or "Ask for price" (linked to WhatsApp as in spec 0041 AC-8), and has no amount. It is left out of the subtotal, tax, total and checkout. When any line is left out, the totals carry the note "Items that can't be ordered are left out of your total." Remove works on it as on any line. Its quantity box, when it has one, has a `max` of at least the quantity it shows, so a buyer who only passes through the box, or presses plus, never has their quantity cut down and saved.
- **AC-10**: Price changes. Add to cart on the item page also records the price it showed in `books_store_seen_v1` (a 0042 amendment, see Follow-up), overwriting any earlier value for that item on purpose: the buyer has just seen that price on the item page. `quote` compares each orderable line's live price with the `seen` value for its item, both as Decimals. When they differ, the line shows "Price changed from {0} to {1}." (both formatted) and the notices carry the same text. A missing or invalid seen value shows no mark; a valid one is a string matching `^\d{1,12}(\.\d{1,4})?$` and above 0, so `NaN`, `Infinity` and negatives are ignored, and so is 0, which stands for "Ask for price" and is never a price the buyer saw. A line that can't be ordered (AC-9) shows no mark, so its change is told later: on the first cart view where the line can be ordered again. The answer's `seen` holds, for lines still in the cart and nothing else, a string price: the live price (rounded with `accounting/money.py` in the site currency) for an orderable line; for a line that can't be ordered, the valid `seen` value the browser sent, or the live price when it sent none. A line with neither (no seen value and no price above 0) is left out. Within one page view the script keeps sending the `seen` it read at page load, so later quotes (a choice, a quantity change) keep the mark, and it saves the answer's `seen` once. The mark is therefore gone on the next visit (one visit later when the line only became orderable during this view, because `seen` was saved before that). A change after the cart view is caught at checkout: spec 0044 shows its own total from `build_cart` before the order is placed and refuses an order whose total changed after that page was drawn (see Follow-up).
- **AC-11**: Line editing. Each line shows the image (`store_image` or the spec 0041 placeholder, `loading="lazy"` after the first two), the item name linked to `/item/<code encoded with quote(safe="")>`, the unit price line (spec 0041 AC-8 format), a minus, a quantity box (`type="number" inputmode="numeric" min="1" max="<limit>" step="1"`), a plus, a Remove button, and the line amount. Quantities follow spec 0042 AC-6 clamping (whole numbers from 1 to the limit; minus stops at 1, plus at the limit). A change is written to `books_store_cart_v1` at once, and quoted 400 ms after the last change. Remove deletes the line from the key and says "Removed {0}." in the live region. Lines keep the order of the key. A sold out line has no quantity box, only Remove.
- **AC-12**: Totals. `frappe_books.store.totals.store_totals(priced_lines, fulfil)` works out the money for the lines `build_cart` priced, and checkout (spec 0044) reaches it through the same `build_cart`. Every `rounded()` call passes the site currency (`public_settings()["currency"]`), since `accounting/money.py` otherwise rounds to the company currency. For each orderable line: `amount = rounded(price × qty)`. `tax = Σ rounded(amount × rate / 100)` over the Books Tax Detail rows of the item's `tax`, or of its item group's `tax` when the item has none (the `accounting/invoice.py` rule: no discounts, tax added on top). For delivery with a fee above 0, and only when at least one line is orderable, the fee is one more amount, taxed by `delivery_fee_item`'s tax (or its group's) the same way. With no orderable line, no fee and no fee tax are counted. It returns `subtotal` (sum of line amounts), `delivery_fee`, `tax` (sum of all line and fee taxes), and `total = subtotal + delivery_fee + tax`, all Decimals. The cart shows Subtotal, then "Delivery" with the fee, "Free" or "Pickup, free", then "Tax" only when above 0, then Total. Before a choice, the delivery row reads "Choose delivery or pickup" and the last row is "Total before delivery" (subtotal plus line tax). No tax name, rate or account is shown.
- **AC-13**: Empty cart. With no valid line (an empty, missing or unreadable key, or every line removed by AC-5 or by the buyer), the cart shows "Your cart is empty." and a "Back to the store" link to `/`. It shows no totals, no fulfilment choice and no Checkout. Below the totals of a non empty cart there is always a "Continue shopping" link to `/`.
- **AC-14**: Checkout button. "Checkout" is a link to `/checkout` (built by spec 0044; until then that path gives the store not found page). It is active only when the answer's `can_checkout` is true (at least one orderable line and a valid choice) and no quote is pending. Otherwise it is drawn as a disabled button, with the reason under it ("Choose delivery or pickup.", "Nothing in your cart can be ordered right now."). Spec 0044 reads the three keys and calls `store_totals` again.
- **AC-15**: Without JavaScript. A `<noscript>` block says "Turn on JavaScript to see your cart." with the shop's WhatsApp link (`https://wa.me/<whatsapp_number>`, left out without a number) and "Back to the store".
- **AC-16**: Blocked storage and load errors. When reading or writing storage throws, or the browser has no `localStorage` at all (some browsers inside other apps give `null`), the cart says "Your browser blocked the cart." and reveals a hidden "Order on WhatsApp" link to the shop with the text "Hello, I would like to order." (left out without a number). When the quote call fails (timeout, network error, any non 2xx answer other than 429, or an answer whose `message` is not the expected object), the cart says "We couldn't load prices. Check your connection." with a "Try again" button. It lists the stored lines as "{qty} × {item}" (written with `textContent`), shows no prices or totals, disables Checkout, and reveals the "Order on WhatsApp" link with the text "Hello, I would like to order:" followed by one "{qty} × {item}" line each, URL encoded. HTTP 429 shows its own text, "Too many tries. Wait a minute and try again.", in the status line, keeps the last good answer on screen and disables Checkout until a later quote succeeds. An answer with `state` `closed` makes the script reload the page, so the buyer sees the closed page.
- **AC-17**: Header cart link. Spec 0041's empty header spot becomes, on every open store page, a link to `/cart` with a cart icon (inline SVG), the accessible name "Cart", and spec 0042's `data-cart-count` badge inside it. The link is always shown, works without JavaScript, and is at least 44 by 44 px. The closed page has no cart link.
- **AC-18**: The quote method's contract. `quote(lines: list, fulfil: dict | None = None, seen: dict | None = None) -> dict` is `@frappe.whitelist(allow_guest=True, methods=["POST"])` with type annotations, `@frappe.read_only()`, and `@rate_limit(limit=300, seconds=60)` (per IP; many buyers on one mobile carrier share an IP, and the client side 400 ms delay keeps one buyer far below it). It only reads and writes nothing. In `default` it raises `frappe.DoesNotExistError`. In `closed` it returns `{"state": "closed"}`. In `open` it returns `{"state": "open", "html", "notices", "dropped", "fulfil", "seen", "count", "can_checkout"}` (Frappe sends it as `{"message": {...}}`): `notices` is a list of already escaped HTML strings, `dropped` a list of item codes, and `count` the sum of the kept lines' quantities. Input rules: an argument of the wrong type (a `lines` that isn't a list, a `fulfil` or `seen` that is neither an object nor null) is refused with 417 by Frappe's own type check, before `quote` runs. Only what is inside a rightly typed argument is forgiven, as follows. More than 50 entries in `lines` is refused with "Your cart has too many lines." (417). A line is kept only when it is an object whose `item` is a non empty string of at most 140 characters and whose `qty` is an integer (not a boolean) from 1 to 20 (spec 0042 AC-7). Any other line is ignored, as spec 0042's own readers ignore it, and stays out of `count`. Two lines for the same item are merged, summed and capped at 20. A `fulfil` object that isn't `{"v":1,"mode":"delivery"|"pickup","point":<string or null>}` naming an offered choice counts as no choice. `seen` entries that fail the AC-10 pattern are ignored.
- **AC-19**: Script rules (amends spec 0042 AC-17). The store keeps one shared inline script. On `/cart` only, it may make one kind of request, the AC-3 POST to `quote` on the same address. On `/checkout` only, the checkout part included in it may make the POSTs to `review` and `place_order` (spec 0044 AC-23). The cart part of the script runs only when the page holds the `data-cart` region; it still ships on every store page inside the one shared script, a few kilobytes of inline code. It loads no other file, sends no analytics, and holds no English text and no money formatting (all from the server). The answer's `html` is the only markup put in with `innerHTML`, and every other text the script writes uses `textContent`. No database value is ever written into script text.
- **AC-20**: Safety. Frappe's Jinja environment does not escape by default, so every store partial (the cart shell, the fragment, its lines, totals and notices, and spec 0041's and 0042's partials) wraps its body in `{% autoescape true %}`; an item name or pickup label of `<script>alert(1)</script>` then renders as text in both the `/cart` page and `quote`'s `html` and `notices`. Codes in links are URL encoded (spec 0041 AC-18). Guest reads use only `frappe.get_all`, `frappe.db` and `public_settings()`, never `frappe.get_doc` or `frappe.get_cached_doc` (spec 0041 AC-20), so `store_totals` reads Books Tax Detail rows with `frappe.get_all("Books Tax Detail", filters={"parent": ["in", taxes]}, parent_doctype="Books Tax", fields=["parent", "rate"], order_by="idx")` rather than `invoice._tax_details`. Nothing private leaves the server: no cost, location name, price list name, fee item, tax account or rate, or stock count above 5.
- **AC-21**: Phone first. At 375 px wide the cart does not scroll sideways, each line stacks (image and name, then quantity and amount), the totals and Checkout sit below the lines, and every link, button and radio (minus, plus, Remove, choices, Checkout, Try again) is at least 44 by 44 px. The look reuses spec 0041's partials, styles and `brand_color`, and Checkout uses the brand colour with white text.
- **AC-22**: No tracking. The cart sends no PostHog or pixel event (spec 0046 adds InitiateCheckout) and stores no personal data: the three keys hold item codes, quantities, prices and the chosen option only.

## Decision

**Chosen option**: Option 1: a server drawn `/cart` shell whose script sends the browser's cart to one rate limited guest method, which checks everything live and answers with the cart already drawn as escaped HTML plus the corrected keys.

The cart stays in `localStorage` (spec 0042's key, plus `books_store_seen_v1` and `books_store_fulfil_v1`). `frappe_books.store.cart.quote` renders the cart fragment with Jinja from live listed state, prices, stock for the chosen option and `store_totals`, and the shared inline script swaps it in, keeps the notices for the page view, and saves only what the server dropped or decided (dropped lines, the choice, the seen prices).

**Implementation skills**: `frappe-app-dev` (`frappe/skills`, `.agents/skills/frappe-app-dev/`) · `playwright-best-practices` (`currents-dev/playwright-best-practices-skill`, `.agents/skills/playwright-best-practices/`)

## Rationale

Reasoning and options: see [rationale.md](rationale.md).

## Feature design

**Design source**: no new screenshot. Follow spec 0041's look (its partials, inline CSS and brand colour variable) and spec 0042's buy box controls for the quantity. One column at every width, with the totals box beside the lines from about 768 px.

**Page composition** (top to bottom):
1. Staff bar (spec 0041 AC-15)
2. Header with the cart link and count (AC-17)
3. Heading "Your cart"
4. Messages: removed items, changed choice (AC-5, AC-6)
5. Lines: image, name, unit price, stock or change marks, quantity, Remove, amount (AC-7 to AC-11)
6. Delivery or pickup choices (AC-6)
7. Totals, the left out note, Checkout with its reason, Continue shopping (AC-9, AC-12, AC-14)
8. Footer (spec 0041 AC-12)

The empty state (AC-13), the noscript block (AC-15) and the fallbacks (AC-16) replace 4 to 7.

**Component inventory** (Jinja partials in `frappe_books/templates/store/`):
- New: `cart.html` (the shell page), `cart_fragment.html` (lines, choices and totals, rendered by `quote`), `cart_line.html`, `cart_totals.html`, a cart icon SVG.
- Changed: `header.html` (the spot becomes the AC-17 link), `cart_script.html` (spec 0042, gains the cart page logic and the seen price write on Add), `buy_box.html` (spec 0042, gains `data-price`).
- Reused: `base.html`, `staff_bar.html`, `footer.html`, `not_found.html`, `closed.html`, the placeholder drawing.

**Data model sketch** (no DocType change, no migration; signed off by the engineer):

| Store | Kind | Shape | Written by | Read by |
|---|---|---|---|---|
| `books_store_cart_v1` | `localStorage`, unchanged (spec 0042 AC-7) | `{"v":1,"lines":[{"item":str,"qty":int}]}`, at most 50 lines, qty 1 to 20 | item page (add); cart (quantity change, Remove, AC-5 drop); AC-8 lowering is never saved | count script, cart, checkout |
| `books_store_seen_v1` | `localStorage`, new | `{"v":1,"prices":{"<name>":"<decimal string>"}}`, only items in the cart | item page on Add (the shown catalogue price); cart from the `quote` answer | cart |
| `books_store_fulfil_v1` | `localStorage`, new | `{"v":1,"mode":"delivery"\|"pickup","point":"<pickup point row name>"\|null}` | cart | cart, checkout (spec 0044) |
| `available_quantities(items, location=None)` | Python, changed (spec 0041) | `{item: Decimal}`, all locations, or one location when given | n/a | catalogue, item page, cart, checkout |
| `build_cart(lines, fulfil)` | Python, new, `frappe_books/store/cart.py`, shared with 0044 | priced lines (item, name, unit, image, `qty` used, `price`, stock line, limit, `orderable` and why not), `dropped`, the resolved choice, `notices` data, and the `store_totals` result | n/a | `quote`, checkout |
| `store_totals(priced_lines, fulfil)` | Python, new, `frappe_books/store/totals.py` | per line `amount`, `tax`; `subtotal`, `delivery_fee`, `tax`, `total` (Decimals) | n/a | `build_cart` |

Relationships: `item` is a Books Item `name`; `point` is a Books Store Pickup Point row `name` (its `key` in `public_settings()`), whose private `location` links a Books Location. A key that is missing, not valid JSON, or not `v` 1 counts as empty and is replaced on the next write. Each key lives per shop address, so two shops never share them.

**State transitions**: none stored. Each quote decides per line: removed (not listed) → lowered (above limit) → orderable or not orderable (sold out for the choice, or no price). The choice is none → delivery or a point, and back to none when it stops being offered.

**API surface**:

| Route / function | Method | Key inputs | Key outputs | Auth | Key errors |
|---|---|---|---|---|---|
| `/cart` | GET, HEAD | none | the shell (open), closed page (closed); not claimed in default | Guest | 404 store not found for `/cart/<x>` |
| `frappe_books.store.cart.quote` | POST (`/api/method/...`, JSON body) | `lines: list` (req, ≤50), `fulfil: dict` (opt), `seen: dict` (opt) | `{"message": {state, html, notices, dropped, fulfil, seen, count, can_checkout}}` | Guest (`credentials: "omit"`, so never a CSRF check); `@frappe.read_only()`; 300 a minute per IP | 417 more than 50 lines or an argument of the wrong type; 404 in `default`; 429 rate limit |
| `frappe_books.store.cart.build_cart(lines, fulfil)` | Python only | cleaned lines, the choice | the priced cart (data model above) | internal; spec 0044 calls it too | none |
| `frappe_books.store.totals.store_totals(priced_lines, fulfil)` | Python only | priced lines, the choice | the AC-12 amounts | internal, called by `build_cart` | none |
| `frappe_books.store.catalogue.available_quantities(items, location=None)` | Python only (spec 0041, changed) | item codes, optional Books Location | `{item: Decimal}` | internal | none |
| `frappe_books.store.renderer.StorePage` | `page_renderer` | path | `can_render()` also true for `/cart` and `/cart/...` outside `default` | internal | none |

Constants in `frappe_books/store/cart.py`: `MAX_CART_LINES = 50`, `MAX_LINE_QTY = 20` (imported from `pages.py`), `LOW_STOCK_LINE = 5` (imported), `QUOTE_CALLS_PER_MINUTE = 300`, `SEEN_PRICE_PATTERN = r"^\d{1,12}(\.\d{1,4})?$"`. In the script: a 400 ms quote delay and a 10 second timeout.

**Value sourcing**:

| Action | Value produced / displayed | Source |
|---|---|---|
| `/cart` request | State | spec 0041 `root_state()` |
| Shell | Store name, WhatsApp number | `public_settings()`; name falls back to Books Print Settings `company_name` |
| Shell | Messages | `_()` in Jinja into `data-msg-*` |
| Quote | Lines in | `books_store_cart_v1` in the browser, cleaned by AC-18 rules |
| Quote | Listed or not | `frappe.get_all("Books Item")` on the line codes with the four spec 0041 AC-6 conditions |
| Quote | Name, unit, image, group | the same Books Item read (`name`, `unit`, `store_image`, `item_group`) |
| Quote | Unit price | `store_prices(items)` (spec 0040 AC-16 rule, live) |
| Quote | Inventory on, tracked | Books Accounting Settings `enable_inventory` (`frappe.db.get_single_value`), Books Item `track_item` |
| Quote | Choices offered | `public_settings()` `offer_delivery`, `delivery_fee`, `offer_pickup`, `pickup_points` |
| Quote | Pickup location | Books Store Pickup Point `location` for the chosen enabled row (`frappe.get_all`, parent Books Store Settings), never sent out |
| Quote | Available `n` | `available_quantities(items, location)` rounded down; `location` None before a choice and for delivery |
| Quote | Limit | `min(n, MAX_LINE_QTY)`, or `MAX_LINE_QTY` when untracked or inventory off |
| Quote | Price changed | `seen` from `books_store_seen_v1` against the live price, both Decimals |
| Quote | Seen out | the live price of each line in the cart, `accounting/money.py` rounding, as a string |
| Totals | Line amount, line tax | `rounded(price × qty)`; Books Tax Detail `rate` rows of Books Item `tax`, else Books Item Group `tax` |
| Totals | Delivery fee, fee tax | `public_settings()["delivery_fee"]`; the tax of `delivery_fee_item` (`frappe.db.get_single_value`), else its group's |
| Totals | Currency, money text | `public_settings()["currency"]`, `fmt_money` in English (spec 0041 AC-8) |
| Quote | `count` | sum of `qty` over the returned lines |
| Quote | `can_checkout` | at least one orderable line and a valid choice |
| Quote | `dropped`, `notices` | `build_cart`: unlisted codes; AC-5, AC-6, AC-8 and AC-10 texts from `_()`, rendered escaped |
| Item page Add | Seen price | `data-price` on the buy box: the catalogue `price` as a string (spec 0042 amendment) |
| Fallback | WhatsApp text | stored lines from the key, the `data-msg-*` wording, `whatsapp_number` |
| Rate limit | Caller key | Frappe `rate_limit` default (the request IP) |

**Key invariants**:
- Every price, stock limit and total the cart shows comes from one live `quote` call, never from the browser or the 60 second catalogue.
- The total shown is `build_cart` (and so `store_totals`) of the orderable lines and the choice, and spec 0044 charges through the same `build_cart`.
- The server never writes a quantity into the key; it only shows a lowered one (AC-8), with a message. Only the buyer changes quantities.
- No stock count above 5 appears anywhere in the cart page or the `quote` answer.
- A line is removed by the server only when its item is no longer listed, and the buyer is told.
- Only `quote` answers contain prices; `books_store_cart_v1` still holds codes and quantities only.
- Availability is computed only in `available_quantities()`, now also per location, so holds apply to every caller.
- No database value goes into script text, and only the server escaped fragment is inserted as markup.

**Security model**: `/cart` and `quote` are public (Guest) and only read. Reads bypass permissions on purpose, so the explicit reads are the boundary: listed state, price, unit, image and group of the line items; `public_settings()`; the chosen point's location, the fee item's tax and tax rates, which are used and never returned. The method is rate limited to 300 calls a minute per IP (the IP comes from Frappe's `request_ip`, which trusts the first `X-Forwarded-For` value, so the limit slows casual abuse but is not a hard wall), accepts at most 50 lines, runs read only, and costs a few indexed queries for those lines. The script calls it without cookies (`credentials: "omit"`), so every call is a Guest call with the same answer for staff and buyers, and no CSRF token is needed or exposed. No new write path, no personal data, no compliance scope.

**Configuration required**: none new. The cart shows once the shop has opened its store (spec 0041 AC-1).

**Critical test scenarios**:
- Happy path: store open with delivery (fee 5,000, fee item taxed 18%) and two pickup points; a cart of 2 tracked items (one taxed 18%) shows lines, "Choose delivery or pickup", "Total before delivery" and a disabled Checkout; picking Delivery shows the fee, Tax and Total equal to `store_totals`, and Checkout becomes a link; reload keeps it all; verifies **AC-1**, **AC-2**, **AC-3**, **AC-6**, **AC-12**, **AC-14**
- Stock per point: an item with 4 at point A's location and 0 at B's: "Only 4 left at A" under A, "Not available at B" under B, left out of the total under B, with the note; 7 in the cart under A shows 4 with the message, the key still holds 7, and switching to Delivery with 10 in stock shows 7 again; with 8 in stock overall, 10 in the cart under Delivery shows "There isn't enough stock for this quantity. Try fewer.", no number, left out of the total; verifies **AC-7**, **AC-8**, **AC-9**
- Price change: add at 10,000, change the price list row to 12,000; the cart shows "Price changed from TSh 10,000 to TSh 12,000" and the new total, and the next visit shows no mark; verifies **AC-10**
- Not listed: unpublish one item and delete another; both are removed from the key with one message each; a case mismatched code is removed; verifies **AC-5**
- Stale choice: save pickup at B, disable B; the choice clears with its message and Checkout is disabled; with only delivery left, delivery is picked automatically; verifies **AC-6**
- Empty and fallbacks: empty or corrupt key shows the empty state with no request; JavaScript off shows the noscript text; blocked storage shows its message and link; a 500 from `quote` shows Try again, the stored lines as text, no total and the WhatsApp order link; 429 shows its message and keeps the last answer; a 404 or 417 is the load error; verifies **AC-13**, **AC-15**, **AC-16**
- Method contract: 51 lines gets 417; bad lines (`qty` true, 25 or "3", a line that is a string, a point that is a list) are ignored without a 500; duplicates merge and cap at 20; the answer arrives as `{"message": ...}` and a request without `Content-Type: application/json` is not what the script sends; `default` gets 404; `closed` gets `{"state":"closed"}` and the page reloads to the closed page; the 301st call in a minute gets 429; a signed in Books Manager browsing the store gets a cart, because the call carries no cookies; verifies **AC-1**, **AC-2**, **AC-18**
- Leak and escaping: an item and pickup label of `<script>` render as text; the answer holds no location name, price list, fee item, tax account or rate, or a count above 5; no `get_doc` call as Guest (patched to fail in the test); verifies **AC-20**
- Script and header: Playwright at 375 px: no sideways scroll, 44 px targets, one inline script, the only request is the POST to `quote`, the header cart link works with JavaScript off; Remove says "Removed {0}." and two tabs stay in step through the `storage` event; verifies **AC-11**, **AC-17**, **AC-19**, **AC-21**, **AC-22**

## Build plan

Tracer Bullet: one stored line travels from the item page to a priced cart before the cart is thickened. Spec 0041 tasks 1 and 2 and spec 0042 task 1 come first.

1. [x] **Thin thread**: the renderer claims `/cart` (states, the `/cart/<x>` not found, `text/html`, noindex, title, `REDIRECT_PATHS`); `{% autoescape true %}` in every store partial; the shell with `data-msg-*`; `quote` and `build_cart` with the AC-18 contract, rate limit, `read_only`, live listed check with the exact name compare, prices and a bare fragment of lines and subtotal; the cart script part that reads the key, POSTs JSON without cookies, reads `message`, inserts `html`, removes `dropped` and sets the count; the header cart link; Python tests for the contract and states and one Playwright test from Add to cart to a priced cart; satisfies **AC-1**, **AC-2**, **AC-3**, **AC-4**, **AC-5**, **AC-17**, **AC-18**, **AC-19**, **AC-20**
2. [x] **Totals**: `store/totals.py` `store_totals` with line tax (item, else group), fee and fee tax, using `frappe.get_all` reads only; the totals partial with Subtotal, Delivery, Tax and Total; unit tests against `accounting/invoice.py` for the same inputs (the cart total equals a draft invoice's grand total); satisfies **AC-12**, **AC-20**
3. [x] **Delivery or pickup**: `available_quantities(items, location=None)`; the choice fieldset, the automatic single choice, the stale choice reset, `books_store_fulfil_v1`, per point stock lines; tests for the per location sums and the choices; satisfies **AC-6**, **AC-7**
4. [x] **Line rules**: drop unlisted lines with messages, lower quantities, keep and grey lines that can't be ordered with their marks and the note, `can_checkout`, the Checkout link or disabled button with its reason, the empty state and Continue shopping; satisfies **AC-5**, **AC-8**, **AC-9**, **AC-13**, **AC-14**
5. [x] **Price changes**: amend spec 0042's buy box (`data-price`) and Add to cart to write `books_store_seen_v1`; compare and return `seen`; keep the page load `seen` for every quote in the view, and validate it; satisfies **AC-10**
6. [x] **Editing and fallbacks**: quantity box, minus, plus, Remove, the 400 ms delay, newest answer wins, `pageshow` and `storage` events; the noscript block, blocked storage, timeout, 5xx, 429 and closed handling with the WhatsApp fallback text; satisfies **AC-11**, **AC-15**, **AC-16**, **AC-22**
7. [x] **Look and phone**: style to spec 0041's look, the layout from 768 px, 44 px targets; Playwright at desktop and 375 px covering the scenarios above, including the request count and escaping checks; satisfies **AC-19**, **AC-20**, **AC-21**

## Consequences

**Positive**:
- Every number on the cart is checked live, so a buyer never sees an old price, a quantity that isn't there, or an item that was taken off the store.
- One totals function for cart and checkout means the total the buyer agrees to is the total they are charged, tax and delivery included.
- HTML is still built and escaped only on the server; the script just swaps it in, so there is no second place that formats money or text.
- The cart survives reloads, Back and other tabs with no account and no server side state.
- Buyers get clear words for every change instead of a silent correction.

**Negative / tradeoffs**:
- The store now has a guest JSON method that skips the catalogue cache; a flood of calls costs a few queries each, limited only by the per IP rate limit, and buyers behind one carrier IP share that limit.
- The cart needs JavaScript and a network round trip to show anything; on a slow phone every quantity change waits for the server.
- Stock "for delivery" is the total across all locations, so a delivery can promise stock that is not at `delivery_location`; spec 0044 holds it at `delivery_location` and counts it against the total (its AC-9, AC-11), and spec 0045 lets staff pick another location to ship from, or move the stock first (its AC-9, AC-12).
- A price change between the item page (60 second catalogue) and the live cart can show a change mark that was only the cache catching up.
- The cart spec reaches into three earlier specs (0041 `available_quantities`, 0042 script and buy box, 0042 AC-17 script rule), which all must be built in step.
- The mark for a changed price shows once; a buyer who misses it relies on the visible total and checkout's guard.
- A guest who sends several quantities can work out an exact stock count from 6 to 19, for each pickup point too, because AC-8 case (b) marks a line at the point where the quantity passes the stock. No such count is ever printed. This is accepted: telling a buyer early that a quantity is too many is worth more than hiding a number that a patient rival could also learn at checkout.
- The cart does not apply pricing rules, while a sales invoice does when `enable_pricing_rule` is on. Spec 0045 settles this: the invoice of an online order keeps the agreed prices and skips the rules (its AC-10), so shop promotions made with pricing rules don't reach online buyers.

**Neutral**:
- No DocType change and no migration.
- Two new browser keys, both versioned like spec 0042's.
- The cart code ships inside the one shared inline script on every store page, a few kilobytes that run only on `/cart`.
- `store_totals` duplicates the invoice tax rule rather than calling `accounting/invoice.py`, because that module reads with `get_cached_doc`; a test keeps the two in step.

## Follow-up

- [ ] Amend spec 0042 together with this one (both are Proposed and unbuilt): the buy box carries `data-price` (the catalogue price string) and Add to cart writes it to `books_store_seen_v1` for that item; AC-17's "no network request" allows the `/cart` POST to `quote` only (AC-19 here); the header count lives inside the AC-17 cart link.
- [ ] Amend spec 0041: AC-14's empty cart spot becomes the AC-17 link; `available_quantities(items, location=None)` gains the location argument; the routes and `can_render()` add `/cart`; AC-19's "no JavaScript" note is already changed by spec 0042. AC-18's "Jinja autoescape on" must be made real with `{% autoescape true %}` in every store partial, since Frappe's Jinja environment does not escape by default (this also fixes spec 0042's partials).
- [x] Spec 0044 calls `build_cart` with the same lines and choice, shows its own total on the checkout page, refuses an order whose total changed after that page was drawn (showing the new total), reads `books_store_fulfil_v1`, subtracts holds inside `available_quantities` for both forms, and decides how a delivery hold is counted when stock sits outside `delivery_location`.
- [x] Spec 0045 posts tax per item the way `store_totals` worked it out, so the sale matches the cart.
- [x] Specs 0044 and 0045 settle pricing rules before an order can become an invoice (settled: the invoice skips the rules, spec 0045 AC-10). `BooksSalesInvoice.set_prices` calls `pricing.price`, which can change rates, add discounts or add free items that the cart never showed. Either the store's invoice keeps the order's agreed prices and skips the rules (recommended: the buyer has already agreed to a total), or `build_cart` applies the rules too. Test it with a rule turned on.
- [ ] Spec 0046 adds InitiateCheckout on the Checkout click, inside the AC-19 script rule.
- [ ] Spec 0048 sizes cart images (the full public copy today).
- [ ] Glossary: no new words; "Store cart" already covers this. Use "pickup point", never "branch".
- [ ] Feature 49 docs: how prices, stock and delivery show in the cart, and that the cart lives in the buyer's browser.
- [ ] /sync: add `store/cart.py`, `store/totals.py`, the cart templates and the three browser keys to `frappe_books/AGENTS.md` once built.
