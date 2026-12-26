# 0040. Online store settings

**Date**: 2026-12-14
**Status**: Accepted

Amended by: specs [0046](../0046-store-ad-pixels/index.md) (2026-12-25: `public_settings()` also returns the two pixel ids, and the default privacy text says nothing about pixels), [0047](../0047-store-search-and-sharing/index.md) (2026-12-26: `public_settings()` also returns `share_image`, and a deleted picture takes its small share copy with it, in AC-9) and [0048](../0048-store-load-speed/index.md) (2026-12-26: `public_settings()` also returns `logo_small` and `banner_copies`, and every picture the store shows is free of hidden data, public ones too, in AC-9). The text below already reflects them.

Decision history (context, options and reasoning) lives in [rationale.md](rationale.md).

## Summary

This spec adds the place in Books where a Books Manager sets up and turns on the shop's public online store. It is a new Online Store screen backed by one new settings record (a Frappe single, a DocType with exactly one record), plus a Managers only "Show on online store" check on each Item. Every later store feature (41 to 48) reads what it needs from here: whether the store is open, which items are published, the price to show, how buyers pay and receive goods, and a fixed list of the fields a guest may ever see. Nothing is public until a Manager turns the store on, and a locked site always counts as closed.

## Requirements

**User stories**:
- As a shop owner (Books Manager), I want one screen where I name my store, add my logo, banner and colour, and say how buyers pay and get their goods, so I can open an online store without help.
- As a Books Manager, I want to publish many items at once from the Item list and see which ones were skipped and why.
- As a Books Manager, I want the store to stay hidden until I turn it on, and to be able to turn it off at any moment.
- As a shop staff member without the Manager role, I want to be stopped by the server if I try to change store settings or publish items, so only the owner decides what goes public.
- As the builder of the later store pages, I want one function that says whether the store is open and one that gives exactly the fields a guest may read, so no page ever leaks a cost, an account or an unpublished item.

