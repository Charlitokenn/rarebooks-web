# 0041. Store home and item listing

**Date**: 2026-12-14
**Status**: Accepted

Amended by: spec [0042](../0042-store-item-page/index.md) (2026-12-24: the `/item/` route, the one inline cart script, the cart count in the header, live stock and the low stock line on the item page, and names read from the raw path), and spec [0045](../0045-online-orders-in-books/index.md) (2026-12-25: `books_store_preview` is gone, and the shop's own switch decides when the store shows, 0045 AC-20), and spec [0046](../0046-store-ad-pixels/index.md) (2026-12-25: ad pixels on some pages, and the privacy page they need), and spec [0047](../0047-store-search-and-sharing/index.md) (2026-12-26: tags for search engines and shared links, and the store's own `/sitemap.xml` and `/robots.txt`, in AC-4, AC-16, AC-18, AC-19 and AC-20), and spec [0048](../0048-store-load-speed/index.md) (2026-12-26: small card pictures, and which one loads first, in AC-7 and AC-19). The text below already reflects them.

Decision history (context, options and reasoning) lives in [rationale.md](rationale.md).

## Summary

This spec makes the shop's root address (`https://<subdomain>.rarebooks.cc/`, or the site URL on a self hosted site) show the shop's online store to anyone, with no account, while `/books`, sign in and the API work as today. The pages are plain HTML built on the server (no app download in the browser), so they open fast on cheap phones and can later be shared and found. Home shows the shop's header and banner, each item group with up to 8 items and a "See all" link, a search box and a footer; group and search pages page through 24 items at a time. The store shows once the shop has turned it on for the first time.

**Item name** (corrected 2026-12-24, agreed by the engineer while building): the item's identity and the text buyers see are the Books Item `name` (labelled Item Name, always set and unique). `item_code` is a separate optional field with no uniqueness check, and the store never reads it. Where this spec says "item code", read the Item Name.

## Requirements

**User stories**:
- As a buyer, I want to open the shop's address on my phone and see what it sells, with prices and what is sold out, so I can decide to buy.
- As a buyer, I want to browse one group or search by name when the shop has many items.
- As a buyer, I want the shop's contact, WhatsApp and policies in reach, so I trust the shop and can ask a question.
- As a shop owner, I want a shared store link to show a plain "closed" page while my store is off, never a login form.
- As a shop owner who never opened a store, I want my site's root to behave exactly as it does today.
- As staff, I want to check the store as buyers see it, with a quick way back to /books.

