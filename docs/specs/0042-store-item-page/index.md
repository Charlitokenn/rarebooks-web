# 0042. Store item page

**Date**: 2026-12-14
**Status**: Accepted

Amended by: specs [0045](../0045-online-orders-in-books/index.md) (2026-12-25: `books_store_preview` is gone, 0045 AC-20), [0046](../0046-store-ad-pixels/index.md) (2026-12-25: ad pixels, in AC-17), [0047](../0047-store-search-and-sharing/index.md) (2026-12-26: the item's pictures in AC-16, and the facts block in AC-17) and [0048](../0048-store-load-speed/index.md) (2026-12-26: the main picture is a medium copy, in AC-3 and AC-16). The text below already reflects them.

Decision history (context, options and reasoning) lives in [rationale.md](rationale.md).

## Summary

This spec builds the public page for one published item at `/item/<name>` (the address spec 0041's cards already link to). It shows the item's image, name, price, a stock line, a buyer facing description and an Add to cart button, and it follows spec 0041's look. The page is still plain HTML built on the server, plus one small inline script (a short piece of JavaScript inside the page) that saves the cart in the buyer's browser so feature 43 can read it. Stock is checked live for this one item, so the quantity limit is right when the buyer acts, and a stock count shows only when 5 or fewer are left.

**Item name** (corrected 2026-12-24, agreed by the engineer while building): the item's identity and the text buyers see are the Books Item `name` (labelled Item Name, always set and unique). `item_code` is a separate optional field with no uniqueness check, and the store never reads it. Where this spec says "item code", read the Item Name.

## Requirements

**User stories**:
- As a buyer, I want to open an item from the listing or from a link shared on WhatsApp or TikTok and see its picture, price, what it is and whether it is in stock, so I can decide to buy.
- As a buyer, I want to pick a quantity and add it to my cart without making an account, and see that it was added.
- As a buyer, I want to ask the shop about an item on WhatsApp, or share it with someone, in one tap.
- As a buyer following an old link, I want a clear "not available" page with a way back to the store, not an error.
- As a shop owner (Books Manager), I want to write a description meant for buyers, separate from the internal `description` my staff use.

**Acceptance criteria**:
- **AC-1**: Route and state. The store page renderer (spec 0041 `StorePage`) also claims `/item`, `/item/` and `/item/<segment>`. Frappe's `request.path` is already decoded, so an encoded `/` (`%2F`) or `?` (`%3F`) inside an item code would look like a path break. The renderer therefore reads the raw path from `frappe.request.environ["RAW_URI"]` (else `REQUEST_URI`, else `request.path` as a last resort), drops the query string, splits on `/` first, and then decodes each segment exactly once with `urllib.parse.unquote`. A trailing slash is treated as if absent. Bare `/item`, an empty segment and any further segment get the AC-2 not found page. Spec 0041 AC-1 decides the state first: in `default` nothing is claimed (Frappe's own 404), in `closed` every `/item...` path is the spec 0041 AC-4 closed page (HTTP 200), and only in `open` is the item page or the not found page drawn. GET and HEAD are served. The renderer builds its own werkzeug `Response` with `mimetype="text/html"` and the status set by itself (as `pwa/__init__.py` does), so a code like `x.png` or `Spec 2.pdf` is never sent with a type guessed from its dot. Item codes `a/b`, `100%` and `x?y` each round trip.
- **AC-2**: Which item. The page finds the item by exact `name` in the cached catalogue (spec 0041 `get_catalogue()`), so only a listed item (spec 0041 AC-6) has a page. From then on every lookup and display uses the catalogue row's `name`, never the URL text. An item that is not in the catalogue (unpublished, deleted, renamed away, no longer sold, batch or serial tracked, or a code with different letter case) answers HTTP 404 with the store not found page: the staff bar, header and footer, the heading "This item is not available.", a "Back to the store" link to `/`, `<title>` "Not available · <store name>", and `<meta name="robots" content="noindex">`. A just published item shows once the catalogue is cleared after commit (spec 0041 AC-19). Wherever this spec shows the store name, it is `public_settings()["store_name"]`, or Books Print Settings `company_name` when that is empty (the spec 0041 AC-4 rule).
- **AC-3**: Content. The page shows, top to bottom: the back link (AC-11), the image, the item name (`name`), the price line, the stock line (AC-5), the quantity box and Add to cart (AC-6), the Ask on WhatsApp and Share buttons (AC-12, AC-13), the store description (AC-4), then More from this group (AC-14). The image is `store_image_medium` while it is current, else `store_image` (spec 0048 AC-10), or spec 0041's placeholder drawing when it is empty, drawn square with `width` and `height` set, `alt` set to the item name, `fetchpriority="high"` and no `loading="lazy"` (it is the main content, spec 0048 AC-12). The price line is spec 0041 AC-8 exactly (`store_prices()`, `fmt_money` in English, ` / <unit>` unless the unit is `Unit`), except that a price of 0 or less follows AC-10. The `<title>` is `<name> · <store name>`. No cost, account, location, barcode, `description`, price list name or stock quantity (apart from AC-5's low stock line) is in the HTML.
- **AC-4**: Store description. Books Item gets a new field `store_description` (Small Text, label "Store description", permission level 1, so only Books Manager and System Manager write it, and Books Users and Cashiers never see it, as with `show_in_store` in spec 0040 AC-6). The form shows it when `show_in_store` is on, with the help text "Shown to buyers on your online store." The controller refuses more than 2000 characters with "Store description can't be longer than 2000 characters.", checked only when the value changed (`has_value_changed("store_description")`), so a Books User saving an item that holds an older long value is never blocked by a field they can't see. Under the same change check, it refuses a value with an HTML tag in it (`frappe.utils.html_utils.has_html_tags`) with "Store description can't contain HTML tags. Remove any text in angle brackets." (added 2026-12-24 after review, see [rationale.md](rationale.md)). Text such as `A & B`, `Fits < 10 mm and > 5 mm` or `<3 years` is accepted and stored as typed. The page shows it as escaped plain text with line breaks kept (`white-space: pre-line`). When it is empty or only spaces, the section is left out. The internal `description` is never shown to guests.
- **AC-5**: Stock line and limit. On every page view of a tracked item while inventory is on, the server reads live availability for this one item with spec 0041's `available_quantities([item])` (one grouped ledger query, so holds from spec 0044 apply here too). An item with no ledger rows is missing from the result and counts as 0 (`.get(item, Decimal(0))`). The server rounds the value down to a whole number `n` (`int(value.to_integral_value(ROUND_FLOOR))`). For untracked items, or while inventory is off, the query is skipped. Then:
  - (a) an item with `track_item` 0, or any item while Books Accounting Settings `enable_inventory` is 0, shows no stock line and has a limit of 20.
  - (b) a tracked item with `n` of 0 or less shows "Sold out" and no quantity box or Add to cart. This holds even when the listing still says available, and also when the stock is above 0 but below one whole unit.
  - (c) with `n` from 1 to 5, it shows "Only {0} left" and the limit is `n`.
  - (d) with `n` above 5, it shows "In stock" and the limit is 20.
  The limit is the only number put in the HTML (`max` on the quantity box), so a count above 5 never leaves the server. Price and listed state come from the catalogue and may lag up to 60 seconds; stock on this page does not. The limit only guides the buyer: stock can change between the view and Add to cart, so specs 0043 and 0044 check stock on the server again and never trust it.
