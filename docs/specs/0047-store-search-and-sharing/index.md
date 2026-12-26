# 0047. Store search engines and link sharing

**Date**: 2026-12-26
**Status**: In Progress

Amended by: spec [0048](../0048-store-load-speed/index.md) (2026-12-26: the job makes four sets of copies instead of one, in AC-11 to AC-15, and the full size copies are free of hidden data). The text below already reflects it.

## Summary

A link to an item on a shop's online store will show the item's photo, name and price when it is shared on WhatsApp, Instagram or Facebook. Search engines will be able to find every open store, through page descriptions, product facts they can read, and a sitemap (a list of the store's pages) with published items only. A closed store, unpublished items and private pages stay out of search. The server makes one small copy of each photo in the background, because chat apps can skip heavy pictures.

## Requirements

**User stories**:
- As a shop owner, I want an item link I send on WhatsApp to show its photo, name and price, so that people want to open it.
- As a buyer, I want to find a shop's items in Google with the price and whether they are in stock.
- As a shop owner who closed the store, I want it to drop out of search results.
- As a shop owner publishing many items, I want saving to stay fast and never fail because of a preview picture.

**Acceptance criteria**:

*Which pages can be found*

- **AC-1**: One rule. `sharing.is_findable()` is true when `root_state()` is `open` and either the site is not managed, or `address.primary_host()` exists and the request is not `address.on_temporary_address()`. A non empty `store.url` proves nothing, since it falls back to the request's own address. There is no setting for this: an open store is findable.
- **AC-2**: The robots tag. `base.html` draws `<meta name="robots" content="noindex">` from one context value, `noindex`, and no template writes its own. It is drawn on the closed, not found, search, cart, checkout and order pages, always, and on every page while `is_findable()` is false. Home, group (every page number), item and policy pages have no robots tag while the store is findable.
- **AC-3**: Canonical address (the one address a search engine should keep for a page). Home, group, item and policy pages carry `<link rel="canonical">` while findable, and no other page does. It is `store.url` plus the path built by `item_path`, `group_path` or `/policies/<kind>`, never the request's own address, so tracking parameters such as `fbclid` drop out. Home is `store.url` + `/`. A group's `?page=1` points to the bare path, and page N to itself with `?page=N`.

*The sitemap and robots.txt*

- **AC-4**: `StorePage` also claims exactly `/sitemap.xml` and `/robots.txt`, read with `raw_segments()`, and answers them before the closed page check in `render()`:

  | State | `/sitemap.xml` | `/robots.txt` |
  |---|---|---|
  | `default` | not claimed, Frappe's own | not claimed, Frappe's own |
  | `closed` | 404, plain text "Not found" | the rules, no Sitemap line |
  | `open`, not findable | 404, plain text "Not found" | the rules, no Sitemap line |
  | `open`, findable | 200, the sitemap | the rules and the Sitemap line |

  The types are `application/xml` and `text/plain`, both UTF-8, with the store's usual `HEADERS`. Both paths join `REDIRECT_PATHS` in `subscription/address.py`, so the temporary address sends them to the final one once it exists. That redirect doesn't look at the store, so a hosted shop with no store has both files moved to its final address too, where Frappe answers.
- **AC-5**: The sitemap lists full addresses in this order: home, each group with a listed item (`/group/_more` when some have no group), each policy page that exists, then every item in `get_catalogue()`, sold out ones too. So an item published or taken off shows within a minute. It holds no `lastmod`, since the store keeps no true date of a change, and no page 2 and up. It stops at 50,000 addresses, the format's limit; items past that are left out. Addresses are built with the AC-3 rule on every request and never cached, since a self hosted address can come from the request.
- **AC-6**: The robots rules. When Frappe's own `frappe.www.robots.get_context` gives text (typed in Website Settings, or a file named by `robots_txt` in the site config), that text is served as it is. Otherwise: `User-agent: *` with `Disallow:` for `/api/`, `/app/`, `/desk/`, `/books/` and `/login`. When AC-4 asks for it, a blank line and `Sitemap: <store.url>/sitemap.xml` follow, unless a line of the text already is that one. The store's own rules never block a store page or `/files/`: a blocked page's `noindex` is never read, and a blocked picture can't show.

*What a shared link shows*

- **AC-7**: Preview tags. Home, group, item and policy pages carry `og:type` (`website`), `og:site_name`, `og:title`, `og:description`, `og:url` (the canonical address, only while findable), `<meta name="description">` with the same text as `og:description`, and `twitter:card`. With a picture (AC-9) they add `og:image` (a full address), `og:image:width`, `og:image:height`, `og:image:alt` (the item's name for the item's own picture, the store name for the shop's), and `twitter:card` is `summary_large_image`; without one it is `summary`. The closed page carries only `og:type`, `og:site_name`, `og:title` (the store name), `twitter:card` and the shop's picture with all its picture tags, whatever address was asked, so it never names an item. Search, cart, checkout, order and not found pages carry none. The tags show on the temporary address too.
- **AC-8**: The words. `<title>` stays as specs 0041 and 0042 set it. All strings are in `_()`.

  | Page | `og:title` | Description, parts joined with a space |
  |---|---|---|
  | Item with a price | `{name} · {price}` | `{price} at {store}.` + `Sold out.` when sold out + the text |
  | Item with no price | `{name}` | `Ask for price at {store}.` + `Sold out.` when sold out + the text |
  | Home | `{store}` | the tagline, else `See what {store} sells and order online.` |
  | Group | `{group} · {store}` | `{group} at {store}.` + the tagline |
  | Policy | `{label} · {store}` | the policy text, else `{label} at {store}.` |

  `{price}` is `price_text()` as the page shows it, unit included. "The text" is `store_description`, else the tagline, else nothing. The no group page uses "More items" as `{group}`. Every run of spaces and line breaks becomes one space. A description over 200 characters is cut at the last space that fits and ends with `…`; with no space it is cut at 199. Sold out comes from the item page's live stock (`item_limit` gives 0), not the kept list.
- **AC-9**: The picture. An item page uses the item's share copy, else the shop's share copy, else no picture. Home, group, policy and closed pages use the shop's copy, else none. A copy is used only when its `share_source` equals the current source (AC-10) and its address starts with `/files/`. Every picture address in a tag or fact (`og:image`, the item's `image`, the shop's `logo`) is `store.url` + `_image_url(value)`. The full photo is never used in a preview tag.

*The small copy*

- **AC-10**: What it is made from. For an item the source is `store_image`. For the shop it is `banner`, else `logo`. The file is a JPEG made with Pillow (the image library Frappe already installs): turned the way the photo's EXIF says, then without any EXIF or other metadata (a phone writes the place into it), transparent parts on white, the whole picture in its own shape shrunk to fit 1200 by 1200 and never enlarged. It is at most 300 KB: quality 82, then 70, then 60, and if still too big, fitted to 800 by 800 at quality 60. The last result is kept whatever its size. Frappe's `optimize_image` is not used, since it keeps the metadata.
- **AC-11**: When. Since spec 0048 the copies come in four sets, each with its own source, marker and copies, made and committed on its own: an item's (the share picture and two small ones), the shop's share picture, the logo's and the banner's (spec 0048 AC-6). What AC-11 to AC-15 say of a record and its copy holds for each set. A save queues work for a record when its source differs from its `share_source` and either the record is shown (a listed item, or the settings) or it has a copy to take away. The names are collected during the request, and one `after_commit` step queues one job, `sharing.update_share_images(items, settings)`, for all of them, so publishing 500 items adds one job. A flow that commits each row (an import, a bulk edit) queues that job for its first commit only; every later one asks for the AC-13 job, which is not queued again while it waits or runs. Queueing is wrapped: when it fails the error is logged and the daily check catches up. The save itself never makes, waits for or refuses anything because of the copy. For each record the job:
  - reads the source from the database, and leaves quietly when the record is gone or renamed, or the source already matches;
  - with no source, or for an unlisted item whose source changed, deletes the copy and empties the fields;
  - else reads the bytes straight from the site's public files (no permission check, it is already public) and makes the picture;
  - then starts a fresh transaction, locks the record (for the settings, every row of the single) with `for_update`, and compares source, marker, copies and whether it is shown again. When either changed meanwhile, it saves nothing and leaves the rest to the job of the later save;
  - compares the new bytes with the current copy's. The same bytes keep the current File and only the fields are written. Otherwise it saves the new File, named `share-<16 random characters>.jpg` (other copies have their own prefix, spec 0048), writes the fields of the set, and commits; then the old copy goes.

  A File row the job itself makes spare is removed with `frappe.db.delete`, never through the File hook, which would take every row with the same address with it. Its bytes go only when no File row has that address.
- **AC-12**: What goes wrong. Reading and making are two steps. When the bytes can't be read (a disk error, a missing file), nothing is stored, it is logged, and the daily check tries again. When the bytes were read but Pillow can't make a picture of them (cut off, not an image, over 64 million pixels), or the source isn't a `/files/` address (never fetched), `share_source` is stored with an empty `share_image`; it is logged once by type and not tried again until the source changes. An error in making a copy of a picture that could be read stores nothing and is tried again by the daily check; when only an item's two small copies fail, its share picture is kept (spec 0048 AC-6). A database error stores nothing and is tried again. A queue timeout is never caught as one bad picture: it ends the job. No error reaches a page or a save. Both jobs check the lock themselves before each record, and stop. They read the subscription fresh each time, since `clock.is_locked()` keeps what it first read for a whole job: the lock lets scheduled jobs write.
- **AC-13**: Catching up. `sharing.update_missing_share_images` takes the settings, then every item where AC-11 would queue work, one at a time, each committed or rolled back on its own, and looks again until it finds nothing new. A listed item with a share picture but no small copies counts as work (spec 0048 AC-7). A copy whose file is missing from the disk also counts as work and is made again: records with equal copies share one file, and it can be lost when one job drops it just as another takes it. It runs under `daily_long`, since Frappe stops a plain daily job after 5 minutes, and a patch queues it once on the long queue after the update for items already published. It stops itself after 20 minutes and leaves the rest to the next run.
- **AC-14**: Nobody edits the fields. All four, and the nine of spec 0048, are hidden, read only and `no_copy` on both doctypes. Each controller puts back the stored values on every save, whatever was sent, and empties them on a new or duplicated item, so a form opened before the job ran can't undo it. The job writes without touching `modified`, so an open form still saves.
- **AC-15**: Taking pictures offline. A copy lives as long as its source: when the source changes, is removed or its File is deleted, the copy goes. The File hook looks for records by `share_source` equal to the deleted address, before its check on what the File is attached to, since a photo that was already public may be attached elsewhere or to nothing. It takes the record whose field today's hook empties, and, when no other File row still has that address, every record found. For each it deletes the copy and empties the four fields. For the settings it also queues the shop's job, so a deleted banner is replaced by the logo's copy at once. When a copy's own File is deleted, every copy of its set goes and the sizes are emptied, but the marker stays, so they are not made again until the source changes. Taking an item off the store keeps its copy, as it keeps `store_image` today. The bytes stay while another record shows the same file (spec 0040 AC-9).

*Facts for search engines*

- **AC-16**: Structured data (facts in a hidden block that search engines read) is one `<script type="application/ld+json">` in the page's head, only while findable, holding a list. In every trail, home has the store's name:
  - **Home**: `WebSite` with `name` and `url`; `OnlineStore` with `name`, `url`, `logo` when set, and `sameAs` with the social links when set. No phone, email or address.
  - **Group**: `BreadcrumbList` with home and the group.
  - **Item**: `BreadcrumbList` with home, the group (or "More items") and the item; and, only for an item with a price above 0, `Product` with `name`, `productID` (the item's `name`, the same id the pixels send), `url`, `image` (`store_image`, left out when there is none), `description` (`store_description`, left out when empty) and `offers`: an `Offer` with `url`, `price`, `priceCurrency`, `availability` and `seller` (the store's name).
  - `price` is the page's own price as plain digits with a point, with the same decimals `money_text` shows: none for a whole amount, else the currency's (`12000`, `12.50`). `availability` is `https://schema.org/OutOfStock` when the page says "Sold out", else `https://schema.org/InStock`. `sku` is not used, since Google refuses spaces in it. The banner is never given as an item's picture.
- **AC-17**: Safe to draw. `sharing.json_ld()` is the only function that makes the block: it dumps the data as JSON, writes `<`, `>`, `&`, U+2028 and U+2029 as `\u` escapes, and returns it marked safe. It is the one exception to "no `|safe` on data" (spec 0041 AC-18). An item named `</script><script>alert(1)</script>` runs nothing and reads back as that name. Everything else is escaped as before.
- **AC-18**: Nothing new gets out. The tags and facts hold only what the same page or the store's pages already show a guest. TikTok's file reads them where a pixel is on (spec 0046 AC-7), so this is also what TikTok can get. Pages stay without any new request, outside file or running script.

*Proof*

- **AC-19**: Proven with the real tools on a public staging store on its final address. An item link shows its picture, name and price in WhatsApp on a phone, in an Instagram message and in Facebook's Sharing Debugger. Google's Rich Results Test reads the item as a valid product. `curl -I` on the temporary and the final address shows whether Frappe Cloud adds an `X-Robots-Tag` or answers `/robots.txt` itself; the final address must do neither. Write the outcome in Follow-up.

## Decision

**Chosen option**: Option 1: tags, facts, sitemap and robots drawn by the store's own page renderer, with one small share copy per picture made by a background job.

A new module `frappe_books/store/sharing.py` decides what can be found, builds the words and facts, and keeps the share copies. `StorePage` serves the two new files. No outside service is involved.

Calls made while writing:
- **300 KB for the copy.** Meta asks for under 600 KB; the lower number leaves room for older apps. Runner up: 600 KB.
- **`share_source` as the only marker** of a copy that is current, failed or missing. Runner up: a status field, which could disagree with the address.
- **Leave the sitemap's dates out.** Runner up: the item's `modified`, which misses price and stock changes and moves for others.
- **`noindex` tags rather than blocking in robots.txt.** Runner up: `Disallow`, which can leave a bare address in results.
- **One computed key in `public_settings()`**, `share_image`, with address and size, or `None`. Runner up: the four raw fields.
- **`productID` for the item's id.** Runner up: `sku`, which can't hold a space.

**Implementation skills**: `frappe-app-dev` (`frappe/skills`, `.agents/skills/frappe-app-dev/`) · `code-style` (`frappe/skills`, `.agents/skills/code-style/`)

## Rationale

Reasoning and options: see [rationale.md](rationale.md).

## Feature design

**Data model sketch** (signed off by the engineer): the same four fields on *Books Item* and on the single *Books Store Settings*, in one migration.

| Field | Type | Required | Notes |
|---|---|---|---|
| `share_image` | Data | no | address of the copy, `/files/...`; empty when there is none |
| `share_source` | Data | no | the `store_image`, `banner` or `logo` address it was made from |
| `share_width` | Int | no | pixels |
| `share_height` | Int | no | pixels |

Each record has 0 or 1 copy: a public `File` attached to it, with no field name. No new DocType, link or index.

**State transitions** (worked out from two fields, never stored):

| State | `share_source` | `share_image` | Leaves it when |
|---|---|---|---|
| None needed | empty, and no source | empty | a source appears |
| Missing or old | differs from the source | any | the job runs |
| Ready | equals the source | set | the source changes, or a File is deleted |
| Can't be made, or copy deleted | equals the source | empty | the source changes |

**Files**:
- New: `store/sharing.py`, `templates/store/head_tags.html`, `patches/make_store_share_images.py` (after the model sync), `tests/test_store_sharing.py`.
- Changed: `store/renderer.py`, `pages.py`, `settings.py`, `images.py` (a public copy from bytes, and the File hook); `base.html`, `closed.html`, `not_found.html`; `subscription/address.py`; the Books Item and Books Store Settings JSON and controllers; `hooks.py` (a `daily_long` job), `patches.txt`; `tests/store_site.py` (`without_cart_script` also allows the one facts block).

**API surface** (guest, read only, no new method in `/api`):

| Endpoint or function | Method | Key inputs | Key outputs | Auth | Key errors |
|---|---|---|---|---|---|
| `/sitemap.xml` | GET, HEAD | none | XML, AC-5 | Guest | 404 when not findable |
| `/robots.txt` | GET, HEAD | none | text, AC-6 | Guest | none |
| `sharing.is_findable()` | function | the request, settings | true or false | internal | none |
| `sharing.head(kind, page, ...)` | function | the page's own values | the tag values of AC-2, AC-3, AC-7, AC-8 | internal | none |
| `sharing.json_ld(items)` | function | a list of dicts | safe markup, AC-17 | internal | none |
| `sharing.update_share_images(items, settings)` | job, long queue | item names, and whether the settings too | each copy matches its source | not whitelisted | AC-12 |
| `sharing.update_missing_share_images()` | job, `daily_long`, and once on the long queue | none | AC-13 | not whitelisted | AC-12 |

The two files have no rate limit of their own: they read the kept catalogue and settings, no more work than the home page.

**Value sourcing**:

| Action | Value | Source |
|---|---|---|
| Every tag and address | the store's address | `store.url` from `store_identity` (spec 0041) |
| Robots tag, canonical, facts, Sitemap line | findable or not | `is_findable()`: `root_state()`, `clock.is_managed()`, `primary_host()`, `on_temporary_address()` |
| Item title and description | price with unit | `item_card()["price"]` (`price_text`) |
| Item description | the text | `store_description`, else `store.tagline` |
| Item description, availability | sold out | `limit == 0` on the item page, from live stock |
| Item picture | address and size | the four `share_*` fields and `store_image`, added to the page's existing single `store_description` read |
| Shop picture | address and size | `public_settings()["share_image"]`, from the single's four fields, `banner` and `logo` |
| Facts | price, currency | catalogue `price` (Decimal) and `store.currency` |
| Facts | item picture | catalogue `store_image` through `_image_url` |
| Facts | logo, social links | `store.logo`, `store.social` |
| Sitemap | groups and items | `get_catalogue()` |
| Sitemap | policies | `store.policies` |
| robots.txt | typed text | `frappe.www.robots.get_context` |
| The copy | size | Pillow, from the finished picture |

**Key invariants**:
- No page that must stay out of search is blocked in the store's own robots rules.
- A sitemap address is always one whose page answers 200 without `noindex`, apart from a change in the last minute.
- A share copy is made only from a picture that is already public, never from the private original.
- A copy that doesn't match its source is never shown.
- The job never removes a File row through the File hook.
- Saving, publishing and every page work the same when no copy can be made.

**Security model**: Everything is read only for guests and only repeats what the pages show (spec 0041 AC-20). The jobs can't be called over the API. They read only public files, so no private picture can leak. Metadata, place included, is removed from the copy. No personal data of buyers is involved; the closed page still says nothing about a lock or a payment.

**Configuration required**: none. AC-19 needs a public staging store, a phone with WhatsApp and Instagram, and a Facebook account.

**Critical test scenarios**:
- Happy path: publish an item with a 4 MB photo; the job makes a copy under 300 KB; the item page then has the picture, `Name · TSh 12,000` and the description; verifies **AC-7**, **AC-8**, **AC-9**, **AC-10**, **AC-11**
- States: `/sitemap.xml` and `/robots.txt` in all four rows of the AC-4 table, with HEAD, on a managed site with and without its final address, and from the temporary one; `default` answers as before; verifies **AC-1**, **AC-4**
- Published only: an unpublished, batch or purchase only item is not in the sitemap; a sold out one is; a group whose last item goes leaves too; verifies **AC-5**
- Out of search: closed, search, cart, checkout, order and not found pages have `noindex`, and none is blocked in robots.txt; verifies **AC-2**, **AC-6**
- Addresses: `fbclid`, `?page=1`, `?page=2`, a group named `a/b`, one named `_more`, a name with `&`, and a forged Host on a site with a set address; verifies **AC-3**, **AC-5**
- Typed robots text, from Website Settings and from the site config, with and without the Sitemap line; verifies **AC-6**
- Words: no tagline, no description, no price, sold out, a unit, line breaks, 200 and 201 characters, one long word; verifies **AC-8**
- Pictures: a turned phone photo with a GPS place, a see through PNG, a tiny logo, a WebP, a cut off file (not tried again), a missing file (tried again), one with too many pixels; verifies **AC-10**, **AC-12**
- Races: the photo changed while the job runs; two jobs at once for one item; two photos that differ only in metadata; Redis down or the queue full during a save; a form opened before the job and saved after; a bulk publish where one item fails and rolls back; verifies **AC-11**, **AC-14**
- Deleting: the public photo, one attached to nothing, the copy, the banner with a logo set, an item whose photo another item shares, and a new photo on an unpublished item; verifies **AC-15**
- Locked site: the jobs write nothing and no page fails; the next daily check after unlocking catches up; verifies **AC-12**, **AC-13**
- Permission: a Books User or API caller who sends `share_image` changes nothing; a guest can't call the jobs; verifies **AC-14**
- Facts: the block parses as JSON, matches the page's price and stock, is missing for an item with no price (trail kept), and holds no phone, email or address; a name with `</script>` runs nothing; verifies **AC-16**, **AC-17**, **AC-18**
- Closed: an item's address shows the shop's name and picture, never the item; verifies **AC-7**

## Build plan

Tracer Bullet: one published item goes from its photo to a real WhatsApp preview before anything is widened.

1. **Thin thread**: the migration with the four fields on both doctypes; `sharing.py` with the copy, `update_share_images` for an item, the one job per request and the controller guard; `head_tags.html` with the preview tags on the item page. Send the link on WhatsApp from a public staging store, and look at `X-Robots-Tag` and `/robots.txt` there. Satisfies **AC-7**, **AC-10**, **AC-11**, **AC-14**, **AC-19** (WhatsApp and Frappe Cloud)
2. **Words and pictures everywhere**: home, group, policy and closed pages, the shop's copy, the fallbacks and the full word recipes. Satisfies **AC-7**, **AC-8**, **AC-9**, **AC-11**
3. **Finding**: `is_findable`, the robots tag from one value, canonical addresses, `/sitemap.xml`, `/robots.txt` and the two redirect paths. Satisfies **AC-1** to **AC-6**
4. **Facts**: `json_ld`, the item, trail and shop blocks, and the test helper. Satisfies **AC-16**, **AC-17**, **AC-18**
5. **Upkeep**: bad pictures, the lock, the daily check, the patch for old items, and deleting. Satisfies **AC-12**, **AC-13**, **AC-15**
6. **Proof**: Instagram, Facebook's Sharing Debugger and the Rich Results Test on staging. Satisfies **AC-19**

## Consequences

**Positive**:
- Links shared in chats, where these shops already sell, show the goods and the price.
- Every open store can be found with nothing for the owner to set.
- Spec 0048 can reuse the code that makes smaller pictures.

**Negative / tradeoffs**:
- Apps keep a preview for a long time, so an old chat can show an old price or "Sold out". The store can't refresh it.
- Turning a store off removes it from search only when the search engine visits again, days or weeks later, and coming back takes as long.
- While the store is open, its sitemap replaces Frappe's, so a self hosted site that also has Frappe web pages loses those from its sitemap.
- One more public file for each published item with a photo.
- Prices in the facts are the ones on the item page, so where tax is added at the cart they are before tax.
- A robots text typed by an admin can still block the store; it is respected on purpose.

**Neutral**:
- One migration, one patch, one more daily job.
- The page as sent can now hold a second `<script>` tag, which carries data and runs nothing.

## Follow-up

- [ ] Verify `rarebooks.cc` once as a domain in Google Search Console (you, no code). It covers every shop, and you can submit their sitemaps there.
- [ ] Record here from AC-19: what Frappe Cloud does with `X-Robots-Tag` and `/robots.txt` on both addresses, and how each app drew the preview.
- [x] Amend on build (done 2026-12-26): 0040 AC-5 (the `share_image` key) and AC-9 (the copy goes offline with its source, and the hook looks by address); 0041 AC-4, AC-16, AC-18, AC-19, AC-20; 0042 AC-16 (four more fields and `store_image` in the item read) and AC-17; 0046 AC-18 (a second `<script>` that only holds data). Then `frappe_books/store/AGENTS.md`.
- [ ] Renaming an item changes its address, so links already shared and search results lead to "not available". Decide whether old names should redirect.
- [x] The full size public copies of spec 0040 still carried the photo's metadata, which can include where it was taken. Spec 0048 AC-15 to AC-17 clean them.
- [ ] Deferred: show the owner in Books how a shared link will look; a Google verification field for self hosted shops.
- [ ] Feature 49 docs: how sharing works, why an old chat keeps an old price, and how long search engines take.