**Acceptance criteria**:
- **AC-1**: Root state. Every store route resolves one state, computed by `frappe_books.store.pages.root_state()`, in this order: `default` when Books Store Settings `store_ever_opened` is 0 (`store_opened()`, read with `frappe.db.get_single_value`, since it is not a public key); `open` when `store_is_open()` (spec 0040 AC-4) is true; otherwise `closed`. A site whose store single was never saved is `default`, never an error.
- **AC-2**: In state `default` the store does not claim any path: the store page renderer's `can_render()` returns false, so `/`, `/group/...`, `/item/...`, `/search` and `/policies/...` get exactly the answer Frappe gives today (for `/`, Frappe's own home page; for the others, its own 404). A test written before the change records today's answers for `/` (status and `Location`) for a Guest and a signed in Books Manager on the test site, and must still pass after.
- **AC-3**: `store_ever_opened` is a new hidden, read only Check on Books Store Settings, default 0. The controller sets it to 1 in `validate` on any save where `store_enabled` is 1, and never clears it (turning the store off, a client sending 0, or a lock leaves it 1). No data patch: no site has a saved store before this ships.
- **AC-4**: In state `closed`, `/` and every other store route (`/group/...`, `/item/...`, `/search`, `/policies/...`) answer HTTP 200 with the same plain closed page: the store name (or Books Print Settings `company_name` when `store_name` is empty), the logo when set, the line "This store is closed right now." and the WhatsApp contact when `whatsapp_number` is set. The page carries `<meta name="robots" content="noindex">` and the shop's own link preview, never an item's (spec 0047 AC-7). `/sitemap.xml` answers 404 and `/robots.txt` still answers with its text (spec 0047 AC-4). A store turned off and a store on a locked site show identical pages; nothing tells a buyer the shop is locked or owes a payment.
- **AC-5**: In state `open`, `/` shows the store home to everyone, guests and signed in users alike (a Books Manager at `/` sees the store, not /books): a header with the logo, `store_name` and `store_tagline` in `brand_color`; the `banner` under the header when set; a search box; one section per item group that has at least one listed item, ordered by group name with `casefold()`, each showing the first 8 items in AC-10 order and, when the group has more than 8, a "See all" link to its group page; then a final "More items" section for listed items with no `item_group`, with its own "See all" (`/group/_more`) past 8; then the footer (AC-12). With no listed item at all, home shows "No items yet." between header and footer.
- **AC-6**: A **listed item** is a Books Item with `show_in_store` 1, `item_usage` Sales or Both, `has_batch` 0 and `has_serial_number` 0. The store checks all four again on read, so an item that slipped through (an old row, a direct database edit) never shows. Nothing else about an item reaches a guest except what AC-7 names.
- **AC-7**: Each item card shows: the item's image (the small copy `store_image_small` while it is current, else `store_image`; spec 0040 AC-9, spec 0048 AC-10) or a built in placeholder drawing (an inline SVG of a simple box outline in a light grey) when empty, at a fixed square ratio with `width` and `height` attributes, `alt` set to the item name, and `loading="lazy"` on every card except the first row. On home without a banner, and on group and search pages, the first card with a picture has `fetchpriority="high"` instead, and is never lazy (spec 0048 AC-12); the item name (`name`); the price line; and a "Sold out" mark when sold out. The card links to `/item/<name encoded with quote(safe="")>` (the page spec 0042 builds). No cost, account, location, stock quantity, description, barcode or unpublished item is in the HTML. The one exception for stock is the item page, which shows a count only when 5 or fewer are left (spec 0042 AC-5).
- **AC-8**: Price line. The price is `store_prices()` (the spec 0040 AC-16 rule, for one stock unit) formatted with Frappe's `fmt_money` using the site currency from `public_settings()` and the site's number format, in English (for example `TSh 12,000`), followed by ` / <unit>` when the item's `unit` is set and is not `Unit` (the default unit from `setup.py`). A price of 0 or less shows "Ask for price" instead, linked to `https://wa.me/<whatsapp_number>?text=` with the encoded text "Hello, what is the price of <item>?"; without a WhatsApp number it shows "Ask for price" as plain text.
- **AC-9**: Sold out. An item with `track_item` 1 is sold out when `available_quantities()` gives 0 or less (stock summed over every location from Books Stock Ledger Entry `quantity`, compared as a Decimal); services and untracked items are never sold out. With inventory off (Books Accounting Settings `enable_inventory` 0) nothing is sold out. No quantity is shown on these pages. For the listing, `available_quantities()` runs only when the catalogue is built (AC-19); the item page also runs it on each view, for its one item (spec 0042 AC-5). Feature 44 subtracts held quantities inside it, so availability is computed only there.
- **AC-10**: Order. Inside a group, on group pages and in search results, items are sorted in Python by `name.casefold()`, with sold out items after all available ones (each part in that order).
- **AC-11**: Group and search pages. `/group/<group name>` (the name encoded with `quote(safe="")`) lists that group's listed items, 24 per page. `/group/_more` lists the items with no group; a real group literally named `_more` is reached only by its encoded name and is never confused with it (the `_more` path is matched before group names, and such a group's links use `%5Fmore`). `/search?q=<text>` trims `q`; with 2 to 60 characters it lists listed items whose `name.casefold()` contains `q.casefold()`, 24 per page; a missing or shorter `q` shows "Type at least 2 letters to search." and no items; longer than 60 is cut to 60. `page` must be ASCII digits only (`1` to the last page; `?page=1` is accepted); anything else, `0`, or a page past the last answers 404, except page 1 of an empty result, which answers 200 ("No items match {0}." on search, with `q` escaped before it is put in). Previous and Next are plain links that keep `q` and work without JavaScript. A group that has no listed item, or does not exist, answers 404. A trailing slash (`/group/x/`) is treated as without one. Path segments come from the raw request address, split on `/` and then decoded once each (`frappe_books/request_path.py`, spec 0042 AC-1), so a group named `a/b?c` works. The renderer builds its own response as `text/html`, so a dot in a name never changes the type.
- **AC-12**: Footer: the shop's `phone` (a `tel:` link with spaces removed), `email` (a `mailto:` link), `contact_address` (line breaks kept with CSS `white-space: pre-line`), WhatsApp (a `wa.me` link), and the Instagram, TikTok and Facebook links, each shown only when set; then links to the policy pages that have text. External links open with `rel="noopener"`.
- **AC-13**: Policy pages. `/policies/delivery`, `/policies/returns` and `/policies/privacy` show `delivery_policy`, `return_policy` and `privacy_policy` as escaped text with line breaks kept (`white-space: pre-line`, spec 0040 AC-18), under the store header. A policy with no text answers 404, and the footer leaves its link out, except the privacy page while a pixel is set: it then always exists and ends with the ad notice (spec 0046 AC-13, AC-14). Any other `/policies/...` path answers 404.
- **AC-14**: Header extras. A WhatsApp button (in the header, opening `https://wa.me/<whatsapp_number>`) shows when `whatsapp_number` is set. The header has a cart spot at the right, holding the cart icon and a `data-cart-count` number. It is hidden until the cart script (AC-19) finds something in the cart (spec 0042 AC-9). Spec 0043 turns it into a link.
- **AC-15**: Staff bar. When the request's session user is not Guest and `frappe_books.permissions.has_app_permission()` is true (Books User, Manager or Cashier, or System Manager), a thin bar above the header says "You are viewing your online store" with an "Open Books" link to `/books`. Guests and signed in users without Books access (for example a Website User) never see it.
- **AC-16**: Address handling. On a hosted site's temporary `.frappe.cloud` name, `redirect_to_primary` (spec 0038) also moves `/search`, `/sitemap.xml` and `/robots.txt` (added to `REDIRECT_PATHS`; the two files whether or not a store was opened, spec 0047 AC-4) and `/group/...`, `/item/...` (spec 0042 AC-18), `/policies/...` (added to `REDIRECT_PREFIXES`) to the primary address, as it already does for `/`.
- **AC-17**: Store pages are English only: the renderer sets `frappe.local.lang = "en"` before rendering, whatever the site, user or `Accept-Language` says; the document is `<html lang="en">`; every string is still wrapped in `_()`. A Swahili store is deferred (scope Deferred list).
- **AC-18**: Every value from the database or from `q` is HTML escaped (Jinja autoescape on, no `|safe` on data, with one exception: the facts block for search engines, which only `sharing.json_ld()` makes and escapes, spec 0047 AC-17), and every value in a URL is URL encoded. An item, group or store name of `<script>alert(1)</script>` renders as text. Because a direct database write skips spec 0040's checks, the page checks again when it draws: `brand_color` must match `^#[0-9a-f]{6}$` or the default `#1f2937` is used (it is the only value placed in the inline CSS); link values are used only when they start with `https://` (social, images are site relative `/files/...` paths), and phone and WhatsApp values only keep digits and a leading plus.
- **AC-19**: Speed and caching. The pages are a standalone `templates/store/base.html` that does not extend `templates/web.html`, so no Frappe website script, style, boot data, CSRF token, or Website Settings head HTML or analytics appears; their only JavaScript is the one shared inline cart script of spec 0042 (its AC-17 holds the rules), on every page but the closed one, which has none. A page search engines may keep also holds one `application/ld+json` block, which is data the browser never runs (spec 0047 AC-16). While a pixel is set, that script may add the ad networks' own files after the page has loaded (spec 0046 AC-4, AC-6). Their CSS is inline and carries `[hidden]{display:none!important}`. Every store answer sends `Cache-Control: private, no-cache` and `Vary: Cookie`. The catalogue (every listed item with group, price, unit, image, `track_item` and sold out state, already sorted) is built once and kept in Redis for 60 seconds under the site scoped key `books_store:catalogue_2` (its number goes up when the rows change shape, spec 0048; JSON, Decimals as strings). A cache miss takes a short Redis lock so only one request rebuilds; others wait up to 2 seconds, then build without caching. `clear_catalogue()` runs after commit (`frappe.db.after_commit`) when Books Store Settings is saved, when a Books Item whose `show_in_store`, `item_group`, `rate`, `unit`, `store_image`, `track_item`, `item_usage`, `has_batch` or `has_serial_number` changed is saved, when a Books Item is deleted or renamed, when a Books Item Group is renamed or deleted, and when the small copies of an item change (spec 0048). Stock moves, price list rows and the inventory switch may lag up to 60 seconds.
- **AC-20**: Reads as Guest never go through permission checks or the location permission hooks (spec 0029): the catalogue uses `frappe.get_all` with an explicit field list and `frappe.db` reads, and settings come only from `public_settings()` plus the single `store_ever_opened` value. The item page adds two reads for its one item, live stock, and one of `store_description` with its pictures (spec 0042 AC-16). A Guest request never calls `frappe.get_doc` or `frappe.get_list`.
- **AC-21**: A locked site still serves state `closed` pages: a test locks the site for real (so `lock_request` puts the request in read only mode) and gets the closed page at `/` with no write error. The pages send no PostHog or other analytics script. The only exception is the TikTok and Meta pixels a shop sets itself, and never on the closed, search, policy or order pages (spec 0046 AC-4). `/search` answers send `Referrer-Policy: origin`, so the next page's pixel can't read what the buyer typed.
- **AC-22**: Phone first. At 375 px wide no page scrolls sideways, cards show two per row, and every link and button is at least 44 by 44 px. The look is designed by /develop (see *Design source*), with `brand_color` as the accent; text on the brand colour is white (spec 0040 AC-10 guarantees the contrast).