- **AC-6**: Quantity and Add to cart. When the item can be added (price above 0, not sold out), the page shows a quantity box (`<input type="number" inputmode="numeric" min="1" max="<limit>" step="1">`, starting at 1) between a minus and a plus button, and an "Add to cart" button. Only whole numbers from 1 to the limit are accepted. The script clamps the box on `change` and again when Add to cart is pressed: a value below 1, or anything that is not a whole number, becomes 1, and a value above the limit becomes the limit. Minus stops at 1, plus stops at the limit, and Add to cart uses the clamped value. The buyer always orders in the item's stock `unit`; other units in `uom_conversions` are never offered.
- **AC-7**: Cart storage contract (read by spec 0043). Add to cart writes to `localStorage` key `books_store_cart_v1` the JSON `{"v": 1, "lines": [{"item": "<name>", "qty": <int>}]}`, holding only item codes and whole quantities, never a price, name or image (each `qty` is from 1 to the limit of the page it was added on, never above 20). Adding an item already in the cart adds to its quantity. When the sum would pass this page's limit, the line is set to the limit, or left as it is when it already holds the limit or more (stock may have dropped), and the message says "You have the most you can add." Otherwise it says "Added to cart." Messages appear in a polite live region (one that screen readers read out). A valid line is one whose `item` is a non empty string and whose `qty` is a whole number from 1 to 20; readers (the count here, and spec 0043) ignore any other line, and the next write drops it. The cart holds at most 50 lines, so adding a new item to a cart that already holds 50 or more is refused with "Your cart is full." A value that is missing, not valid JSON, or not `v` 1 counts as an empty cart and is overwritten on the next add. When the browser refuses storage (reading or writing throws), the page says "Your browser blocked the cart." and reveals a separate "Order on WhatsApp" link (a normal element rendered `hidden`, with the AC-8 text and link, not the `<noscript>` one); without `whatsapp_number`, only the sentence shows. Storage is per shop address, so two shops never share a cart.
- **AC-8**: Without JavaScript. The quantity box and Add to cart are rendered with the `hidden` attribute, and the script removes it. A `<noscript>` block shows an "Order on WhatsApp" link instead, to `https://wa.me/<whatsapp_number>?text=` with the encoded text "Hello, I would like to order {0}: {1}" (item name and page link). It is left out when `whatsapp_number` is empty.
- **AC-9**: Cart count. Every store page (home, group, search, policies, item, not found; not the closed page) includes one shared inline script that reads `books_store_cart_v1` and puts the total quantity of all lines in spec 0041's header cart spot, counting valid lines only (AC-7), showing "99+" above 99 and nothing when the cart is empty, unreadable or blocked. It counts again on `pageshow`, so a page brought back by the Back button shows the current count. Without JavaScript nothing shows. Spec 0043 turns the spot into a link to the cart.
- **AC-10**: No price. An item whose price is 0 or less shows spec 0041's "Ask for price" (linked to WhatsApp with "Hello, what is the price of {0}?", or plain text without a number), the stock line, and no quantity box, Add to cart or noscript order link.
- **AC-11**: Back link. Above the image, a link "← {0}" with the item's group name goes to `/group/<group encoded with quote(safe="")>`, where a group literally named `_more` uses `%5Fmore` as in spec 0041 AC-11. An item with no group links "← More items" to `/group/_more`.
- **AC-12**: Ask on WhatsApp. With `whatsapp_number` set, an "Ask about this item" button opens `https://wa.me/<whatsapp_number>?text=` with the encoded text "Hello, I have a question about {0}: {1}" (item name and page link). Without a number the button is left out.
- **AC-13**: Share. A "Share" button, rendered `hidden` and revealed by the script, calls `navigator.share({title, url})` with the item name and the page link when the browser has it. Otherwise it copies the link with `navigator.clipboard.writeText` and says "Link copied." If neither exists, the button stays hidden. A cancelled share does nothing and shows no error.
- **AC-14**: More from this group. Under the description, a section "More from {0}" (or "More items" for an item with no group) shows up to 4 other listed items of the same group from the catalogue, in spec 0041 AC-10 order, as spec 0041 item cards (all `loading="lazy"`). With no other item, the section is left out.
- **AC-15**: Page link. The page link used in AC-7, AC-8 and AC-12 is `public_settings()["store_url"]` with any trailing `/` removed, plus `/item/<name encoded with quote(safe="")>`, or `frappe.utils.get_url()` plus the same path when `store_url` is empty. Share (AC-13) uses `location.href` in the browser.
- **AC-16**: Safety and headers carry over from spec 0041: every database value is HTML escaped and every URL value encoded (spec 0041 AC-18), Guest reads use only the catalogue, `public_settings()` and `frappe.db` reads (spec 0041 AC-20: `store_description`, `store_image`, `store_image_medium` and the four `share_*` fields in one `frappe.db.get_value`, never `get_doc`; spec 0047 AC-9, spec 0048 AC-10), `frappe.local.lang = "en"` (spec 0041 AC-17), `Cache-Control: private, no-cache` and `Vary: Cookie` (spec 0041 AC-19), and the staff bar (spec 0041 AC-15). An item name or store description of `<script>alert(1)</script>` renders as text, including inside the inline script's data (passed through `data-*` attributes, never written into script text). The base CSS carries `[hidden]{display:none!important}`, so no layout rule can show a hidden buy box, Share button or fallback link.
- **AC-17**: Script rules. The store's only JavaScript is the shared inline cart script of AC-7, AC-9 and AC-13: the page is sent with no other running script and no external file (its one `application/ld+json` block is data the browser never runs, spec 0047 AC-16), and the cart part makes no network request on this page. While a pixel is set, the ad part of the script (`ads_script.html`) may add the ad networks' own files after the page has loaded (spec 0046 AC-6, AC-18). The script holds no English text: every message it shows ("Added to cart.", "You have the most you can add.", "Your cart is full.", "Your browser blocked the cart.", "Link copied.") is rendered with `_()` into `data-msg-*` attributes on the buy box and the Share button. The item page sends no PostHog events. With a pixel set it sends a page view, ViewContent and AddToCart to that network (spec 0046 AC-7). This changes spec 0041's "no JavaScript" rule (AC-19) and its no script phone check, on purpose.
- **AC-18**: Address handling. On a temporary `.frappe.cloud` name, `redirect_to_primary` (spec 0038) moves `/item/...` to the primary address (`/item/` added to `REDIRECT_PREFIXES`), so a shared link and the cart always use one address.
- **AC-19**: Phone first. At 375 px wide the page does not scroll sideways, the image fills the width, Add to cart sits inline under the price, More from this group shows two cards per row, and every link and button (minus, plus, Add to cart, Ask, Share, back) is at least 44 by 44 px. The look reuses spec 0041's partials, styles and `brand_color`; Add to cart uses the brand colour with white text.