**Acceptance criteria**:
- **AC-1**: A new single **Books Store Settings** and a child table **Books Store Payment Option** exist with the fields in *Data model sketch*. Only Books Manager and System Manager have any permission on Books Store Settings (read, write). A Books User or Books Cashier who loads or saves it, or calls any method in this spec, gets Frappe's `PermissionError` from the server.
- **AC-2**: /books has an **Online Store** screen, reached from the sidebar (shown only to users who can read Books Store Settings) at route `/online-store`. It groups the fields into the sections General, Look, Delivery and pickup, Payments, Contact, Policies. It saves on its own, without the Settings dialog's reload prompt, and shows the standard missing field marks and server errors. At 375 px wide it has no sideways scroll, and the payment options table opens each row in the row editor.
- **AC-3**: `store_enabled` turns the store on and off. Saving with it on is refused while any of these is missing or unusable, and the message names the field: `store_name`; `whatsapp_number`; a way to pay (at least one enabled payment option row, or `pay_on_delivery` with `pay_on_delivery_method`); at least one of `offer_delivery` and `offer_pickup`; `delivery_location` when delivery is offered and Books Accounting Settings `enable_inventory` is on (the field is hidden with `depends_on` when inventory is off); at least one enabled pickup point when pickup is offered. Turning the store off is always allowed and keeps every other value: the save that turns it off skips the checks on linked values it leaves as they were, since those records may have changed (the fee item of AC-12, the price list of AC-16, the pickup locations of AC-23). A value picked in that same save is still checked, and the next save checks them all again.
- **AC-4**: `frappe_books.store.settings.store_is_open()` returns true only when `store_enabled` is on and `subscription.clock.is_locked()` is false. A locked hosted site therefore counts as closed whatever the switch says, and opens again by itself when the lock lifts. No later feature may serve store content without this check. On a site whose single has never been saved it returns false, never an error. Order time checks that linked records are still usable belong to spec 0044 (see Follow-up).
- **AC-5**: `frappe_books.store.settings.public_settings()` returns a dict with exactly these keys and nothing else: `store_name`, `logo`, `banner`, `brand_color`, `whatsapp_number`, `phone`, `email`, `contact_address`, `instagram_url`, `tiktok_url`, `facebook_url`, `offer_delivery`, `delivery_fee`, `offer_pickup`, `pickup_points` (a list of `{key, label, address, opening_hours}` for enabled rows only, in row order, where `key` is the row's `name`), `pay_on_delivery`, `payment_options` (a list of `{label, instructions}` for enabled rows only, in row order), `delivery_policy`, `return_policy`, `privacy_policy`, `store_tagline`, `store_url`, `currency`, `tiktok_pixel_id`, `meta_pixel_id` (spec 0046 AC-17), `share_image` (the picture a shared link may show, as `{url, width, height}`, or null; spec 0047 AC-9), `logo_small` (the address of the small logo, or null) and `banner_copies` (`{small, large, width, height}`, or null), both null unless they were made from the current picture (spec 0048 AC-14). It never returns `usd_rate`, `price_list`, `delivery_location`, any pickup point `location`, `delivery_fee_item`, any `payment_method`, `pay_on_delivery_method`, `hold_hours`, the four stored `share_*` fields or the two markers `logo_source` and `banner_source`. A test pins the exact key set; a later spec that adds a public key (0041, 0046, 0047, 0048) changes that test on purpose. `store_is_open()` and `public_settings()` are plain Python functions, not whitelisted: spec 0041's guest methods call them. Both read with `frappe.db.get_singles_dict("Books Store Settings")` (no permission check, so they work for Guest) and the payment option rows with `frappe.get_all(..., ignore_permissions)`; they never call `frappe.get_doc` as the guest.
- **AC-6**: Books Item has a new check `show_in_store` (label "Show on online store") at permission level 1, the level only Books Manager and System Manager write (as for `income_account`). Books Users and Cashiers can't see it at all (Frappe strips level 1 fields from their reads, so the Published column and filter don't show for them); a value they send is not stored (Frappe resets it to the stored value), and the bulk method refuses them with `PermissionError`. The server set changes of AC-7 and AC-9 still happen when a Books User saves an item: the controller sets `show_in_store` and `store_image` after Frappe's level reset, and the image copy creates its File with `ignore_permissions`. Publishing is allowed while the store is off, so a shop can prepare before opening. A duplicate of a published item starts unpublished (`no_copy`).
- **AC-7**: An item may have `show_in_store` on only when its `item_usage` is Sales or Both; products and services both qualify. An item with `has_batch` or `has_serial_number` on can't be published in this first version (the store can't pick a batch or serial number at checkout); the refusal says "Items with batches or serial numbers can't be shown on the online store yet." Publishing an item that doesn't sell is refused with "Only items that are sold can be shown on the online store." If a published item's `item_usage` is changed to Purchases (or batch or serial tracking is turned on), the save goes through, the server clears `show_in_store`, and an orange message says "{0} was taken off the online store because it is no longer sold."
- **AC-8**: The Item list has a **Published** column and filter (`show_in_store`), and **Publish on store** and **Remove from store** actions on the selected rows. They call `frappe_books.store.items.set_published(items, publish)`, which checks the role first (`frappe.only_for`), then refuses more than 500 item codes, drops duplicates, and saves each item through its controller (so AC-7 and AC-9 apply) inside a savepoint of its own: an item that fails rolls back to its savepoint and is skipped, and one commit at the end keeps the rest. A missing item is skipped with "Not found". An item already in the asked state is neither changed nor skipped. A site lock refusal aborts the whole call. It returns `{changed, skipped: [{item, reason}]}`, where `reason` is the translated validation message with HTML stripped. The screen sends a selection in batches of 50, so big pictures never run past the web request's time limit; if a batch fails, the ones before it are saved, the screen shows the error and what was changed, and the selection stays for another try. The screen shows the count changed and lists each skipped item with its reason.
- **AC-9**: Guests can load every store image. When `logo` or `banner` is saved, or an item with an `image` is published or has its image changed while published, the server makes a **public copy** of the file (a new public File attached to the same record), keeps the original private file untouched, and stores the public URL: in `logo` or `banner` itself for the settings, and in the item's read only `store_image`. Clearing the image clears the copy's field. The copy runs in `validate`, inside the save's transaction, so a refused save rolls back and leaves no File behind and the stored value is already public. It runs only when the value changed from `get_doc_before_save()` (or on the first publish), and the copy holds no hidden photo data, such as the place a photo was taken (spec 0048 AC-16). A file that is already public (`is_private` 0) is kept as is only when it has nothing hidden in it; otherwise the store uses a clean copy and leaves the shop's own file alone (spec 0048 AC-15). A copy never takes the name of its source, but `store-` and 16 random characters, so it can't land on another file. The original is read with `File.get_content()`. The type is checked by content: JPEG, PNG and WebP only (SVG refused), at most 5 MB, a store limit below the site's own upload limit. The copy is a new public File with `attached_to_doctype` and `attached_to_name` set and `attached_to_field` left empty, so it never clashes with the private upload. Any failure refuses the save with "The image could not be prepared for the online store.", led by the field's label (Logo or Banner) in the settings. An item may be published with no image, and while `store_image` is empty the store shows a placeholder. After a save, the screen takes the saved values from the server's answer, so it never keeps the private URL it uploaded. Deleting a public copy's File takes a wrong picture offline: it clears the field that shows it (`logo`, `banner` or `store_image`) and removes the bytes once committed, even though the private original shares them, unless another record still shows the same picture. The small copies made from it (the share copy, and those the pages show, spec 0048 AC-8) go offline too: that hook runs first and finds its records by address, whatever the File is attached to (spec 0047 AC-15). The item's copy is made again only with a new image or when the item is published again, never on an unrelated save. An item refuses a new private `image` its user may not read, so a Manager publishing it later never makes someone else's picture public.
- **AC-10**: `brand_color` is stored as `#RRGGBB` in lowercase; the server turns `#RGB` into that form and refuses anything else (including `rgba(...)`). The server refuses a colour whose contrast with white text is below 4.5 to 1 (the WCAG relative luminance formula) with "Pick a darker colour so white text on it stays readable." Empty means the default `#1F2937`.
- **AC-11**: While the hidden check `prefilled` is off, the screen's preview fills `store_name` from Books Print Settings `company_name` and `logo` from Print Settings `logo` (through the public copy of AC-9 on save), and `privacy_policy` with a default text in the site's language (System Settings `language`, else `en`), never the language of the Manager who opens the screen, each only where the field is empty, and the logo only when the store can show it (AC-9). The preview shows the Print Settings logo by its private URL, which a Manager can load; the public copy is made on save (AC-9). The first save sets `prefilled`, so the values, the privacy text included, are stored and never follow Print Settings or a later language change again. The default privacy text says the shop collects the buyer's name, phone number and delivery address to handle the order and contacts them by WhatsApp or phone; it says nothing about ad pixels, since the privacy page draws that notice live while a pixel is set (spec 0046 AC-13, AC-15).
- **AC-12**: Delivery and pickup: `delivery_fee` is a Currency of 0 or more in the site currency. When `offer_delivery` is on and `delivery_fee` is above 0, `delivery_fee_item` is required and must be a Service item whose `item_usage` is Sales or Both (the fee is billed as that item, so it posts to the item's income account when spec 0045 fulfils an order). The fee item must also not track stock (`track_item` off). Pickup points are AC-23. These checks, and those of AC-13 on linked payment methods, run again on every save, store on or off, so a fee item later changed to Purchases is caught at the next save. The one exception is the fee item on the save that turns the store off (AC-3).
- **AC-13**: Payment options: each row needs `label` (at most 60 characters), `instructions` (at most 500) and `payment_method` (a Books Payment Method). Two rows with the same label, ignoring case and spaces at the ends, are refused with "Payment option {0} is listed more than once." `pay_on_delivery` on requires `pay_on_delivery_method`. Each linked method must still exist when the settings are saved. The linked methods are what spec 0045 records a payment under when staff mark an order paid.
- **AC-14**: Contact: `whatsapp_number` is stored as digits with the country code (spaces, dashes, brackets and a leading plus are stripped); it must be 8 to 15 digits and must not start with 0, so "0712 345 678" is refused with "Enter the number with its country code, for example 255712345678."; `email` must be a valid email; `instagram_url`, `tiktok_url` and `facebook_url` must be `https://` addresses on `instagram.com`, `tiktok.com` and `facebook.com` (or a `www.` subdomain of each) with a path after the host; `http://` is upgraded to `https://`, and the host is lowercased. `contact_address` and each social link are at most 500 characters. Each bad value is refused with a message at its field.
- **AC-15**: `hold_hours` is a whole number from 1 to 336, default 48. It is the time an unpaid, unfulfilled online order holds its items before spec 0045's release job frees them.
- **AC-16**: `price_list` is optional and shown only while Accounting Settings `enable_price_list` is on. It must be an enabled selling Books Price List when saved. `frappe_books.store.settings.store_price(item)` returns a `Decimal` rounded with `accounting/money.py` in the site currency, for one stock unit of the item, as entered (tax inclusive or not exactly as the item rate is today; spec 0044 works out tax at checkout). It uses the list's row for the item when price lists are on and the list is still enabled and selling at call time; otherwise the item's `rate`. If the list is later disabled, saving the store settings shows an orange message "Price list {0} is disabled, so the store shows item rates."
- **AC-17**: Stock by location. Buyers never see a Books Location name. The listing and item page show stock as the total across all locations until the buyer picks a pickup point; from then on (in the cart, spec 0043, and at checkout, spec 0044) each item shows whether that point's location has the quantity, and checkout refuses what it lacks. A pickup order holds and sells its stock at the chosen point's location, and staff can't switch it (spec 0045), because the buyer was promised that place. A delivery order holds its stock at `delivery_location`, and staff may pick another location when fulfilling (spec 0045); the buyer never sees which. With inventory off there is no stock check and no location is needed.
- **AC-18**: `delivery_policy`, `return_policy` and `privacy_policy` are plain Small Text fields of at most 5000 characters each. The store renders them as escaped text with line breaks kept; no HTML from them ever reaches a guest.
- **AC-19**: `store_url` is a virtual property (never stored, ignored when the client sends it) that the screen shows read only with Copy and Open buttons: `https://` plus `subscription.address.primary_host()` on a hosted site (`clock.is_managed()`); on a hosted site with no primary host yet it is empty and the screen shows "Your store address is not ready yet"; on a site that isn't hosted it is `frappe.utils.get_url()`.
- **AC-20**: Books Store Settings has change tracking on, so its version history shows who changed what and when. Turning the store on or off sends the PostHog event `store_enabled` or `store_disabled` through `track` in `src/utils/analytics.ts`, with no properties beyond the kind, only after a save this user made succeeds and changed `store_enabled`. A failed save, another user's change and a lock change send nothing.
- **AC-21**: Every label, message and default text is translatable (`_()` in Python, `t` in TS and Vue) and gets Swahili translations with the rest of /books (spec 0033).
- **AC-22**: `store_tagline` (Data, at most 140 characters, optional) is a short line about the shop that spec 0041 shows under the name and spec 0047 uses as the store description.
- **AC-23**: Pickup points are rows of the child table **Books Store Pickup Point**: `label` (at most 60 characters, shown to buyers, unique per table ignoring case and spaces at the ends), `address` (required, at most 500), `opening_hours` (optional, at most 200), `location` (a Books Location, required when inventory is on for each enabled point while pickup is offered, since only those hold an order's stock; each location at most once in the table) and `enabled` (default 1). A buyer facing name and address are typed by the shop, so a warehouse can stay hidden simply by having no row. When only one point is enabled, the store picks it for the buyer. Removing or disabling a point never changes an order already placed (spec 0044 copies the label and address onto the order).

## Decision

**Chosen option**: Option 2: a dedicated store settings single with its own screen, and the publish flag on Books Item.

Books Store Settings (a new single with a payment options child table) holds the store's setup, shown on a new Online Store screen; `show_in_store` at permission level 1 on Books Item marks what is published; a small `frappe_books/store/` module gives later features `store_is_open`, `public_settings` and `store_price`.

**Implementation skills**: `frappe-app-dev` (`frappe/skills`, `.agents/skills/frappe-app-dev/`) · `vue-best-practices` (`vuejs-ai/skills`, `.agents/skills/vue-best-practices/`) · `playwright-best-practices` (`currents-dev/playwright-best-practices-skill`, `.agents/skills/playwright-best-practices/`)

## Rationale

Reasoning and options: see [rationale.md](rationale.md).

## Feature design

**Data model sketch**:

*Books Store Settings* (single, new, `track_changes: 1`; permissions: Books Manager and System Manager read and write, nobody else)

| Field | Type | Required | Notes |
|---|---|---|---|
| `store_enabled` | Check | no | Turn on rules in AC-3 |
| `store_url` | Data, virtual, read only | no | AC-19, never saved |
| `store_name` | Data (140) | to turn on | Prefill AC-11 |
| `store_tagline` | Data (140) | no | AC-22 |
| `prefilled` | Check, hidden | no | Set on first save (AC-11) |
| `logo`, `banner` | Attach Image | no | Hold the public copy's URL (AC-9) |
| `brand_color` | Color | no | `#rrggbb`, contrast rule AC-10, default `#1F2937` |
| `price_list` | Link Books Price List | no | `depends_on` price lists on (AC-16) |
| `delivery_location` | Link Books Location | when delivery is on and inventory is on | `depends_on` delivery and inventory on (AC-17) |
| `offer_delivery`, `offer_pickup` | Check | one to turn on | AC-3, AC-12 |
| `delivery_fee` | Currency | no, 0 or more | `depends_on` `offer_delivery` |
| `delivery_fee_item` | Link Books Item | when delivery with a fee | Service item, sold, no stock tracking (AC-12) |
| `pickup_points` | Table Books Store Pickup Point | one enabled row when pickup is on | AC-23 |
| `pay_on_delivery` | Check | no | Label "Pay on delivery or pickup" |
| `pay_on_delivery_method` | Link Books Payment Method | when `pay_on_delivery` | |
| `payment_options` | Table Books Store Payment Option | a way to pay to turn on | AC-13 |
| `whatsapp_number` | Data, options Phone | to turn on | Digits only once saved (AC-14) |
| `phone` | Data, options Phone | no | |
| `email` | Data, options Email | no | |
| `contact_address` | Small Text | no | |
| `instagram_url`, `tiktok_url`, `facebook_url` | Data | no | Host rule AC-14 |
| `hold_hours` | Int | yes, default 48 | 1 to 336 (AC-15) |
| `delivery_policy`, `return_policy`, `privacy_policy` | Small Text | no | 5000 characters max, plain text (AC-18) |

*Books Store Payment Option* (child table, new, `istable: 1`; rows open in the row editor)

| Field | Type | Required | Notes |
|---|---|---|---|
| `label` | Data (60) | yes | Shown to buyers; unique per table ignoring case |
| `instructions` | Small Text | yes | 500 max, shown to buyers (for example "Lipa Namba 123456, Kilima Hardware") |
| `payment_method` | Link Books Payment Method | yes | Private: used by spec 0045 to record the payment |
| `enabled` | Check | no, default 1 | Disabled rows are kept but never shown |

*Books Store Pickup Point* (child table, new, `istable: 1`; rows open in the row editor)

| Field | Type | Required | Notes |
|---|---|---|---|
| `label` | Data (60) | yes | Shown to buyers; unique per table ignoring case |
| `address` | Small Text | yes | 500 max, shown to buyers |
| `opening_hours` | Data (200) | no | Shown to buyers, for example "Mon to Sat, 8:00 to 18:00" |
| `location` | Link Books Location | when inventory is on, for an enabled point while pickup is offered | Private; each location once per table |
| `enabled` | Check | no, default 1 | |

*Books Item* (changed)

| Field | Type | Notes |
|---|---|---|
| `show_in_store` | Check, permlevel 1, `in_list_view`, `in_standard_filter` | AC-6, AC-7 |
| `store_image` | Data, read only, hidden in the form | Public copy URL of `image` (AC-9) |

Relationships: Books Store Settings 1 to N Books Store Payment Option and 1 to N Books Store Pickup Point (each N to 1 Books Location); payment option N to 1 Books Payment Method; settings N to 1 Books Price List, Books Location, Books Item (fee) and Books Payment Method (pay on delivery). No unique index is needed beyond the controller's label check. Frappe's link checks stop deleting a price list, location, item or payment method the settings point to.

**State transitions**: store: off ⇄ on (on only through AC-3's checks). Open = on and not locked (AC-4); the lock is driven by spec 0005, never by this screen. Item: not published ⇄ published (Managers only; cleared by the server when the item stops selling).

**API surface**:

| Endpoint | Method | Key inputs | Key outputs | Auth | Key errors |
|---|---|---|---|---|---|
| `/api/v2/document/Books Store Settings/Books Store Settings` | GET, PUT | the single's fields | the saved doc (the screen replaces its copy with it, AC-9) | Books Manager, System Manager | 403 PermissionError, 417 ValidationError (AC-3, AC-10, AC-12 to AC-16), 409 stale `modified`, 403 SiteLockedError on a locked site |
| `frappe_books.frappe_books.doctype.books_store_settings.books_store_settings.preview` (`run_doc_method`) | POST | the unsaved single | filled `store_name`, `logo`, `privacy_policy` while `prefilled` is off | same | 403 |
| `frappe_books.store.items.set_published` | POST | `items: list[str]` (1 to 500), `publish: bool` | `{changed: int, skipped: [{item, reason}]}` | Books Manager, System Manager, checked first | 403 PermissionError, 417 when more than 500 items |
| `/api/v2/document/Books Item/<code>` | PUT | `show_in_store`, `image`, `item_usage` | the saved item | as today; permlevel 1 for `show_in_store` | 417 not sold (AC-7), image copy failure (AC-9) |
| `frappe_books.store.settings.store_is_open()` | Python only | none | bool | internal | none |
| `frappe_books.store.settings.public_settings()` | Python only | none | dict of AC-5 keys | internal; callers expose it to guests (spec 0041) | none |
| `frappe_books.store.settings.store_price(item)` | Python only | item code | Decimal rate | internal | none |

**Value sourcing**:

| Action | Value produced / displayed | Source |
|---|---|---|
| Turn on (AC-3) | Inventory on or off | Books Accounting Settings `enable_inventory`, as the Settings dialog reads it today |
| Open check (AC-4) | Locked | `frappe_books.subscription.clock.is_locked()` (spec 0005) |
| Public settings (AC-5) | `currency` | Books System Settings `currency` |
| Public settings (AC-5) | Payment option text | Enabled `payment_options` rows, `label` and `instructions` only |
| Prefill (AC-11) | Store name, logo | Books Print Settings `company_name`, `logo` |
| Prefill (AC-11) | Privacy text | A translated default string in `store/settings.py`, rendered with `_(text, lang=...)` in the site's language: `frappe.get_system_settings("language")`, else `en`. Not `frappe.local.lang`, which is the signed in user's language. Stored on first save |
| Prefill (AC-11) | Never prefilled before | The hidden `prefilled` check |
| Public settings (AC-5) | Read as Guest | `frappe.db.get_singles_dict` and `frappe.get_all(..., ignore_permissions)` for the rows |
| Store address (AC-19) | URL | `subscription.address.primary_host()` on a hosted site (`clock.is_managed()`), empty until it exists; else `frappe.utils.get_url()` |
| Store price (AC-16) | Price list rate | Books Price List Item row for (`price_list`, item), as `commerce/pricing.py` reads it; else Books Item `rate`; per stock unit, site currency, `accounting/money.py` rounding |
| Image copy (AC-9) | Public URL | The new public `File` doc's `file_url` |
| Delivery fee posting (AC-12) | Income account | `delivery_fee_item`'s `income_account`, read by spec 0045 |
| Mark paid (spec 0045) | Payment account | The row's `payment_method`, or `pay_on_delivery_method` |
| Hold release (spec 0045) | Hours | `hold_hours` |
| Delivery order location (spec 0045) | Location to hold and fulfil from | `delivery_location`, staff may change it |
| Pickup order location (specs 0044, 0045) | Location to hold and fulfil from | The chosen pickup point row's `location`, fixed |
| Stock at a pickup point (specs 0043, 0044) | Available quantity | Stock of the point's `location` only |
| Stock before a point is chosen (spec 0041) | Available quantity | Sum across all locations |
| Bulk result (AC-8) | Skip reason | The translated message of the validation error raised for that item |
| Turn on event (AC-20) | Event name | Client compares the saved `store_enabled` with the loaded value after a successful save |

**Key invariants**:
- Store on implies: name, WhatsApp number, a way to pay, a delivery or pickup option, and a default location when inventory is on (AC-3).
- `show_in_store` on implies `item_usage` in Sales or Both, and no batch or serial tracking (AC-7).
- Any URL a guest gets for an image points at a public File; no private file URL is ever in `public_settings()` or `store_image` (AC-9).
- `public_settings()` keys are exactly the AC-5 list (AC-5).
- Open implies on and not locked (AC-4).

**Security model**: Books Store Settings is readable and writable only by Books Manager and System Manager. `show_in_store` sits at permission level 1 on Books Item, so only those roles write it; `set_published` calls `frappe.only_for(["Books Manager", "System Manager"])` before reading anything, then saves each item with normal permission checks. Private values (price list name, location, fee item, payment methods, hold hours) never leave the server through `public_settings()`. Policy texts are plain text, escaped when rendered, so a shop can't inject script into its own store. On a locked site every write is refused by the existing lock guard. No regulated data: the settings hold the shop's own public business contact details, not buyers' data.

**Configuration required**: none. No new site config keys, secrets or third party accounts.

**Critical test scenarios**:
- Happy path: a Manager fills name, WhatsApp number, one payment option and pickup, turns the store on and saves; `store_is_open()` is true and `public_settings()` returns exactly the AC-5 keys with the option's label and instructions, verifies **AC-1**, **AC-3**, **AC-4**, **AC-5**, **AC-13**
- Failure case: turning on with no way to pay is refused naming the field; a locked site makes `store_is_open()` false with the switch on, verifies **AC-3**, **AC-4**
- Failure case: bulk publish of 3 items where one is purchase only changes 2 and skips 1 with its reason, verifies **AC-7**, **AC-8**
- Failure case: a Books User changes a published item to Purchases; the save goes through and `show_in_store` is cleared; a batch tracked item can't be published, verifies **AC-6**, **AC-7**
- Pickup points: two enabled points on two locations show in `public_settings()` with label, address and hours but no location; the same location twice, or pickup on with no enabled point, is refused, verifies **AC-3**, **AC-5**, **AC-23**
- Guest read: `public_settings()` and `store_is_open()` called as Guest return values without `PermissionError`, and false on a never saved single, verifies **AC-4**, **AC-5**
- Failure case: a too large logo refuses the save and leaves no public File behind; publishing an item with a private image produces a public `store_image` that a guest request can load, verifies **AC-9**
- Auth/permission: a Books User calling `set_published`, loading or saving Books Store Settings gets `PermissionError`; their `show_in_store` change on an Item is not stored, verifies **AC-1**, **AC-6**
- Edge: `0712345678` as the WhatsApp number is refused and `+255 712 345 678` is stored as `255712345678`, verifies **AC-14**
- Edge: a colour of `#FFD400` is refused and `#1F2937` saves; a disabled price list falls back to item rate, verifies **AC-10**, **AC-16**
- Phone: the Online Store screen at 375 px has no sideways scroll and saves, verifies **AC-2**

## Build plan

Tracer Bullet: the first task is a thin thread that lets spec 0041 list one item and spec 0044 take one order. The rest thickens it.

1. **Thin thread, server**: create Books Store Settings with `store_enabled`, `store_name`, `whatsapp_number`, `delivery_location`, `offer_delivery`, `offer_pickup`, `pickup_points`, `pay_on_delivery`, `pay_on_delivery_method`, `payment_options`, `hold_hours`, `prefilled`, Books Store Payment Option and Books Store Pickup Point; the turn on checks, the payment option checks and `hold_hours` range; add `show_in_store` (permlevel 1) and the AC-7 rule to Books Item; add `frappe_books/store/settings.py` with `store_is_open` and `public_settings` (Guest safe reads); Python tests, satisfies **AC-1**, **AC-3**, **AC-4**, **AC-5**, **AC-6**, **AC-7**, **AC-13**, **AC-15**, **AC-17**, **AC-23**
2. **Thin thread, screen**: the `StoreSettings` model, the `/online-store` route and sidebar entry for readers only, the Online Store screen with its sections saving on its own, and the `show_in_store` check in the Item form; node tests and a Playwright spec at desktop and 375 px, satisfies **AC-1**, **AC-2**, **AC-6**
3. **Bulk publish**: `frappe_books/store/items.py` `set_published`, the Item list Published column, filter and the two actions with the result toast; tests, satisfies **AC-8**
4. **Public images**: a `store/images.py` helper that makes the public copy with the type and size checks; wire it into the settings (`logo`, `banner`) and Books Item (`store_image`); tests including a guest fetch of the URL, satisfies **AC-9**
5. **Look and prefill**: `brand_color` with the contrast check, `banner`, `store_tagline`, the preview prefill from Print Settings and the default privacy text, satisfies **AC-10**, **AC-11**, **AC-22**
6. **Delivery fee and price**: `delivery_fee`, `delivery_fee_item` with its checks, `price_list` with its check and the disabled list message, and `store_price`; tests, satisfies **AC-12**, **AC-16**
7. **Contact, policies and address**: phone, email, contact address and the three social links with their checks, the three policy fields with their length limit, and the read only store address with Copy and Open, satisfies **AC-14**, **AC-18**, **AC-19**
8. **Audit, analytics and language**: `track_changes`, the `store_enabled` and `store_disabled` events, translation extraction and the Swahili strings, satisfies **AC-20**, **AC-21**
9. **Privacy text language**: `default_privacy_policy()` passes the site's language to `_()`; replace the test that sets `frappe.local.lang` with two: a Kiswahili Manager on an English site gets the English text, and a site whose System Settings `language` is `sw` gets the Swahili text whoever opens it, satisfies **AC-11**

## Consequences

**Positive**:
- Later store features read one module (`store_is_open`, `public_settings`, `store_price`) instead of guessing which fields are safe or which price applies.
- Publishing lives on the Item, so it scales to hundreds of items and works with the existing list, filters and import.
- The lock and the on switch meet in one function, so a lapsed site can never take online orders.

**Negative / tradeoffs**:
- Public copies double the storage of every published image and every logo or banner; a replaced image leaves its old public copy until cleaned up.
- A Books User's change to `show_in_store` is dropped quietly by Frappe's permission level handling rather than raising, so the form must show the field read only to them to avoid confusion.
- The total shown on the listing can still include stock at a point the buyer later finds lacking it; the buyer only learns that once they pick a point, so the cart must say it clearly rather than fail at checkout.
- Delivery orders still come from one location by default, so a delivery can promise stock that sits elsewhere until staff move it or pick another location.
- Plain text policies can't hold links or bold text.
- A Manager who works in Kiswahili starts with an English privacy text on an English site, and must edit it if they want Swahili.
- One more screen and sidebar entry to keep translated and documented.

**Neutral**:
- Fields arrive through `bench migrate`; no data patch is needed, since a new single starts empty and the Item check starts off.
- `public_settings()` becomes a contract: adding a public field later means changing its key list test on purpose.

## Follow-up

- [x] Store words added to GLOSSARY.md (Online store, Published item, Store open, Pickup point, Store cart, Online order, Hold).
- [ ] Spec 0045 must offer the location pick for delivery orders (default `delivery_location`), keep pickup orders at their point's location, and use `delivery_fee_item`, the payment option `payment_method` and `hold_hours` as named here.
- [ ] Spec 0044 adds a shared `assert_orderable()` that checks at order time that the store's linked records (payment methods, fee item, location) are still usable, and decides how a buyer becomes a Books Party (Books has no customer group).
- [ ] Spec 0042 decides whether an item needs more than one image (Books Item has one `image`) and how its `description` is shown to guests (escaped plain text, as AC-18 does for policies).
- [ ] Later store options, if wanted: minimum order, free delivery above an amount, a buyer note limit, and who gets the new order push (spec 0045).
- [x] Spec 0046 adds the TikTok and Meta pixel id fields to Books Store Settings and decides whether they join `public_settings()`. They do; the dollar rate `usd_rate` does not.
- [ ] Clean up orphaned public copies when an image is replaced (a small scheduled job, or delete on replace); it must never delete a File whose URL is a current `logo`, `banner` or `store_image`. Not needed for launch.
- [ ] When the store gets a Swahili version (spec 0041 AC-17 defers it), decide how a shop's own policy texts are offered in each language; the text here is stored once, in one language.
- [ ] Add `/online-store` to `docsPathMap` once feature 49 writes the docs page.