## Decision

**Chosen option**: Option 1: Frappe pages rendered on the server, served by a store page renderer that claims `/` and the store paths only while the store is not in state `default`.

The store is a Frappe page renderer (`page_renderer` hook, the same pattern as `pwa/__init__.py`) that renders complete HTML from Jinja partials and a 60 second cached catalogue, with no Frappe website assets and no client app; when `root_state()` is `default` it steps aside, so Frappe serves `/` exactly as before.

**Implementation skills**: `frappe-app-dev` (`frappe/skills`, `.agents/skills/frappe-app-dev/`) · `playwright-best-practices` (`currents-dev/playwright-best-practices-skill`, `.agents/skills/playwright-best-practices/`)

## Rationale

Reasoning and options: see [rationale.md](rationale.md).

## Feature design

**Design source**: no screenshots. On 2026-12-24 the engineer chose to have /develop design the look, within AC-22: plain, phone first, with `brand_color` as the accent. Pictures of the built pages are in [design/](design/).

**Page composition** (top to bottom):
1. Staff bar (AC-15, signed in Books users only)
2. Header: logo, store name, tagline, WhatsApp button, cart spot (AC-5, AC-14)
3. Banner (when set)
4. Search box (a plain GET form to `/search`)
5. Group sections, ordered by name, 8 cards each with See all; then More items (AC-5)
6. Footer: contact, social, policy links (AC-12)

