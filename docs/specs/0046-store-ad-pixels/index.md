# 0046. TikTok and Meta pixels on the store

**Date**: 2026-12-25
**Status**: In Progress

Amended by: spec [0047](../0047-store-search-and-sharing/index.md) (2026-12-26: a second `<script>` that only holds data, in AC-18). The text below already reflects it.

## Summary

A shop pastes its TikTok and Meta pixel ids (the short codes that link a website to an ad account) into the Online Store screen, and the store reports page views, viewed items, items added to the cart, started checkouts and placed orders by itself. Buyers are told, and can turn it off on the privacy page. No pixel ever loads on a page that shows a private order link or holds a buyer's name, phone or address. Neither network lists Tanzanian shillings, so amounts go out in US dollars at a rate the shop types. A blocked, slow or broken pixel never stops anyone from shopping.

## Requirements

**User stories**:
- As a shop owner, I want TikTok and Meta to know which visits become orders, so that my ads reach people who buy.
- As a shop owner, I want to paste one code and be done, so that I don't need someone to edit a website.
- As a buyer, I want to know the store uses ad pixels and to be able to turn them off, so that I stay in control.
- As a buyer on a slow phone, I want the store to work the same whether or not a pixel loads.

**Acceptance criteria**:

*Settings*

- **AC-1**: Books Store Settings gets a section "Ad tracking" with `tiktok_pixel_id`, `meta_pixel_id` and `usd_rate`, all optional. The rights are the ones the single already has (Books Manager and System Manager). Either id works without the other.
- **AC-2**: Reading what was pasted. The value is trimmed; empty stores nothing. A plain id is kept as it is: Meta `[0-9]{10,20}`; TikTok `[A-Za-z0-9]{10,40}` with at least one letter, so a Meta id in the TikTok field is refused. Anything else is searched for the network's own code: `ttq.load('<id>'` for TikTok, `fbq('init', '<id>'` and `facebook.com/tr?id=<id>` for Meta, with either quote mark and any spaces. When exactly one distinct id is found and it passes the plain pattern above, only that id is stored. Otherwise the save is refused with "We couldn't find a pixel ID in {field}. Copy the ID from Events Manager in your ad account." Neither network publishes its id format, so these patterns are loose on purpose. Matching is on the whole value (`fullmatch`, ASCII). `StoreSettings.ts` mirrors the check to show the message at the field; the server decides.
- **AC-3**: The rate. `usd_rate` is how much of the shop's currency is 1 US dollar, labelled "Rate for 1 US Dollar", with the description "How much of your currency is 1 US dollar, for example 2,600. Used only in ad reports, when a network doesn't take your currency." Below 0 is refused; 0 or empty means no rate. The screen reads the currency from `fyo.singles.SystemSettings.currency` and hides the field when it is USD. A save that leaves an id set, whose network does not take the shop's currency (AC-9), with no rate, goes through and warns: one message, "{networks} may not take {currency}. Fill in {field} so your ad reports show amounts.", with the names joined as in AC-13.

*When a pixel may load*

- **AC-4**: The server decides. A page carries ad settings only when at least one id is set, the store is `open`, the visitor is Guest, and the page is on this list:

  | Page | Ad settings | What it sends |
  |---|---|---|
  | Home, group, item that exists, cart | `shop` | the page view, and the events of AC-7 |
  | Checkout | `checkout` | nothing until an order is placed, then Purchase only (AC-10) |
  | Search, order, policies, not found, closed | none | nothing |

  An order page never loads a pixel, because its address is the key to the order (spec 0044 AC-15) and pixels send the address. Search is left out because its address holds what the buyer typed, and `/search` answers also send `Referrer-Policy: origin`, so the next page's pixel can't read it either. `shell()` serves every page, so each page's own function asks for its ad settings. The guest calls answer with `ads` whoever asks, since they carry no cookies; the script keeps, sends and records nothing unless the page itself has ad settings. With no id set, no store page holds any ad settings, ad script or ad notice.
