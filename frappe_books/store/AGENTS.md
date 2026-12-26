# store (online store, specs 0040 to 0048)

## Overview

The server side of each shop's public online store: whether it is open, what a guest may read, what an item costs there, the public copies of its pictures, and publishing items in bulk. It also takes a guest's order at checkout and keeps its stock aside, holds the actions staff work orders with in /books, builds what the shop's TikTok and Meta pixels are told, and decides what search engines and shared links show. The home, group, search, item, cart, checkout, order and policy pages are served at the root address once the shop has turned its store on for the first time; no bench flag is involved. Governing specs: [docs/specs/0040-online-store-settings/index.md](../../docs/specs/0040-online-store-settings/index.md), [0041](../../docs/specs/0041-store-home-item-listing/index.md), [0042](../../docs/specs/0042-store-item-page/index.md), [0043](../../docs/specs/0043-store-cart/index.md), [0044](../../docs/specs/0044-store-checkout/index.md), [0045](../../docs/specs/0045-online-orders-in-books/index.md), [0046](../../docs/specs/0046-store-ad-pixels/index.md), [0047](../../docs/specs/0047-store-search-and-sharing/index.md) and [0048](../../docs/specs/0048-store-load-speed/index.md).

## Key files

| File | Owns |
|---|---|
| `settings.py` | `store_is_open`, `public_settings` (the guest view), `store_prices` (many items in two queries; `store_price` for one), `store_url` and the default privacy text |
| `renderer.py` | `StorePage`, the `page_renderer` hook that claims `/`, `/group/`, `/item/`, `/search`, `/cart`, `/checkout`, `/order/`, `/policies/`, `/sitemap.xml` and `/robots.txt` once a store was opened |
| `pages.py` | `root_state`, `store_opened` (whether the store was ever turned on, also in the boot as `books.store_opened`) and the values each page draws |
| `catalogue.py` | The listed items, kept in Redis for a minute, with their price and sold out state; `available_quantities` and `held_quantities`, what online orders keep aside |
| `cart.py` | `quote`, a guest method that answers with the cart drawn as HTML. `build_cart` checks and prices the lines live, for checkout too |
| `checkout.py` | The guest methods `review` (reads only) and `place_order` (the only one that writes): the `agreed` check, refusals and private error logs |
| `fulfilment.py` | What staff do with an order (spec 0045): `order_details`, `mark_paid`, `mark_unpaid`, `keep_longer`, `fulfil`, `change_customer`, `cancel_order`, `cancel_orders`; the hourly `expire_orders`; and `sale_cancelled`, called when an order's invoice is cancelled |
| `locks.py` | `lock_shop`, shared by checkout and the staff actions, and `where`, the private log text of an error |
| `buyer.py` | `read_buyer` (cleans and checks what was typed), `read_phone`, and `customer_for` (the matching or new customer) |
| `orders.py` | Reading an order for its buyer: by request key, and by token for the thank you page |
| `totals.py` | `store_totals`: line amounts, delivery fee, tax and total, as Decimals |
| `../templates/store/` | The page templates and `style.css`, standing alone from Frappe's `web.html`; `cart_script.html` is the store's only script, and includes `checkout_script.html` on `/checkout` |
| `ads.py` | The TikTok and Meta pixels (spec 0046): reading a pasted id, which pages may load one, the events and amounts for each network, and `quietly`, which turns an ad error into no ads |
| `../templates/store/ads_script.html`, `ads_notice.html` | The ad part of `cart_script.html`, included only on a page with ad settings or the notice, and the notice with its opt out on `/policies/privacy` |
| `sharing.py` | What search engines and shared links show (spec 0047): `is_findable`, the sitemap and robots text, `head` (the values of `head_tags.html`), `json_ld`, and the small copies of each picture (the share copy, and since spec 0048 the ones the pages show) in four `PictureSet`s, with two background jobs and their own `File` `on_trash` hook |
| `pictures.py` | Bytes in, bytes out, with no records or files: `make_picture` (the share copy), `make_copies` (the small WebP copies) and `clean`, which takes hidden data out of a photo without encoding it again (spec 0048) |
| `../templates/store/head_tags.html` | The robots, canonical, preview and facts tags, included by `base.html` on every page |
| `images.py` | Clean public copies of private images, and of public ones that hold hidden data (`public_url`, `is_usable`), cleaning up after a rollback (`discard_orphans`), and the `File` `on_trash` hook that takes a deleted copy offline (`on_file_trash`) |
| `items.py` | `set_published`: bulk publish from the Item list |
| `../frappe_books/doctype/books_store_settings/` | The settings single and every rule on its fields, with the rows Books Store Payment Option and Books Store Pickup Point |
| `../frappe_books/doctype/books_online_order/` | The order, a copy of what the buyer agreed to, with its rows Books Online Order Item. Staff can read it and nobody can write it through the API or Desk; after checkout only `fulfilment.py` changes it. Its `sales_invoice` is virtual: the link is stored on the invoice as `online_order` |
| `../frappe_books/doctype/books_item/books_item.py` | `show_in_store`, `store_image`, `store_description` and `store_refusal` (which items can be published) |
| `../../frontend/models/baseModels/StoreSettings/StoreSettings.ts` | The Online Store screen at `/books/online-store` (a `CommonForm`), for Books Manager and System Manager |
| `../tests/test_store_*.py` | Python tests; `store_settings()` and `ready_settings()` in `test_store_settings.py` build the single, and `store_site.py` opens a store that real requests can reach. Staff actions are in `test_online_orders.py`, their pushes in `test_online_order_pushes.py` |