Group and search pages reuse 1, 2, 4 and 6 with a heading, a 24 card grid and Previous / Next. Policy pages reuse 1, 2 and 6. The closed page is its own minimal page (AC-4). `<title>` is the store name, with the group name, "Search" or the policy name before it on those pages.

**Component inventory** (Jinja partials in `frappe_books/templates/store/`, all new): `base.html` (standalone document shell, inline CSS, brand colour as a CSS variable), `staff_bar.html`, `header.html`, `item_card.html` (image or placeholder SVG, name, price line, Sold out), `grid.html`, `pager.html`, `footer.html`, `closed.html`.

**Data model sketch**:

| Entity | Change | Fields read | Relationships |
|---|---|---|---|
| Books Store Settings (single, spec 0040) | **+ `store_ever_opened`**: Check, hidden, read only, default 0 (AC-3) | `store_enabled`, `store_ever_opened`, and everything `public_settings()` returns | none |
| Books Item | none | `name`, `item_group`, `unit`, `rate`, `track_item`, `item_usage`, `has_batch`, `has_serial_number`, `show_in_store`, `store_image` | N:1 Books Item Group (optional), N:1 Books Uom |
| Books Item Group (flat, not a tree) | none | `name` | 1:N Books Item |
| Books Stock Ledger Entry | none, read only | `item`, `SUM(quantity)` | N:1 Books Item |
| Books Price List rows | none, read by `store_prices` | rate for (store `price_list`, item) | per spec 0040 AC-16 |