- **AC-5**: The buyer decides. No pixel loads, and no event is kept or sent, when the buyer turned ad tracking off (AC-13), when `navigator.globalPrivacyControl` is `true`, or when the browser refuses storage (a choice could not be kept). This is checked before loading and again before every event, so turning it off in one tab stops the others. TikTok's file also reports by itself (AC-7), so a tab where it is already in the page passes the choice on: `ttq.revokeConsent()` when tracking is turned off, `ttq.grantConsent()` when it is turned on again, on the `storage` event and when the Back button brings a page back. TikTok keeps neither beyond that page load.
- **AC-6**: Loading. The networks' files are asked for only after the page's `load` event, when the browser is idle (`requestIdleCallback` with a 2 second limit, else `setTimeout` of 2 seconds), so they never block the first paint. Events that happen before are kept in order and sent once loaded; Add to cart, Checkout and `openOrder` start the loading at once, with no wait for `load` or an idle moment.
  - The files are `https://connect.facebook.net/en_US/fbevents.js` and `https://analytics.tiktok.com/i18n/pixel/events.js?sdkid=<id>&lib=ttq`. The queue set up is each network's own base code, but our script adds the `<script>` tag itself, so its `onload` and `onerror` say whether the file loaded or failed.
  - Each network is started and called on its own. Meta gets `fbq('set', 'autoConfig', false, <id>)` before `init`, which turns off its button click and page data collection. Neither call passes any detail about the person (no advanced matching data, no `ttq.identify`). No `<noscript>` image is used.

*Events*