## Decision

**Chosen option**: Option 1: a server rendered item page in spec 0041's renderer, with live stock for the one item and a small inline script that keeps the cart in `localStorage`.

`/item/<name>` is drawn by the existing `StorePage` from the cached catalogue plus two per request reads (live availability and `store_description`). Add to cart, the cart count and Share are one shared inline script that writes a versioned `localStorage` key that spec 0043 builds on.

**Implementation skills**: `frappe-app-dev` (`frappe/skills`, `.agents/skills/frappe-app-dev/`) · `vue-best-practices` (`vuejs-ai/skills`, `.agents/skills/vue-best-practices/`, for the Item form field only) · `playwright-best-practices` (`currents-dev/playwright-best-practices-skill`, `.agents/skills/playwright-best-practices/`)

## Rationale

Reasoning and options: see [rationale.md](rationale.md).

## Feature design

**Design source**: no new screenshot. Follow spec 0041's look (its partials, inline CSS and brand colour variable), and lay out the item page plainly within it: one column on a phone, with image left and details right from about 768 px.

**Page composition** (top to bottom):
1. Staff bar (spec 0041 AC-15)
2. Header with the cart count (spec 0041 AC-5, AC-14; AC-9 here)
3. Back link to the group (AC-11)
4. Image (AC-3)
5. Name, price line, stock line (AC-3, AC-5, AC-10)
6. Quantity minus, box, plus; Add to cart; the live message; noscript order link (AC-6 to AC-8)
7. Ask about this item, Share (AC-12, AC-13)
8. Store description (AC-4)
9. More from this group (AC-14)
10. Footer (spec 0041 AC-12)

