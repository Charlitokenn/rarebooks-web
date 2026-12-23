# Verify: online store settings · spec 0040 · updated 2026-12-23
_Steps derived from spec 0040 acceptance criteria. `/check verify` runs these; `/test` locks the durable ones._
_Milestone 1 (the thin thread): AC-1 to AC-7, AC-13, AC-15, AC-17, AC-23. Milestone 2 (bulk publish): AC-8. Later milestones append their steps here._

## UI / manual
- [ ] Sign in as a Books Manager, open /books → the sidebar shows **Online Store**; it opens `/books/online-store` with the sections General, Delivery and pickup, Payments and Contact (Look and Policies come with later milestones) → AC-2
- [ ] Sign in as a Books User and as a Books Cashier → no **Online Store** in the sidebar; typing `/books/online-store` shows no settings, and the server answers `PermissionError` → AC-1, AC-2
- [ ] As a Manager, tick **Store is on** with the store name empty and Save → a server message names "Store Name"; nothing is saved → AC-3
- [ ] Fill Store Name and WhatsApp Number, add a payment option, tick **Offer pickup** with one enabled pickup point, Save → "Saved", no "Reload RareBooks?" prompt, the URL stays `/books/online-store` → AC-2, AC-3
- [ ] Untick **Store is on** and Save, even with the payment options removed → saves; the name and other values stay → AC-3
- [ ] Add a second payment option labelled " lipa namba " → refused with "Payment option … is listed more than once." → AC-13
- [ ] Tick **Pay on delivery or pickup** with no method → refused → AC-13
- [ ] Set **Hold Unpaid Orders For (Hours)** to 0, then 337 → both refused; 336 saves → AC-15
- [ ] Give two pickup points the same location → refused with "Location … is used by more than one pickup point." → AC-23
- [ ] With inventory on, tick **Offer delivery** with no **Deliver From** → refused naming it; the pickup point row asks for a Location → AC-3, AC-17, AC-23
- [ ] With inventory off → **Deliver From** and the pickup point **Location** are hidden, and the store turns on without them → AC-3, AC-17, AC-23
- [ ] At 375 px wide: the screen has no sideways scroll, a payment option row opens in the row editor, and Save works → AC-2
- [ ] Open an Item as a Manager → **Show on online store** is under Type; as a Books User the field is not shown → AC-6
- [ ] As a Manager, tick **Show on online store** on a purchase only item → refused "Only items that are sold can be shown on the online store."; on a batch or serial tracked item → refused "Items with batches or serial numbers can't be shown on the online store yet." → AC-7
- [ ] Publish a sold item, then as a Books User change its Purpose to Purchases and save → saves; an orange message says it was taken off the online store; `show_in_store` is 0 → AC-6, AC-7
- [ ] With the store off, publish an item → saves published → AC-6
- [ ] As a Manager on the Item list → a **Published** column shows "Published" or "Not published" per item → AC-8
- [ ] Select a sold item and a purchase only item, **Online store** → **Publish on store** → toast "Published on the online store: 1"; a dialog "These items were skipped" lists the purchase only item with "Only items that are sold can be shown on the online store."; the list shows the sold item Published → AC-7, AC-8
- [ ] Filter **Show on online store** = Yes → only published items stay in the list → AC-8
- [ ] Select a published item, **Online store** → **Remove from store** → toast "Removed from the online store: 1"; it shows Not published → AC-8
- [ ] Run the same action on items already in that state → toast "… : 0" as an info toast, nothing skipped, their `modified` unchanged → AC-8
- [ ] At 375 px wide: **Select**, tap an item, the footer shows **Online store**; Publish and Remove work from its sheet and there is no sideways scroll → AC-8
- [ ] Sign in as a Books User and as a Books Cashier → no Published column, no Published filter, no **Online store** action; calling `frappe_books.store.items.set_published` answers `PermissionError` → AC-6, AC-8

## Commands
- [ ] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_store_settings` → 18 tests OK → AC-1, AC-3 to AC-7, AC-13, AC-15, AC-23
- [ ] `cd frontend && node --test tests/store-settings.test.mjs tests/item-model.test.mjs` → all pass → AC-2, AC-3, AC-6, AC-17, AC-23
- [ ] `cd frontend && yarn test:ui tests/ui/online-store.spec.ts` against a served site → 3 pass → AC-2, AC-3
- [ ] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_store_items` → 8 tests OK → AC-6, AC-7, AC-8
- [ ] `cd frontend && node --test tests/store-items.test.mjs` → 3 pass → AC-6, AC-8
- [ ] `cd frontend && yarn test:ui tests/ui/online-store-publish.spec.ts` against a served site with a background worker → 2 pass → AC-8

## Value sources
- [ ] Inventory on or off (Books Accounting Settings `enable_inventory`): with it on, delivery needs **Deliver From** and pickup points need a location; with it off neither is asked for → AC-3, AC-17
- [ ] Locked (`subscription.clock.is_locked()`): on a hosted site in the locked phase with the store switched on, `store_is_open()` is false; lift the lock and it is true again with no save → AC-4
- [ ] Never saved: on a site with no Books Store Settings rows, `store_is_open()` is false and `public_settings()` returns no options or points, with no error → AC-4, AC-5
- [ ] Guest reads (`get_singles_dict`, `get_all`): run `store_is_open()` and `public_settings()` as Guest → values, no `PermissionError` → AC-4, AC-5
- [ ] Public keys: `public_settings()` returns exactly the AC-5 keys; it never has `price_list`, `delivery_location`, any pickup `location`, `delivery_fee_item`, `payment_method`, `pay_on_delivery_method` or `hold_hours`; disabled payment options and pickup points are left out → AC-5
- [ ] `currency` (System Settings `currency`): change the system currency on a test site and `public_settings()["currency"]` follows it → AC-5
- [ ] `store_url`: on a hosted site with a primary host it is that `https://` address; hosted with none yet it is empty; on a site that isn't hosted it is `frappe.utils.get_url()` → AC-5 (AC-19 builds the field on the screen)
- [ ] Bulk input (`items`, `publish`): send 501 names → refused "Choose at most 500 items at a time."; send one name twice and one that doesn't exist → counted once, the missing one skipped with "Not found" → AC-8
- [ ] Skip reason (the save's messages, else the error text, HTML stripped): blank a required field on an item (for example `expense_account` with no Cost of Goods Sold account to refill it) and publish it → skipped with Frappe's "Value missing for Books Item: …" line, never the coded `[Books Item, …]` text, and no message box beside the result → AC-8
- [ ] Locked site (`refuse_when_locked`): on a locked site, publish two items → the call fails with `SiteLockedError` and neither item changes → AC-8

## Acceptance-criteria coverage
- AC-1: UI steps 2, 4 · command 1
- AC-2: UI steps 1, 2, 4, 12 · commands 2, 3
- AC-3: UI steps 3, 4, 5, 10, 11 · value source 1
- AC-4: value sources 2, 3, 4
- AC-5: value sources 3 to 7
- AC-6: UI steps 13, 15, 16, 23 · commands 4, 5
- AC-7: UI steps 14, 15, 18 · command 4
- AC-8: UI steps 17 to 23 · commands 4 to 6 · value sources 8 to 10
- AC-13: UI steps 6, 7
- AC-15: UI step 8
- AC-17: UI steps 10, 11 · value source 1
- AC-23: UI steps 9, 10, 11