- **AC-7**: What is sent, under the same names to both networks:

  | Event | When | Amount and items |
  |---|---|---|
  | Page view (`ttq.page()`, `PageView`) | once per load of a `shop` page | none |
  | `ViewContent` | once per load of an item page, sold out and "Ask for price" items too | the item, quantity 1, its store price |
  | `AddToCart` | Add to cart on the item page raised the quantity in the cart | the item, the quantity really added, price × that quantity |
  | `InitiateCheckout` | each press of Checkout on `/cart` | the lines that can be ordered, the grand total |
  | `Purchase` | an order was placed (AC-10) | the order's lines, its grand total |

  TikTok's file also sends some things by itself while tracking is on, and this is accepted (amended 2026-12-25): `Click` (the text, place and link address of a button or link the buyer presses), `Metadata` (the page's title and any description tags) and technical calls (load times, and `EnrichIpv6`, which shows TikTok the buyer's internet address). They are not in the table, the store adds nothing to them, and the notice of AC-13 names the presses. Since a press sends the link's address and text, no page that may load a pixel holds a link to an order or shows anything the buyer typed about themselves. Meta's own click reports stay off (AC-6).

  Add to cart that adds nothing (already at the limit, or a full cart) sends nothing, and neither does changing a quantity on `/cart`. A page the Back button brings back sends nothing again. The press of Checkout is held until the event had up to half a second to leave, then the checkout opens whatever happened; a press that opens a new tab isn't held. On a very slow phone the event can still be lost, and it is not remembered. The item page has the price before tax as shown there; the grand total has items, delivery fee and tax.
- **AC-8**: Shape, built by the server for each network and passed on by the script unread, except AddToCart's quantity and value. `ads` is `null` when no id is valid or nothing in the cart can be ordered. The item's id is its `name`, already public in its address.
  - TikTok: `contents: [{content_id, content_name, content_type: "product", quantity, price}]`, `value`, `currency`.
  - Meta: `contents: [{id, quantity, item_price}]`, `content_ids`, `content_type: "product"`, `value`, `currency`; InitiateCheckout and Purchase add `num_items`, the sum of quantities.
  - Numbers are JSON numbers. An item with no price has no `price`, `value` or `currency`.
- **AC-9**: Currency. `frappe_books/store/ads.py` holds one set of accepted currencies per network, copied from their own pages (see Configuration). A shop whose currency is in a network's set sends its own amounts and currency there. Any other shop sends USD: amount ÷ `usd_rate`. In every currency `value` is rounded half up to 2 decimals and a single price to 4, as Decimals until the last step. `usd_rate` comes back from the single as text, so it is read as a Decimal, and empty, 0 or less means no rate. With no rate that network's events go out without `price`, `value` and `currency`. Each network is decided on its own.
- **AC-10**: Purchase, once per order. It means placed, not paid: a later cancel sends nothing.
  - It is sent from `/checkout`, inside the one function every placed order passes through (`openOrder`), whether the answer was `placed`, `placed` with `existing: true`, or `exists` with "See your order".
  - The `placed` and `exists` answers carry `ads`: `{id, events}` from the saved order, never from the cart. `ads` is `null` when no id is valid, when the order is more than 24 hours old, or when it is Cancelled.
  - `id` is the first 32 hex characters of SHA256 over `"ads:" + token`. It is sent as Meta's `eventID` and TikTok's `event_id`. The order number, `token` and `request_key` are never sent to a network.
  - Steps, in this order: (1) `placing` is set and stays set, so nothing on the page can start another order or review; (2) the 2 second limit of AC-11 starts; (3) with something to send, the whole form and the "already placed" part are taken out of the page and one line, "Opening your order…" (a `role="status"` text from a `data-msg-` attribute), takes their place, so no buyer field or order number is left; (4) the record below is saved; (5) the networks' files are asked for at once (AC-6) and the networks are told; (6) only then the cart, seen prices and order key are cleared (spec 0044 AC-14) and the order page opens. A reload during the wait still has the key, so `review` answers `exists` and the buyer gets back to the order.
  - The browser keeps `books_store_purchase_v1`: `{v: 1, id, at, left, events}`. `at` is the browser's time when `openOrder` began. `left` names the networks still to be told: those with both event data in `events` and an id on the page. A record with the same `id` is kept as it is, never made again. Just before each call the script reads the record again, stops if the `id` changed or the network is gone from `left`, and strikes it off first, so a network is not told twice. The record stays with an empty `left`.
- **AC-11**: Never in the buyer's way. `openOrder` opens the order page at most 2 seconds after it began, whatever the networks do. A network counts as told once its file has loaded and the call was made; the script then gives the request up to half a second to leave, inside the same 2 seconds. When every network was told or failed to load, it goes on at once. With tracking off, no `ads` or nothing in `left`, it does not wait at all.
- **AC-12**: Slow phones. A purchase with networks still in `left` is sent on the next `shop` page within 24 hours of `at`, then follows the same rules without a wait. A network whose id is no longer on the page is dropped from `left`. Older than that, or with tracking off, the record is deleted unsent. A new order replaces the record.

*Telling the buyer*

- **AC-13**: The privacy page. While an id is set, `/policies/privacy` exists even when the shop wrote no privacy text (`store_identity` keeps the policy, and the page shows no empty paragraph), and ends with a notice the server draws, naming only the networks that are set: "This store uses ad pixels from {networks}. They record the pages and items you look at, the buttons and links you press, what you add to your cart and the total of your order, and they can save cookies on your device. We don't send them your name, phone number or address." `{networks}` reads "TikTok", "Meta (Facebook and Instagram)" or both joined with "and". Under it a button "Turn off ad tracking" changes to "Turn on ad tracking" with the line "Ad tracking is off on this device." The choice is kept as `books_store_no_ads_v1` in `localStorage`; turning off also deletes a waiting purchase. Cookies the networks already saved stay until they expire, unread by the store. `policy_page` sets `ad_notice`, which draws the notice and includes the script part; the page still has no ad settings. With the browser signal of AC-5 there is no button, only "Your browser asks sites not to track you, so ad tracking is off." When storage is refused: "Your browser doesn't save choices, so ad tracking is off." The button shows only once the script runs; without JavaScript no pixel can load. Signed in staff see the notice too.
- **AC-14**: Finding it. While an id is set, the footer of every open page has the line "This store uses ad pixels." with a link to `/policies/privacy`, the Privacy link shows among the policies, and the checkout's privacy link shows.
- **AC-15**: The default privacy text (spec 0040 AC-11) does not change, since the notice is drawn live. A shop that adds or removes a pixel later is always described correctly.

*Safety*

- **AC-16**: A pixel never breaks the store. Every ad step is wrapped, so an unknown id, a blocked file, a network error, a throwing pixel or a missing `ads` changes nothing the buyer sees in the store, the cart or checkout, apart from the wait of AC-11. On the server, an error while building `ads` is caught, logged at most once per request by its type and lines (`locks.where`, written outside the `except` as `place_order` already does, with a failed log ignored, since `quote` and `review` are read only), and the answer goes out with `ads: null`. In `place_order` this work runs after the retry loop, never inside `_place`, and only for a `placed` answer, so an error can't reach the code that undoes the order. The shop lock is still held then; the work is a few reads by key.
- **AC-17**: Values. `ads.checked_ids(settings)` checks the ids again against AC-2's plain patterns, since a direct database write skips the controller, and leaves out one that fails. The pages, the notice and every answer use it, never the raw setting. Ids and event data reach the script only through escaped `data-` attributes and JSON answers, never written into script text. `public_settings()` gains exactly `tiktok_pixel_id` and `meta_pixel_id`; `usd_rate` stays out. A pasted snippet is never stored or drawn.
- **AC-18**: The script rules of specs 0041 to 0044, changed on purpose. The page as the server sends it still has one inline `<script>` that runs and no `src`; a page search engines may keep also has one `application/ld+json` block, which only holds data (spec 0047 AC-16). The ad part, `ads_script.html`, is included in it only when the page has ad settings or the notice of AC-13. The only new requests are the two networks' own files and what those files send. The store's own calls stay the three it has now, and no request to the shop's server is added.
- **AC-19**: Proven with the real tools. On a public staging store with both real ids and currency TZS, each network's Test events tool shows ViewContent, AddToCart, InitiateCheckout and one Purchase with the right value and currency, from a phone sized browser. On a slowed down connection, a Purchase whose network file didn't load in time arrives from the next store page. One whose file loaded but whose request didn't leave can be lost (AC-10 strikes it off first); InitiateCheckout is best effort. Note how often each happens in Follow-up. The run also proves that Purchase reaches both networks before the page changes on a normal connection; if half a second is too short, raise it inside the 2 seconds. `/search`, `/order/<token>` and `/checkout` before an order send nothing. No sent request holds the order's token, number, name, phone or address, the ones TikTok sends by itself included. Note what TikTok sends by itself with a real id, since a made up id has no ad account settings behind it, and whether the ad account can turn it off.

## Decision

**Chosen option**: Option 1: the networks' browser pixels, loaded by the store's own script on chosen pages, with every amount built on the server.

A small module `frappe_books/store/ads.py` decides which pages carry ad settings and builds each network's event data. A partial `ads_script.html` loads the networks' files late, hands the data over, and keeps an unsent Purchase in the browser. Purchase is sent from `/checkout` after the buyer's fields are gone.

Calls made while writing:
- **Pick out the id with exact patterns** rather than parse the snippet. Runner up: an HTML and script parser, more code for the same result.
- **USD fallback through one rate field.** Runner up: Books' own exchange rates, which exist per invoice and not as a kept rate for the shop.
- **A privacy notice drawn live.** Runner up: a sentence in the default text, which existing shops would never get and which goes stale.
- **Accept what TikTok collects by itself, and say so in the notice** (amended 2026-12-25). Runner up: keep TikTok's consent off and turn it on only around each event, a use TikTok doesn't describe and that could lose events.
- **Never twice over never lost.** A network is struck off before its call, because repeating a Purchase would overstate a shop's results.

**Implementation skills**: `frappe-app-dev` (`frappe/skills`, `.agents/skills/frappe-app-dev/`) · `code-style` (`frappe/skills`, `.agents/skills/code-style/`) · `playwright-best-practices` (`currents-dev/playwright-best-practices-skill`, `.agents/skills/playwright-best-practices/`)

## Rationale

Reasoning and options: see [rationale.md](rationale.md).

## Feature design

**Design source**: the store's current look (specs 0041 to 0044); the notice and button reuse `prose`, `hint` and `button button-quiet`.

**Data model sketch** (signed off by the engineer):

*Books Store Settings* (existing single, one migration)

| Field | Type | Required | Notes |
|---|---|---|---|
| `ads_section` | Section Break "Ad tracking" | | after Policies |
| `tiktok_pixel_id` | Data | no | AC-2 |
| `meta_pixel_id` | Data | no | AC-2 |
| `usd_rate` | Float | no | above 0 when set, AC-3 |

Nothing is added to Books Online Order. No new DocType, relationship or index.

*In the buyer's browser* (`localStorage`)

| Key | Holds | Kept |
|---|---|---|
| `books_store_no_ads_v1` | `{v: 1, off: true}` | until turned on again |
| `books_store_purchase_v1` | `{v: 1, id, at, left, events}`, item names and amounts, nothing the buyer typed | until the next order, or deleted unsent after 24 hours |

**Files**:
- New: `store/ads.py`, `templates/store/ads_script.html`, `templates/store/ads_notice.html`, `tests/test_store_ads.py`, `frontend/tests/ui/online-store-ads.spec.ts`.
- Changed: `store/settings.py`, `pages.py`, `orders.py`, `cart.py`, `checkout.py`, `renderer.py` (the search header); `base.html`, `footer.html`, `policy.html`, `item.html` or `buy_box.html`, `cart_script.html`, `checkout_script.html`, `style.css`; the Books Store Settings controller and JSON; `StoreSettings.ts`; translations.

**API surface** (no new endpoint):

| Function | Method | Key inputs | Key outputs | Auth | Key errors |
|---|---|---|---|---|---|
| `cart.quote` (existing) | POST | unchanged | adds `ads`: InitiateCheckout per network, or `null` | Guest, rate limit unchanged | an ad error gives `ads: null` |
| `checkout.review` (existing) | POST | unchanged | the `exists` answer adds `ads` (AC-10) | Guest | same |
| `checkout.place_order` (existing) | POST | unchanged | the `placed` answer adds `ads` (AC-10) | Guest | same; the order stands |
| `ads.checked_ids(settings)` | function | `public_settings()` | `{tiktok?, meta?}` | internal | none |
| `ads.page_ads(kind, ids)` | function | `"shop"` or `"checkout"`, checked ids | `{kind, tiktok, meta}` or `None` | reads the session user | none |
| `ads.item_events(item, price, currency)` | function | one item, its price | `{tiktok?, meta?}` for quantity 1, `value` at 2 decimals, price at 4 | internal | none |
| `ads.cart_events(lines, total, currency)` | function | `[(item, qty, price)]`, grand total | `{tiktok?, meta?}` | internal | none |
| `ads.purchase(order name)` | function | the saved order | `{id, events}` or `None` | internal | none |

In the page: one hidden element with `data-ads` (`shop` or `checkout`), `data-ads-tiktok`, `data-ads-meta` and, on an item page, `data-ads-item` (the JSON of `item_events`).

**Value sourcing**:

| Action | Value | Source |
|---|---|---|
| Any page | whether and which pixels | `tiktok_pixel_id`, `meta_pixel_id` through `public_settings()` and `ads.checked_ids`; `frappe.session.user`; the page's own function |
| ViewContent | id, price | catalogue row `name` and `price` (what the page shows) |
| AddToCart | quantity | the line's quantity after the press minus before, in `add()` |
| AddToCart | value | `data-ads-item` price (4 decimals: TikTok `price`, Meta `item_price`) × quantity, rounded to 2 decimals in the browser |
| InitiateCheckout | lines, total | `build_cart`: orderable `lines`, `totals.total`, in the last `quote` answer (Checkout is hidden while a newer answer is awaited) |
| Purchase | lines, total, currency | Books Online Order `grand_total`, `currency`; rows `item`, `quantity`, `rate` |
| Purchase | `id` | SHA256 of `"ads:"` + the order's `token`, first 32 hex characters |
| Purchase | under 24 hours old | order `date` against `now_datetime()` on the server; `at` is the browser's clock when `openOrder` began |
| All events | shop currency | `company_currency()`; the order's own `currency` for Purchase |
| All events | USD amount | `usd_rate` read with `get_singles_dict` in `ads.py` |
| Notice | network names | the checked ids; constants in `ads.py` |

**Key invariants**:
- No network file is ever asked for on a page whose address holds an order token or a search, or while a buyer's field is in the page.
- No page that may load a pixel links to an order, since TikTok reports the address of a pressed link.
- One order gives at most one Purchase per network per browser.
- The store's own script and answers work the same with the ad part missing.
- The order is saved before anything about ads is worked out.

**Security model**: Only Books Manager and System Manager set the ids. Pixels load for Guest only: the store shares its address with `/books` and `/api`, so a network's file would otherwise run with a staff session. Personal data: Tanzania's Personal Data Protection Act 2022 applies. No rule for pixels was found, so the design rests on notice, an easy way to turn it off, and sending no buyer details. The networks still see the buyer's internet address and set their own cookies, which is why the notice exists. Automatic matching is a setting in the shop's own ad account that page code has no documented way to turn off. That is why the form is never on the page together with a pixel. The search box in the header is the one field left; nothing asks for personal details there.

**Configuration required**: no new environment variable. Constants in `ads.py`, read from the networks' pages on 2026-12-25:
- `TIKTOK_CURRENCIES`: AED ARS AUD BDT BHD BIF BOB BRL CAD CHF CLP CNY COP CRC CZK DKK DZD EGP EUR GBP GTQ HKD HNL HUF IDR ILS INR ISK JPY KES KHR KRW KWD KZT MAD MOP MXN MYR NGN NIO NOK NZD OMR PEN PHP PKR PLN PYG QAR RON RUB SAR SEK SGD THB TRY TWD UAH USD VES VND ZAR
- `META_CURRENCIES`: AED ARS AUD BOB BRL CAD CHF CLP CNY COP CRC CZK DKK EUR GBP GTQ HKD HNL HUF IDR ILS INR ISK JPY KRW MOP MXN MYR NIO NOK NZD PEN PHP PLN PYG QAR RON RUB SAR SEK SGD THB TRY TWD USD UYU VEF VND ZAR. The page doesn't say whether it covers pixel events. Add TZS only if build step 1 proves that Meta takes it.

For AC-19 you need a TikTok and a Meta ad account with one pixel each, and a staging store reachable from the internet.

**Critical test scenarios**:
- Happy path: with both ids and a rate, item → Add to cart 2 → Checkout → order sends page views, ViewContent, AddToCart with quantity 2, InitiateCheckout and one Purchase, each once per network, amounts equal to the order's total ÷ rate; verifies **AC-6**, **AC-7**, **AC-8**, **AC-9**, **AC-10**
- Nothing set: no store page holds `data-ads`, a network's address or a notice, and `ads` is `null` in every answer; verifies **AC-4**, **AC-18**
- Private pages: search, order, policies, not found, closed and checkout before an order ask for no network file; `/search` sends its referrer header; the page after it reports no query; verifies **AC-4**
- Buyer details: when the first network file is asked for on `/checkout`, no buyer field is in the page; no request to a network holds the name, phone, address, number, `token` or `request_key`; verifies **AC-10**, **AC-19**
- Broken networks: both files blocked, failing, hanging for 30 seconds, and throwing: the cart, checkout and thank you page work, and the wait never passes 2 seconds; verifies **AC-11**, **AC-16**
- Wait: a reload in the middle of it leads back to the order; no control is left to press; a held Checkout press opens within half a second with both files hanging; verifies **AC-7**, **AC-10**, **AC-11**
- Loading: with `requestIdleCallback` missing, Purchase still goes out at checkout; with a network's first file loaded and everything after it hanging, the order page opens in time and that Purchase isn't sent again; verifies **AC-6**, **AC-10**, **AC-11**
- Late purchase: files hang at checkout, then work on the home page: one Purchase, and none on the visit after; 25 hours later none; one network told and one not sends only the other; two tabs opened together send one; verifies **AC-10**, **AC-12**
- Lost answer: the order is saved but the answer is lost; the retry (`existing`) and "See your order" each give one Purchase; an order 25 hours old or cancelled gives `ads: null`; verifies **AC-10**
- Opt out: turned off in one tab, an open item page in another sends no more, TikTok's own click reports included, until it is turned on again; the browser signal and refused storage load nothing; verifies **AC-5**, **AC-13**
- Settings: plain ids, whole snippets with either quote mark, two ids, a Meta id in the TikTok field, a stored zero rate, `<script>`, a trailing newline, the missing rate warning; verifies **AC-2**, **AC-3**
- Currency: TZS, KES (TikTok yes, Meta no), USD, INR, with and without a rate; an "Ask for price" item; verifies **AC-8**, **AC-9**
- Permission: a Books User and a Cashier can't read or save the settings; a signed in Manager's store pages hold no ad settings but show the notice; verifies **AC-1**, **AC-4**, **AC-13**
- Direct write: a bad id put straight in the database is not drawn; `public_settings()` has exactly two new keys; verifies **AC-17**
- Server error: `ads.purchase` made to raise still answers `placed`, with the order saved and one log without buyer details; verifies **AC-16**

Browser tests answer for both networks with `page.route`; no automated test reaches a real network.

## Build plan

Tracer Bullet: one network goes from the settings screen to its Test events tool on an item page before anything is thickened.

1. **Thin thread**: `tiktok_pixel_id` with the plain check, `ads.py` with `page_ads` and `item_events` in the shop's currency, the hidden element, `ads_script.html` with late loading, the wrapping, the page view and ViewContent for a Guest on the item page. See it in TikTok's Test events tool. Then add Meta the same way, and send one test event in TZS to settle `META_CURRENCIES`; write the outcome in Follow-up. Satisfies **AC-1**, **AC-4**, **AC-6**, **AC-7**, **AC-8**, **AC-16**
2. **Notice and opt out**: the privacy notice, footer line, checkout link, the button, the browser signal and refused storage. Before any other event, so no shop can run pixels without it. Satisfies **AC-5**, **AC-13**, **AC-14**, **AC-15**
3. **Settings in full**: reading pasted code, `usd_rate`, the warning, the mirrored check, both currency sets and the USD amounts, the second check when drawn, the new pinned keys. Satisfies **AC-2**, **AC-3**, **AC-9**, **AC-17**
4. **Shopping events**: all `shop` pages, AddToCart, InitiateCheckout through `quote`, the search header. Satisfies **AC-4**, **AC-7**, **AC-8**
5. **Purchase**: `ads.purchase`, the `placed` and `exists` answers, the order of steps with "Opening your order…", the wait, the kept record and the late send. Satisfies **AC-10**, **AC-11**, **AC-12**, **AC-16**
6. **Rules and proof**: change the pinned tests (`PUBLIC_KEYS` in `test_store_settings.py`, the one script test in `test_store_item_page.py`, exact answer checks in the cart and checkout tests), Kiswahili for the settings, the Playwright spec, then the staging run. Satisfies **AC-18**, **AC-19**

## Consequences

**Positive**:
- Shops get working ad tracking from one paste, with amounts that match Books.
- A shop's settings in its ad account can't leak a buyer's phone, because the form and a pixel are never on the page together.
- A store with no ids stays exactly as private and light as it is today.

**Negative / tradeoffs**:
- Browser pixels miss buyers with ad blockers, those who turn tracking off, and those who leave on a slow connection. Reports will show fewer purchases than Books. Server side events are deferred in the scope.
- A buyer who just ordered may wait up to 2 seconds more, and a press of Checkout up to half a second.
- Two tabs reading the kept purchase at the very same moment could still both send it; the shared event id is the only guard left then.
- A network counts as told once its file loaded and the call was made. If its request then fails, that Purchase is lost, not repeated.
- No buyer details means weaker matching of orders to ads than other shop systems offer.
- TikTok learns which buttons and links buyers press and the titles of the pages they open, beyond the events the store sends. A shop with only Meta set shows the same notice, which then says slightly more than what happens.
- The typed rate goes stale. It affects ad reports only, never an order.
- A network's file runs on the same address as `/books`. Pixels load for guests only, but someone who signs in from another tab while a store page is open shares the address with it.
- Shops at `<name>.rarebooks.cc` likely share the networks' cookies with each other and with the main site, since pixels usually save them on the parent domain.

**Neutral**:
- One migration with three fields. No patch: every shop starts with no ids.
- Staff must open the store in a private window to test their pixel.

## Follow-up

- [ ] Record here from build step 1: does Meta take TZS on a pixel event, and on which domain do `_fbp`, `_fbc` and `_ttp` land?
- [ ] Spec 0039 AC-3 falls back to the `_fbc` cookie at sign up. If shops share it with rarebooks.cc, a click on a shop's ad could be credited to a RareBooks sign up: drop that fallback, or list the shops' parent domain as a public suffix.
- [x] Amend on build (done 2026-12-25): 0040 AC-5 (two keys) and AC-11 (no pixel sentence); 0041 AC-13, AC-19, AC-21; 0042 AC-17; 0043 AC-18, AC-19, AC-22; 0044 AC-2, AC-3, AC-13, AC-14, AC-23. Fix the note in `default_privacy_policy()` and the script rules in `frappe_books/store/AGENTS.md`.
- [x] Spec 0047: TikTok's `Metadata` call also reads description tags and structured data, so whatever 0047 adds to a page goes to TikTok too. Keep it to what is already public.
- [x] Spec 0047: use the item `name` as the product id in structured data, the same id the pixels send.
- [ ] Spec 0048: measure the load target with both pixels on.
- [ ] Feature 49 docs: where to find each id, the private window test, why numbers are lower than in Books, leaving automatic matching off, and turning off TikTok's automatic events if the ad account offers it.
- [ ] Ask someone who knows Tanzania's data law to check notice plus opt out before you promote pixels widely.