The not found page (AC-2) is items 1, 2 and 10 around the heading and the Back to the store link.

**Component inventory** (Jinja partials in `frappe_books/templates/store/`):
- New: `item.html` (the page), `not_found.html`, `buy_box.html` (quantity, Add to cart, message, noscript), `cart_script.html` (the one inline script, included by `base.html` on every page except `closed.html`).
- Reused from spec 0041: `base.html`, `staff_bar.html`, `header.html` (its cart spot gains `<span data-cart-count hidden>`), `item_card.html`, `footer.html`, the placeholder drawing.

**Data model sketch**:

| Entity | Change | Fields read | Relationships |
|---|---|---|---|
| Books Item | **+ `store_description`**: Small Text, optional, `permlevel` 1, `depends_on: show_in_store`, description "Shown to buyers on your online store.", at most 2000 characters and no HTML tags (controller checks) | `name`, `item_group`, `unit`, `store_image`, `track_item`, `store_description` | N:1 Books Item Group (optional), N:1 Books Uom |
| Catalogue (spec 0041, Redis, 60 s) | none | listed state, `price`, `unit`, `item_group`, `store_image`, `track_item`, `sold_out` (for the More from cards) | built from Books Item |
| Books Stock Ledger Entry | none, read only | `SUM(quantity)` for one `item` (indexed column) through `available_quantities()` | N:1 Books Item |
| Books Accounting Settings | none | `enable_inventory` | single |
| Browser `localStorage` (per shop origin) | **new key `books_store_cart_v1`** | `{"v": 1, "lines": [{"item": str, "qty": int}]}`, `qty` from 1 to the page limit and never above 20, at most 50 lines | item codes refer to Books Item by `name` |