## Commands

```bash
bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_store_settings
```

## Conventions

- Check `store_is_open()` before serving any store content. It is false on a locked site whatever the switch says (AC-4).
- The functions in `settings.py` read without a permission check so Guest can use them, and are not whitelisted on purpose. A guest method decides what it exposes.
- `public_settings()` is a fixed list of keys, pinned by a test. Never add the price list, a location, the fee item, a payment method or the hold hours (AC-5).
- `store_image` is set only by the item's controller, and `show_in_store` is at permission level 1, so only Managers write it. Publish through the controller, never `db.set_value`.
- Copy images only through `images.public_url`, last in `validate`, so a refused save leaves no public copy behind (AC-9).
- The save that turns the store off is never refused over a linked value it leaves as it was. A new check on a linked record goes through `kept_while_turning_off` (AC-3).
- Pages draw only from `public_settings()` and `get_catalogue()`, never `frappe.get_doc` or `frappe.get_list`: the fields the catalogue names are what a guest can see (spec 0041 AC-20). The item page alone adds two reads for its one item: live stock, and one `frappe.db.get_value` of `pages.ITEM_PAGE_FIELDS`: `store_description`, `store_image`, `store_image_medium` and the `share_*` fields (spec 0042 AC-5, AC-16, spec 0047 AC-9, spec 0048 AC-10). The cart reads its items, prices, stock and tax rates live, never from the catalogue, with `frappe.get_all` and `frappe.db` on named fields (spec 0043 AC-4, AC-20).
- Work out what can be sold only in `catalogue.available_quantities`, over every location or at the one you pass, so the holds of online orders count everywhere at once (spec 0041 AC-9, spec 0043 AC-7). A hold is worked out from open orders on every read, with no job, and binds the store only: POS, invoices and stock moves never read it (spec 0044 AC-9, AC-10).
- In `place_order` the shop lock is the first query of a fresh transaction, since MariaDB fixes what a transaction sees at its first plain read. Read and check what the buyer sent before the lock, and never commit or roll back inside `_place`, which would free it. Any answer but `placed` rolls back (spec 0044 AC-8, AC-19).
- Every staff action goes through `fulfilment._act` (`cancel_orders` has its own loop): rights first, then a fresh transaction that takes its locks before the first plain read, in the order shop, order row, items. Only actions that can hold stock again take the shop lock. A deadlock is rolled back and tried once more (spec 0045 AC-7, AC-15).
- `status`, `is_paid` and `hold_until` change only in `fulfilment.py`, by a document save and never `db_set`, since the order's History is read from Frappe's Version rows. The order saves its versions in English, and the History is translated when it is read (spec 0045 AC-25).
- Fulfil sets `invoice.flags.from_online_order`, which keeps the agreed prices and rate 1, and is the only way to link an invoice to an order. Any new pricing step on Books Sales Invoice must skip an invoice with that flag (spec 0045 AC-10, AC-22).
- No amount from the browser is ever stored: `agreed` is only compared with a fresh `build_cart`, and any difference asks the buyer again (spec 0044 AC-6).
- Buyer details never reach a log or the thank you page: `place_order` catches every error itself and logs only its type and line numbers. An order is found by its random token or request key, never by its number (spec 0044 AC-15, AC-20).
- A new item field the pages depend on goes in `catalogue.ITEM_FIELDS`, and any other save that changes the list calls `clear_catalogue()`, which waits for the commit (spec 0041 AC-19). When the rows it keeps change shape, raise the number in `CACHE_KEY`, or rows kept by the old code break pages (spec 0048).
- Read a copy only through `settings.current_copy`, and draw that on a page (`picture`, `logo_picture`, `main_picture`, `banner_copies`), never the full size picture: the facts keep the full one. A page has one `fetchpriority="high"`, never on a lazy picture. `online-store-speed.spec.ts` holds each page to 300 KB before the buyer scrolls (spec 0048 AC-4, AC-10, AC-12, AC-13).
- `renderer.respond` takes a page's `kind`, and only the kinds in `sharing.FINDABLE_KINDS` can be found. Any other page gets `noindex`, so never add that tag in a template. Never block a store page or `/files/` in `ROBOTS_RULES`: a blocked page's `noindex` is never read (spec 0047 AC-2, AC-6).
- The preview tags and facts hold only what the same page already shows a guest, and TikTok's file reads them too (spec 0047 AC-18).
- Only the jobs in `sharing.py` write the fields in `sharing.JOB_FIELDS` (`share_*`, the small copies, their markers and sizes); both controllers put back the stored values on every save. A copy shows only while its set's marker (`share_source`, `logo_source`, `banner_source`) equals the current picture (spec 0047 AC-9, AC-14, spec 0048 AC-9). A new one goes in `omitFields` in `Item.ts` or `StoreSettings.ts` too.
- The copies of one `PictureSet` are written, emptied and checked together. Before a File row goes, leave out every address any set of the record still uses (spec 0048 AC-6, AC-8).
- Raise `pictures.BadPicture` only for a photo that can't be read, since its marker is stored and it is never tried again. Any other error leaves the marker, so the daily job tries again (spec 0048 AC-7).
- A save never makes or waits for a share copy: `sharing.queue_for` queues it after the commit. A flow that commits each row gets one job for the first row and `update_missing_share_images` for the rest, so don't queue a job per record (spec 0047 AC-11).
- Templates turn autoescape on and never use `|safe` on data. The one exception is the facts block, made and escaped only by `sharing.json_ld` (spec 0047 AC-17). A setting that goes into CSS or a link is checked again in `pages.store_identity` (spec 0041 AC-18).
- Store pages are in English only, with strings still in `_()`, and carry no Frappe assets and no running script but `cart_script.html`. That script holds no English and no data: both reach it through `data-` attributes. Its only requests to the shop are POSTs without cookies: to `quote` on `/cart`, and to `review` and `place_order` on `/checkout`. While a pixel is set, its ad part also adds the two networks' own files, late (spec 0041 AC-17, spec 0042 AC-17, spec 0043 AC-19, spec 0044 AC-23, spec 0046 AC-6, AC-18).
- The cart lives in the buyer's `localStorage` under `books_store_cart_v1`, item names and whole quantities only. `books_store_seen_v1` holds the prices they last saw, and `books_store_fulfil_v1` their delivery or pickup choice. `books_store_order_key_v1` holds the key that makes a repeated try the same order; it is removed only once the order is placed or the buyer starts a new one (spec 0044 AC-13). Cart and checkout share these shapes, and nothing in them is trusted: check price and stock again on the server. What the buyer types is never saved in the browser.
- A page may load a pixel only through `pages.with_ads`: home, group, item and cart, and `/checkout` once an order is placed and the form is out of the page. Never the order or search page, since a pixel sends the page's address, and never for a signed in user, since the store shares its address with /books (spec 0046 AC-4, AC-10).
- TikTok's file also reports by itself the text and link address of what a buyer presses. So no page that may load a pixel links to an order or shows what a buyer typed about themselves (spec 0046 AC-7).
- Build anything for the networks on the server, through `ads.quietly`, and in `place_order` only after the retry loop, so an ad error can never undo or hold up an order (spec 0046 AC-16). Read ids through `ads.checked_ids`, never the raw setting (AC-17). The id patterns are written again in `StoreSettings.ts`: change both sides together.
- `books_store_no_ads_v1` in `localStorage` holds the buyer's choice to turn ad tracking off, and `books_store_purchase_v1` a Purchase not yet told to every network. Check `allowed()` before you load or send anything, and pass a changed choice on to a file already in the page (spec 0046 AC-5, AC-12).
- The only stock number a guest may get is the buy limit from `pages.item_limit`, never a count above 5 (spec 0042 AC-5, spec 0043 AC-7).
- `MAX_LINE_QTY` (`pages.py`) and `MAX_CART_LINES` (`cart.py`) are written again in `cart_script.html`: change both sides together.
- `store_totals` repeats the tax rule of `../accounting/invoice.py`, which reads whole documents and so can't serve a guest. A change to one goes in both; a test keeps them in step (spec 0043 AC-12, AC-20).
- A new store path goes in `renderer.SECTIONS` and `open_page`, and in the redirect paths of `../subscription/address.py`. Read names from it with `raw_segments` and `decoded`, not `request.path` (spec 0041 AC-11, AC-16).