One migration: the new field (a DocType JSON change, applied by `bench migrate`). No new DocType.

**State transitions** (root state, AC-1; computed per request, never stored):

```
default ──(store saved on once)──▶ open ◀──(turned on / lock lifts)──▶ closed
                                                      ──(turned off / site locked)──▶
```

`default` is never reached again after that, since `store_ever_opened` never goes back to 0.

**API surface** (server rendered pages; no JSON method is added):

| Route | Method | Key inputs | Key outputs | Auth | Key errors |
|---|---|---|---|---|---|
| `/` | GET, HEAD | none | store home (open), closed page (closed); not claimed in default | Guest | none |
| `/group/<name>` | GET, HEAD | `name` (path, URL decoded; `_more` = no group), `page` (ASCII digits, opt, default 1) | 24 cards, pager | Guest | 404 unknown or empty group, bad or past last page |
| `/item/<name>` | GET, HEAD | see spec 0042 | the item page | Guest | 404 not a listed item |
| `/search` | GET, HEAD | `q` (str, opt), `page` (opt) | matching cards or a hint | Guest | 404 bad or past last page |
| `/policies/<kind>` | GET, HEAD | `kind` in `delivery`, `returns`, `privacy` | escaped policy text | Guest | 404 other kind or empty policy (privacy exists while a pixel is set, spec 0046) |
| `frappe_books.store.renderer.StorePage` | `page_renderer` | the request path | `can_render()`: path is a store path and `root_state()` is not `default`; `render()`: the page with the AC-19 headers | internal | none |
| `frappe_books.store.pages.root_state()` | Python only | none | `"default"`, `"open"`, `"closed"` | internal | none |
| `frappe_books.store.catalogue.get_catalogue()` | Python only | none | sorted list of listed items as dicts (AC-6, AC-7 fields only) plus `sold_out`, `price` and `track_item` (used by the item page, never shown) | internal, cached 60 s | none |
| `frappe_books.store.catalogue.available_quantities(items)` | Python only | item codes | `{item: Decimal}` summed over all locations | internal; spec 0044 subtracts holds here | none |
| `frappe_books.store.settings.store_prices(items)` | Python only | item codes | `{item: Decimal}` by the spec 0040 AC-16 rule, in two queries at most | internal | none |
| `frappe_books.store.catalogue.clear_catalogue()` | Python only | none | deletes the cache key, after commit | called from the Books Item, Books Item Group and Books Store Settings controllers (AC-19) | none |

Routing: `StorePage` is added to the existing `page_renderer` list in `hooks.py`. Frappe asks each renderer `can_render()` before its own resolution, so the store needs no `www` page, no home page hook and no `website_route_rules`. Other paths (`/books`, `/login`, `/app`, `/api`, `/files`, `/assets`, the PWA routes) are never claimed. Cache clearing lives in the controllers, not in `doc_events`, which keep only the wildcard lock guard.

**Value sourcing**:

| Action | Value produced / displayed | Source |
|---|---|---|
| Any route | State | `root_state()`: `store_ever_opened` via `frappe.db.get_single_value`, `store_is_open()` |
| Header, footer, policies | Name, tagline, logo, banner, colour, contacts, social, policies, currency | `public_settings()` (spec 0040 AC-5), with the AC-18 checks when drawn; colour default `#1f2937` |
| Closed page | Name when `store_name` is empty | Books Print Settings `company_name` |
| Card | Name, group, unit, image | Books Item `name`, `item_group`, `unit`, `store_image` |
| Card | Price | `store_prices()`: price list row, else `rate`; `accounting/money.py` rounding |
| Card | Price text | `fmt_money` with the `currency` from `public_settings()`, the site number format, `lang` `en` |
| Card | Sold out | `track_item` and `available_quantities()` at catalogue build; inventory switch from Books Accounting Settings `enable_inventory` |
| Card | Link | `/item/` plus `urllib.parse.quote(name, safe="")` |
| Ask for price | WhatsApp link | `whatsapp_number` (digits, spec 0040 AC-14) and the item name, encoded |
| Group page | Group heading | the decoded path segment, matched against the catalogue's groups |
| Search | Matches | the cached catalogue filtered in Python by `casefold()` |
| Staff bar | Shown | `frappe.session.user != "Guest"` and `has_app_permission()` |
| Page language | `en` | fixed (AC-17) |
| Response headers | `Cache-Control`, `Vary` | fixed (AC-19) |