One migration: the new field (a DocType JSON change applied by `bench migrate`). `store_description` is not added to the catalogue, so its edits need no cache clearing. No data patch: the field starts empty.

**State transitions**: none stored. The page is drawn per request: store state from spec 0041 AC-1, then item found or not found (AC-2), then the AC-5 stock case (untracked, sold out, low, in stock) and the AC-10 price case decide which parts show.

**API surface** (a server rendered page plus a browser storage contract; no JSON method is added):

| Route / function | Method | Key inputs | Key outputs | Auth | Key errors |
|---|---|---|---|---|---|
| `/item/<name>` | GET, HEAD | `name` (raw URI segment, decoded once, exact match) | the item page (open), closed page (closed); not claimed in default | Guest | 404 store not found page for an unlisted or missing item or extra path segments |
| `frappe_books.store.renderer.StorePage` | `page_renderer` | request path | `can_render()` now also true for `/item/...` outside `default` | internal | none |
| `frappe_books.store.pages.item_page(item)` | Python only | item code | the page context: catalogue row, `store_description`, `stock_line`, `limit`, `can_add`, `more` (up to 4 rows), `page_url` | internal | returns None for not found |
| `frappe_books.store.pages.item_limit(row, n, inventory_on)` | Python only, pure | catalogue row, whole available `n` (int or None when not read), inventory switch | `(stock_line, limit)` per AC-5 (`limit` 0 means sold out) | internal | none |
| `frappe_books.request_path.raw_segments()`, `decoded(segment)` | Python only | raw request URI (AC-1) | the still encoded path segments; one segment decoded once | internal | none |
| `frappe_books.store.catalogue.available_quantities([item])` | Python only (spec 0041) | one item code | `{item: Decimal}` | internal | none |
| `books_store_cart_v1` | `localStorage` | written by the item page script | read by every store page (count) and by spec 0043 | buyer's browser | bad JSON or blocked storage handled per AC-7 |
| Books Item `validate` | save | `store_description` | refuses more than 2000 characters, or an HTML tag | permlevel 1 as today | 417 ValidationError |