## Gotchas

- Neither ad network's currency list has TZS. For a currency a network doesn't take, amounts go to it in US dollars at the shop's own `usd_rate`, and with no rate the event carries no amount. Add a currency to `ads.py` only once the network's Test events tool shows it is taken (spec 0046 AC-9).
- Answer a missing store page with the store's own 404 page, never Frappe's: Frappe remembers a 404 by address, so the page would stay missing.
- Frappe keeps a file's bytes while any File row has the same content hash, and the private original always does. So a rolled back or deleted public copy needs `discard_orphans` or `on_file_trash` to leave the disk. A rollback to a savepoint runs no callbacks: call `discard_orphans()` yourself, as `items.py` does.
- Frappe adds a second File row for a logo or banner copy (an Attach Image field), but not for `store_image` (a Data field).
- The first save that turns a store on clears the site's cache after the commit, since Frappe keeps each user's boot and a remembered 404 has no expiry. A test or script that writes `store_ever_opened` straight to the database must clear it itself.
- Never name a new public File after the shop's own. Frappe keeps `#`, `%`, `?` and `\` in `file_name` but writes `_` on disk, so it misses that the name is taken and writes over the first file. Use a prefix and random characters, as `public_url` does (spec 0048 AC-15).
- Equal pictures share one public URL, so check for other File rows before you delete any bytes. Two jobs at once can still lose the file; for share copies, the daily job makes it again.
- The `File` `on_trash` hooks run in order, `sharing.on_file_trash` before `images.on_file_trash`, since the first needs the record to still name the picture (spec 0047 AC-15).
- A background job keeps what `clock.is_locked()` first read. A long job that must stop at a lock reads the subscription fresh, as `sharing._is_locked` does.
- Pillow's modes don't tell the whole story: an `RGB` or `L` PNG can still hold a see through colour (`has_transparency_data`), and 16 bit grey is cut off at white unless it is scaled first.
- A deleted item copy is made again only with a new image or a new publish, never on an unrelated save.
- Frappe cleans a text value that holds an HTML tag after `validate`, so tags vanish and `&` is stored as `&amp;`. `store_description` refuses tags for this reason; don't switch to `ignore_xss_filter`, since Desk's report view shows Small Text unescaped.
- Singles read with `get_singles_dict` come back as text: use `cint` or `rounded` before you test or return them.
- Frappe casts nothing before `validate`, so an API caller's `"0"` reads as on. `cast_values` in the settings controller handles this for the single and its rows.

_Drafted by /sync from the introducing change, worth a quick human pass._
