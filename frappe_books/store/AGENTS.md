# store (online store, specs 0040 to 0043)

## Overview

The server side of each shop's public online store: whether it is open, what a guest may read, what an item costs there, the public copies of its pictures, and publishing items in bulk. The home, group, search, item, cart and policy pages are served at the root address behind the `books_store_preview` bench flag; checkout (spec 0044) is not built. Governing specs: [docs/specs/0040-online-store-settings/index.md](../../docs/specs/0040-online-store-settings/index.md), [0041](../../docs/specs/0041-store-home-item-listing/index.md), [0042](../../docs/specs/0042-store-item-page/index.md) and [0043](../../docs/specs/0043-store-cart/index.md).

## Key files

| File | Owns |
|---|---|
| `settings.py` | `store_is_open`, `public_settings` (the guest view), `store_prices` (many items in two queries; `store_price` for one), `store_url` and the default privacy text |
| `renderer.py` | `StorePage`, the `page_renderer` hook that claims `/`, `/group/`, `/item/`, `/search`, `/cart` and `/policies/` once a store was opened, and `/checkout`, which answers with the store's 404 until spec 0044 |
| `pages.py` | `root_state`, the bench flag (`preview_on`) and the values each page draws |
| `catalogue.py` | The listed items, kept in Redis for a minute, with their price and sold out state |
| `cart.py` | `quote`, the only method a guest can call: it answers with the cart drawn as HTML. `build_cart` checks and prices the lines live, and checkout (spec 0044) must call it too |
| `totals.py` | `store_totals`: line amounts, delivery fee, tax and total, as Decimals |
| `../templates/store/` | The page templates and `style.css`, standing alone from Frappe's `web.html`; `cart_script.html` is the store's only script |
| `images.py` | Public copies of private images (`public_url`, `is_usable`), cleaning up after a rollback (`discard_orphans`), and the `File` `on_trash` hook that takes a deleted copy offline (`on_file_trash`) |
| `items.py` | `set_published`: the only whitelisted method here for staff, bulk publish from the Item list |
| `../frappe_books/doctype/books_store_settings/` | The settings single and every rule on its fields, with the rows Books Store Payment Option and Books Store Pickup Point |
| `../frappe_books/doctype/books_item/books_item.py` | `show_in_store`, `store_image`, `store_description` and `store_refusal` (which items can be published) |
| `../../frontend/models/baseModels/StoreSettings/StoreSettings.ts` | The Online Store screen at `/books/online-store` (a `CommonForm`), for Books Manager and System Manager |
| `../tests/test_store_*.py` | Python tests; `store_settings()` and `ready_settings()` in `test_store_settings.py` build the single, and `store_site.py` opens a store that real requests can reach |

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
- Pages draw only from `public_settings()` and `get_catalogue()`, never `frappe.get_doc` or `frappe.get_list`: the fields the catalogue names are what a guest can see (spec 0041 AC-20). The item page alone adds two reads for its one item: live stock, and `store_description` with `frappe.db.get_value` (spec 0042 AC-5, AC-16). The cart reads its items, prices, stock and tax rates live, never from the catalogue, with `frappe.get_all` and `frappe.db` on named fields (spec 0043 AC-4, AC-20).
- Work out what can be sold only in `catalogue.available_quantities`, over every location or at the one you pass, so held orders (spec 0044) count everywhere at once (spec 0041 AC-9, spec 0043 AC-7).
- A new item field the pages depend on goes in `catalogue.ITEM_FIELDS`, and any other save that changes the list calls `clear_catalogue()`, which waits for the commit (spec 0041 AC-19).
- Templates turn autoescape on and never use `|safe` on data. A setting that goes into CSS or a link is checked again in `pages.store_identity` (spec 0041 AC-18).
- Store pages are in English only, with strings still in `_()`, and carry no Frappe assets and no script but `cart_script.html`. That script holds no English and no data: both reach it through `data-` attributes. Its only network request is the POST to `quote`, on `/cart` alone and without cookies (spec 0041 AC-17, spec 0042 AC-17, spec 0043 AC-19).
- The cart lives in the buyer's `localStorage` under `books_store_cart_v1`, item names and whole quantities only. `books_store_seen_v1` holds the prices they last saw, and `books_store_fulfil_v1` their delivery or pickup choice. The three shapes are a contract with checkout (spec 0044), and nothing in them is trusted: check price and stock again on the server.
- The only stock number a guest may get is the buy limit from `pages.item_limit`, never a count above 5 (spec 0042 AC-5, spec 0043 AC-7).
- `MAX_LINE_QTY` (`pages.py`) and `MAX_CART_LINES` (`cart.py`) are written again in `cart_script.html`: change both sides together.
- `store_totals` repeats the tax rule of `../accounting/invoice.py`, which reads whole documents and so can't serve a guest. A change to one goes in both; a test keeps them in step (spec 0043 AC-12, AC-20).
- A new store path goes in `renderer.SECTIONS` and `open_page`, and in the redirect paths of `../subscription/address.py`. `/checkout` is in `SECTIONS` only, so spec 0044 adds the other two. Read names from it with `raw_segments` and `decoded`, not `request.path` (spec 0041 AC-11, AC-16).

## Gotchas

- Answer a missing store page with the store's own 404 page, never Frappe's: Frappe remembers a 404 by address, so the page would stay missing.
- Frappe keeps a file's bytes while any File row has the same content hash, and the private original always does. So a rolled back or deleted public copy needs `discard_orphans` or `on_file_trash` to leave the disk. A rollback to a savepoint runs no callbacks: call `discard_orphans()` yourself, as `items.py` does.
- Frappe adds a second File row for a logo or banner copy (an Attach Image field), but not for `store_image` (a Data field).
- Clear the site's cache after changing `books_store_preview`: Frappe keeps each user's boot, and a remembered 404 has no expiry.
- Equal pictures share one public URL, so check for other File rows before you delete any bytes.
- A deleted item copy is made again only with a new image or a new publish, never on an unrelated save.
- Frappe cleans a text value that holds an HTML tag after `validate`, so tags vanish and `&` is stored as `&amp;`. `store_description` refuses tags for this reason; don't switch to `ignore_xss_filter`, since Desk's report view shows Small Text unescaped.
- Singles read with `get_singles_dict` come back as text: use `cint` or `rounded` before you test or return them.
- Frappe casts nothing before `validate`, so an API caller's `"0"` reads as on. `cast_values` in the settings controller handles this for the single and its rows.

_Drafted by /sync from the introducing change, worth a quick human pass._