Constants in `frappe_books/store/pages.py`: `LOW_STOCK_LINE = 5`, `MAX_LINE_QTY = 20`, `MORE_FROM_COUNT = 4`. The script's `MAX_CART_LINES = 50`.

**Value sourcing**:

| Action | Value produced / displayed | Source |
|---|---|---|
| Any `/item/` request | State | spec 0041 `root_state()` |
| Any `/item/` request | Item code from the address | `frappe.request.environ` `RAW_URI` (else `REQUEST_URI`, else `request.path`), split on `/`, each segment unquoted once (AC-1) |
| Item lookup | Listed or not | the catalogue row keyed by exact `name` (`get_catalogue()`); its `name` is used from then on |
| Title, not found page | Store name | `public_settings()["store_name"]`, else Books Print Settings `company_name` |
| Script messages | Text | `_()` in Jinja, into `data-msg-*` attributes |
| Page | Name, group, unit, image | catalogue row (`name`, `item_group`, `unit`, `store_image`) |
| Page | Price, price text | catalogue `price` (from `store_prices()`), formatted per spec 0041 AC-8 |
| Page | Store description | `frappe.db.get_value("Books Item", item, "store_description")` per request |
| Stock line, limit | `n` | `available_quantities([item]).get(item, Decimal(0))` rounded down with `ROUND_FLOOR`, per request, only for tracked items with inventory on |
| Stock line, limit | Whether stock counts | catalogue `track_item` and Books Accounting Settings `enable_inventory` (`frappe.db.get_single_value`) |
| Stock line, limit | Thresholds | `LOW_STOCK_LINE` 5, `MAX_LINE_QTY` 20 |
| Quantity box | `max` | the limit from `item_limit()` |
| Add to cart | Line written | `data-item` (item code) and `data-max` (limit) on the buy box, the typed quantity |
| Add to cart | Existing cart | `localStorage["books_store_cart_v1"]` |
| Cart count | Total quantity | sum of `qty` in that key, in the browser |
| Back link | Group path | catalogue `item_group`, `quote(safe="")`, `_more` rule from spec 0041 AC-11 |
| More from this group | Up to 4 cards | catalogue rows with the same `item_group` (or none), this item excluded, in spec 0041 AC-10 order |
| Ask, noscript order | WhatsApp number | `public_settings()["whatsapp_number"]` (digits only, spec 0041 AC-18 check) |
| Ask, order links | Page link | `public_settings()["store_url"]` without a trailing `/`, or `frappe.utils.get_url()`, plus the encoded `/item/` path (AC-15) |
| Share | URL, title | `location.href`, the item name from `data-name` |
| Response headers | `Cache-Control`, `Vary` | fixed by spec 0041 AC-19 |

**Key invariants**:
- An item page exists only for a row in the catalogue, so it never shows what the listing wouldn't.
- The only number about stock in the HTML is the limit, and it reveals a count only when 5 or fewer are left.
- Browser storage holds item codes and quantities only. Prices are never trusted from the browser; specs 0043 and 0044 read them from the server again.
- Availability is computed only in `available_quantities()`, so holds from spec 0044 reach this page with no change here.
- No value from the database is ever placed in script text; the script reads `data-*` attributes.
- The item code always comes from the raw request URI decoded once per segment, and is then replaced by the catalogue's own `name`.

**Security model**: The route is public (Guest) and read only. Reads bypass permissions on purpose, so the explicit reads are the boundary: the catalogue row (spec 0041 AC-7 fields), `public_settings()`, `store_description` and `enable_inventory` by `frappe.db`, and one stock sum. `store_description` is level 1, so only Managers and System Managers decide what buyers read, and the internal `description` stays private. The cart lives only in the buyer's browser and holds no personal data. No new whitelisted method, so no new way to write. No rate limit of its own (as in spec 0041); the one extra query per view is an indexed grouped sum for one item. No compliance scope.

**Configuration required**: none new. The page shows once the shop has opened its store (spec 0041 AC-1).