**Key invariants**:
- In state `default` the renderer claims nothing, so `/` and every other path behave as before.
- A guest sees only listed items (AC-6) and only the AC-7 fields, plus the store description on an item's own page (spec 0042 AC-4). Stock counts never leave the server, except on the item page when 5 or fewer are left (spec 0042 AC-5).
- Closed looks the same whether turned off or locked.
- Availability is computed only in `available_quantities()`, so holds (spec 0044) apply everywhere at once.
- The catalogue cache holds no per user data; the staff bar is added per request, and answers are marked private.
- The cache is cleared only after commit, so a rebuild never reads an uncommitted change and never keeps an old one.

**Security model**: All store routes are public (Guest). They only read. Reads bypass permissions on purpose, so the field list is the security boundary: the catalogue query names its fields, and settings come only through `public_settings()` (its key set pinned in a test by spec 0040) plus `store_ever_opened`. Escaping and the draw time checks (AC-18) cover values typed by staff or written to the database directly. No new whitelisted method, so no new way to write. Store pages have no rate limit of their own: a request reads one cached catalogue and filters it in Python, search runs no database query, an item page adds one indexed stock sum and one description read (spec 0042), and a cache miss rebuilds once under a lock. No personal data is collected or sent; no compliance scope.

**Configuration required**:
- None. A `books_store_preview` value left in a site's config does nothing (spec 0045 AC-20). The first time a store is opened, the site's cache is cleared after the save is committed, because Frappe keeps each user's boot and remembers a 404 by its address with no expiry.

**Critical test scenarios**:
- Happy path: store saved on, two groups and an ungrouped item; `/` lists the groups by name with More items last, a priced tracked item with stock shows its price and unit, one at 0 stock shows Sold out at the end of its group; a Books Manager at `/` gets the store with the staff bar; verifies **AC-5**, **AC-7**, **AC-8**, **AC-9**, **AC-10**, **AC-15**
- Default: with the store never opened, `/` for Guest and Books Manager matches the answers recorded before the change, and `/group/x` gets Frappe's own 404; verifies **AC-1**, **AC-2**
- Closed: store turned off, and store on with the site really locked, give identical 200 closed pages with noindex on `/`, `/search?q=ab`, `/policies/privacy`, with no write error; verifies **AC-4**, **AC-21**
- Leak: an unpublished item, a published item set to `item_usage` Purchases with `db_set`, a cost and a price list name never appear in the HTML; `<script>` in an item name is escaped; a `brand_color` of `red;}body{display:none` written with `db_set` falls back to the default; verifies **AC-6**, **AC-7**, **AC-18**, **AC-20**
- Paging and search: 30 items in a group give pages 1 and 2; `page=3`, `page=0`, `page=x`, `page=+2` and `page=٢` are 404; `q=a` and no `q` show the hint; `q` of 70 characters is cut; a group named `a/b?c` round trips; verifies **AC-11**
- Cache: publishing an item shows it on the next request after commit; a stock move shows within 60 seconds; answers carry `Cache-Control: private, no-cache` and `Vary: Cookie`; verifies **AC-19**
- Staff bar: shown to a signed in Books User, not to Guest, not to a Website User; verifies **AC-15**
- Phone: Playwright at 375 px on home, a group page and the closed page: no sideways scroll, two cards per row, exactly the one inline cart script (no `<script>` tag at all on the closed page) and no `/assets/frappe/` file; verifies **AC-19**, **AC-22**

## Build plan

Tracer Bullet: one listed item travels from Books to the root address first, then each page thickens.