**Critical test scenarios**:
- Happy path: store open, a tracked item with 12 in stock and a store description; `/item/<code>` shows name, price with unit, "In stock", `max="20"`, the escaped description and up to 4 group cards; Add to cart with 3 writes `{"v":1,"lines":[{"item":"<code>","qty":3}]}` and the header count shows 3 on the home page; verifies **AC-1**, **AC-3**, **AC-4**, **AC-5**, **AC-6**, **AC-7**, **AC-9**, **AC-14**
- Low and sold out: 3 in stock shows "Only 3 left" and `max="3"`; adding 2 and then 2 again stops at 3 with "You have the most you can add."; 0.5 in stock shows Sold out with no Add to cart while the catalogue still says available; inventory off shows no stock line and `max="20"`; verifies **AC-5**, **AC-7**
- Not found: unpublished, deleted, Purchases only (via `db_set`), a batch tracked item, wrong letter case, `/item`, `/item/` and `/item/x/y` all answer 404 with the store not found page, its title and noindex; in `closed` `/item/x` gives the 200 closed page; in `default` Frappe's 404; verifies **AC-1**, **AC-2**
- Odd codes: published items coded `a/b`, `100%`, `x?y` and `x.png` open by their encoded links with `Content-Type: text/html`; a tracked item with no ledger rows shows Sold out without an error; verifies **AC-1**, **AC-5**
- Leak: the HTML never holds `description`, a cost, a location, a price list name or a stock count above 5; `<script>` in the item code and store description renders as text; verifies **AC-3**, **AC-5**, **AC-16**
- Permission: a Books User can't see `store_description` and a value they send is not stored; 2001 characters are refused for a Manager, and so is `Pack of 3 <br> & more`, while `Fits < 10 mm and > 5 mm` is stored as typed; verifies **AC-4**
- Storage edge: corrupt JSON in the key counts as empty and is replaced; a line with `qty` "3" or 0 is ignored by the count; a 51st line is refused; a line already at 7 on a page whose limit is now 3 stays 7 with the "most you can add" message; blocked storage reveals the WhatsApp fallback link with JavaScript on; the count updates after Back; verifies **AC-7**, **AC-9**
- Permission and length: a Books User saving an item whose `store_description` was set over 2000 characters, or with a tag in it, with `db_set` is not blocked; verifies **AC-4**
- No price and no JavaScript: a price 0 item shows Ask for price and no buy box; with JavaScript off the buy box is hidden and Order on WhatsApp shows; verifies **AC-8**, **AC-10**
- Links: back link for a grouped item, for no group, and for a group named `_more`; Ask about this item text holds the page link; Share copies the link where `navigator.share` is missing; verifies **AC-11**, **AC-12**, **AC-13**, **AC-15**
- Script and phone: Playwright at 375 px: no sideways scroll, tap targets at least 44 px, exactly one inline `<script>` and no external script or network call from it; `/item/` on a temporary `.frappe.cloud` name redirects; verifies **AC-17**, **AC-18**, **AC-19**

## Build plan

Tracer Bullet: one item's page works end to end (route, data, Add to cart into storage) before the page is thickened. Spec 0041's build task 1 (the renderer and `root_state`) and task 2 (the catalogue) come first.

1. [x] **Thin thread**: the renderer claims `/item...` with raw URI segment decoding and its own `text/html` response; `item_page()` finds the catalogue row or returns the store not found page; a bare page with name, price line, live stock line and limit (`item_limit()`, pure and unit tested), the hidden buy box, and the shared inline cart script writing `books_store_cart_v1` and filling the header count; Python tests for routing, odd codes, states, not found and the AC-5 cases, and one Playwright test that adds to the cart; satisfies **AC-1**, **AC-2**, **AC-5**, **AC-6** (the add path; clamping is finished in task 4), **AC-7**, **AC-9**, **AC-17**
2. [x] **Store description**: add `store_description` (permlevel 1, `depends_on`, help text) to Books Item, the 2000 character check, the field in the /books Item form, and the escaped section on the page; tests including a Books User's dropped value; satisfies **AC-4**, **AC-16**
3. [x] **The rest of the page**: image, back link, no price case, Ask about this item, Share, noscript order link, More from this group, title and page link; add `/item/` to `REDIRECT_PREFIXES`; escaping tests; satisfies **AC-3**, **AC-8**, **AC-10**, **AC-11**, **AC-12**, **AC-13**, **AC-14**, **AC-15**, **AC-16**, **AC-18**
4. [x] **Look and phone**: style the page in spec 0041's look, the `[hidden]` rule, the two column layout from 768 px, the 44 px targets, the clamping and minus/plus behaviour; update spec 0041's no script phone check to "exactly the one inline cart script"; Playwright at desktop and 375 px including storage edges, JavaScript off and Back; satisfies **AC-6**, **AC-7**, **AC-16**, **AC-17**, **AC-19**

## Consequences

**Positive**:
- Buyers get a page that loads in one answer and works on cheap phones, with stock that's right when they act.
- The cart contract (`books_store_cart_v1`) exists before the cart page, so feature 43 only reads and edits it, and the item page is testable end to end now.
- The low stock line gives buyers a real nudge while keeping larger counts private.
- Buyer facing text is separate from staff notes and is written only by Managers.

**Negative / tradeoffs**:
- The store now carries JavaScript (one small inline script on every page), which ends spec 0041's script free rule; the page still works without it, but Add to cart needs it.
- One live stock query per item view, not cached; a flood of views on one item hits the database (indexed, one item).
- The listing can say available while the item page says sold out, for up to 60 seconds.
- A count of 5 or fewer is visible to anyone, competitors included.
- Only one image and only the stock unit: shops that sell by the box or want a gallery must wait.
- Shops must write a second description for buyers; published items start with none.
- A cart in `localStorage` is lost if the buyer clears site data and isn't shared across their devices.

**Neutral**:
- One migration (`store_description`).
- Renamed items break old `/item/` links (404), as renamed groups do in spec 0041.
- `store_description` is not cached, so editing it shows on the next view.

## Follow-up

- [x] Amend spec 0041 to match this one (done 2026-12-24, after both were built):
  - AC-19 and its phone check: allow exactly the shared inline cart script (AC-17 here) and add the `[hidden]` CSS rule.
  - AC-14: the cart spot holds `data-cart-count` (AC-9 here) instead of nothing.
  - AC-9: `available_quantities()` also runs per request on the item page, for one item.
  - AC-7 and the "quantities never leave the server" invariant: except the item page's low stock line (5 or fewer).
  - AC-4 and AC-5 route lists, the renderer's `can_render()`: add `/item`.
  - AC-11: take group path segments from the raw request URI, decoded once per segment, as AC-1 here does (its `a/b?c` test needs it), and build its responses as `text/html` explicitly.
- [ ] If a Content Security Policy is ever added in front of sites, give the inline cart script a nonce (Frappe sets none today).
- [ ] Spec 0043 reads and edits `books_store_cart_v1` as defined in AC-7 (codes and whole quantities only), checks prices and stock on the server again, drops lines for items no longer listed, and turns the header spot into a cart link.
- [ ] Spec 0044 subtracts holds in `available_quantities()`, which this page already uses per view.
- [x] Spec 0046 adds ViewContent on this page and AddToCart on the Add to cart click, inside the same script rule.
- [x] Spec 0047 uses `store_description` (falling back to `store_tagline`) for the item's meta description and Open Graph text, and adds Product structured data with price and availability.
- [ ] Spec 0048 sizes the main image for phones (today the full public copy, up to 5 MB).
- [ ] Scope candidates, not part of 42: more than one image per item; ordering in other units from `uom_conversions`; decimal quantities for units that are not whole.
- [ ] Feature 49 docs: explain the Store description field and that the internal description stays private.
- [ ] /sync: add the item page and the cart storage key to `frappe_books/AGENTS.md` once built.