1. [x] **Thin thread, routing and state**: write the AC-2 test that records today's `/` answers for Guest and a Books Manager, run it green before any change; add `store_ever_opened` to Books Store Settings and set it in `validate`; add `frappe_books/store/pages.py` `root_state()`; add `StorePage` to `page_renderer` claiming `/` only outside `default`, with the AC-19 headers, `en` language and the standalone base template; render a bare home listing every listed item's name and price, and the bare closed page; the real lock test; Python tests, satisfies **AC-1**, **AC-2**, **AC-3**, **AC-4**, **AC-17**, **AC-21**
2. [x] **Catalogue**: `frappe_books/store/catalogue.py` with `get_catalogue()` (listed item filter, explicit fields, `get_all`, sorted), `available_quantities()` (one grouped ledger query), `store_prices()` in `store/settings.py`, the 60 second Redis cache with its rebuild lock, and `clear_catalogue()` after commit from the three controllers; home groups, 8 per section, See all, More items, empty state; tests, satisfies **AC-5**, **AC-6**, **AC-7**, **AC-8**, **AC-9**, **AC-10**, **AC-19** (cache), **AC-20**
3. [x] **Group and search pages**: the renderer claims `/group/...` and `/search`; the shared grid and pager, `_more`, page parsing and 404 rules, search filtering and hints; add `/search`, `/group/`, `/policies/` to `redirect_to_primary`'s paths; tests, satisfies **AC-11**, **AC-16**
4. [x] **Header, footer and policies**: logo, name, tagline, banner, WhatsApp button, cart spot, staff bar, footer contacts and social links, the three policy pages, the draw time checks; escaping tests, satisfies **AC-12**, **AC-13**, **AC-14**, **AC-15**, **AC-18**
5. [x] **Look and phone**: style the partials with inline CSS and the brand colour variable, the placeholder SVG, image sizes and lazy loading; Playwright specs at desktop and 375 px including the no script and no Frappe assets checks; satisfies **AC-19**, **AC-22**

## Consequences

**Positive**:
- Fast first paint on low end phones: one HTML answer, inline CSS, one small inline script and no other file to load; good ground for features 47 (link previews) and 48 (speed).
- No new build pipeline, service or JSON API; the whole store lives in `frappe_books/store/` and a few templates.
- Shops that never use the store keep their root exactly as today, because the renderer steps aside rather than copying Frappe's answer.
- One place (`available_quantities`) for availability, ready for holds.

**Negative / tradeoffs**:
- The store's look is hand written HTML and CSS, separate from the Vue and frappe-ui code in /books; components are not shared, and the cart (42 and 43) is plain JavaScript.
- Sold out, price list changes and the inventory switch can lag up to 60 seconds; checkout (44) must check again.
- Cards show the Item Name (`name`) staff type, so a shop that names items with codes (for example `HT-0042`) shows codes to buyers until a display name exists.
- Renaming an item group breaks old `/group/...` links (they answer 404).
- Store pages are English only for now, even on Swahili sites.
- No rate limit of its own; a flood of requests is absorbed by the cache, not refused.

**Neutral**:
- One migration (`store_ever_opened`).
- The store depends on Frappe asking `page_renderer` entries before its own resolution; a future Frappe upgrade must keep the AC-2 test green.

## Follow-up

- [x] The Online Store sidebar entry, its screen, and publishing on Items (form field, list column and bulk actions) showed only while `books_store_preview` was on. Spec 0045 removed the flag, so they now show to everyone with the rights.
- [x] Spec 0044 subtracts holds in `available_quantities()` and clears the catalogue when a hold changes. Spec 0045 removes `books_store_preview` (with `store_preview` in the boot and `storePreviewOn()` in the frontend).
- [x] Spec 0042 builds `/item/<name>`, which the cards already link to, adds `/item/` to the renderer and to `redirect_to_primary`, and keeps the closed page rule.
- [ ] Spec 0043 turns the header's cart spot into a link to the cart.
- [x] Spec 0047 adds the description, Open Graph tags, structured data, robots rules and a sitemap.
- [ ] Spec 0048 decides image sizes for phones (today a card shows the full public copy, up to 5 MB).
- [ ] Consider a buyer facing display name on Books Item if shops use code like Item Names (a scope candidate, not part of 41).
- [ ] /sync: add `store/` and the store templates to `frappe_books/AGENTS.md` once built.
