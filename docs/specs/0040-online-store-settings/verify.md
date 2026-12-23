# Verify: online store settings · spec 0040 · updated 2026-12-23
_Steps derived from spec 0040 acceptance criteria. `/check verify` runs these; `/test` locks the durable ones._
_Milestone 1 (the thin thread): AC-1 to AC-7, AC-13, AC-15, AC-17, AC-23. Milestone 2 (bulk publish): AC-8. Milestone 3 (images, look, prefill): AC-9 to AC-11, AC-22. Milestone 4 (fee, price list, contact, policies, address): AC-12, AC-14, AC-16, AC-18, AC-19. Later milestones append their steps here._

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
- [ ] On a site whose store was never saved, set Books Print Settings **Company Name** and a **Logo**, then open `/books/online-store` as a Books Manager → **Store Name**, **Logo** and **Privacy Policy** are filled; a field typed before the screen finished loading keeps the typed value → AC-11
- [ ] Save that prefilled store → it saves; **Logo** now shows a `/files/...` image (not `/private/files/...`); change Print Settings' name and reopen → the store name doesn't follow → AC-9, AC-11
- [ ] Empty **Privacy Policy**, save, reload → it stays empty (nothing is filled after the first save) → AC-11
- [ ] In **Look**, upload a PNG logo and a JPEG banner and save → both show `/files/...` URLs from the server's answer; open each URL in a private window (signed out) → the image loads → AC-9
- [ ] Upload an SVG, or a PNG over 5 MB, as the banner and save → refused "The image could not be prepared for the online store." and the saved banner is unchanged → AC-9
- [ ] Pick a **Brand Colour** swatch, then type the custom hex `#FFD400` and save → the swatch saves as lowercase `#rrggbb`; `#FFD400` is refused "Pick a darker colour so white text on it stays readable." → AC-10
- [ ] Type a **Tagline** of 140 characters → saves; 141 characters → refused "Tagline can be at most 140 characters." → AC-22
- [ ] As a Books User, change the image of a published item and save → it saves; the item's `store_image` (API) is a new `/files/...` URL a signed out request loads → AC-6, AC-9
- [ ] Tick **Offer delivery** and set **Delivery Fee** to 5000 → **Bill Delivery Fee As** appears; save with it empty → refused; its list offers only sold service items; pick one → saves. Set the fee to 0 → the field hides and it saves with no item → AC-12
- [ ] Change that service item's Purpose to Purchases, then save the store settings, store on or off → refused "Bill Delivery Fee As must be a service item that is sold." → AC-12
- [ ] Type `0712 345 678` in **WhatsApp Number** and leave the field → "Enter the number with its country code, for example 255712345678." at the field; `+255 712 345 678` saves and shows as `255712345678` → AC-14
- [ ] Type `a@example.com, b@example.com`, then `Jo <jo@example.com>`, in **Email** → both refused at the field; `shop@example.com` saves → AC-14
- [ ] Type `http://instagram.com/yourshop` in **Instagram** and save → shows `https://instagram.com/yourshop`; `https://instagram.com/` (no page) and a link to another site are refused at the field; the same for **TikTok** and **Facebook** → AC-14
- [ ] Turn price lists off in Accounting Settings → **Price List** is hidden on the Online Store screen; turn them on → it shows and offers only enabled sales lists → AC-16
- [ ] Pick a price list and save, disable that list, save the store settings again → saves with an orange "Price list … is disabled, so the store shows item rates." → AC-16
- [ ] Enter 5001 characters in **Delivery Policy**, **Return Policy** and **Privacy Policy** in turn → each refused "… can be at most 5000 characters."; 5000 saves → AC-18
- [ ] Under **Store Address**, press **Copy** → it says "Copied" and the clipboard holds the address (needs https or localhost); **Open** opens it in a new tab; at 375 px a long address wraps with no sideways scroll → AC-19

## Commands
- [ ] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_store_settings` → 18 tests OK → AC-1, AC-3 to AC-7, AC-13, AC-15, AC-23
- [ ] `cd frontend && node --test tests/store-settings.test.mjs tests/item-model.test.mjs` → all pass → AC-2, AC-3, AC-6, AC-17, AC-23
- [ ] `cd frontend && yarn test:ui tests/ui/online-store.spec.ts` against a served site → 5 pass → AC-2, AC-3, AC-9, AC-12, AC-14, AC-18, AC-19
- [ ] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_store_items` → 8 tests OK → AC-6, AC-7, AC-8
- [ ] `cd frontend && node --test tests/store-items.test.mjs` → 3 pass → AC-6, AC-8
- [ ] `cd frontend && yarn test:ui tests/ui/online-store-publish.spec.ts` against a served site with a background worker → 2 pass → AC-8
- [ ] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_store_look` → 15 pass → AC-9, AC-10, AC-11, AC-22
- [ ] `cd frontend && node --test tests/store-settings.test.mjs` and `yarn test:ui tests/ui/online-store.spec.ts` → the prefill and the signed out logo load pass → AC-9, AC-10, AC-11
- [ ] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_store_delivery_contact` → 12 tests OK → AC-12, AC-14, AC-16, AC-18, AC-19
- [ ] `cd frontend && node --test tests/store-settings.test.mjs` → 12 pass → AC-12, AC-14, AC-16, AC-19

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
- [ ] Image copy (the new public File's `file_url`): after saving a private logo, the File at the stored URL has `is_private` 0 and is attached to Books Store Settings, and the private original is still private; a guest `GET` of `/private/files/<name>` answers 403 → AC-9
- [ ] Image source (a File the user may read): save the store with a `/private/files/...` URL of a file that is attached to nothing and was uploaded by another user → refused with the image message, no public copy made → AC-9
- [ ] Rolled back copy: save a private logo inside a transaction that then rolls back (`test_a_rolled_back_save_deletes_the_copy_s_bytes`) → no File row and no bytes left under `public/files` → AC-9
- [ ] Prefill (Books Print Settings `company_name`, `logo`): change both before the first save and the screen shows the new values; after the first save, changing them changes nothing → AC-11
- [ ] Privacy text (default string, site language `frappe.local.lang`): with the site language set to Swahili once AC-21's strings exist, a never saved store's privacy text is in Swahili; it stays as stored after a language change → AC-11
- [ ] Never prefilled before (the hidden `prefilled` check): `prefilled` is 0 on a never saved site, 1 after any save, and the preview fills nothing while it is 1 → AC-11
- [ ] Brand colour default: with **Brand Colour** empty, `public_settings()["brand_color"]` is `#1f2937`; on a never saved site too → AC-10
- [ ] Store price (the list's row for the item's stock unit): give an item a "Unit" row at 80 and a "Box" row at 900, stock unit "Unit", item rate 100 → `store_price(item)` is 80, as Guest too; an item not on the list gives its own rate → AC-16
- [ ] Store price fallback (item `rate`): with price lists off, the list disabled, or the list no longer for sales → `store_price(item)` is 100 with no settings save → AC-16
- [ ] Delivery fee (`public_settings()["delivery_fee"]`): 5000 gives 5000 and an empty or 0 fee gives a real 0, rounded to the site currency → AC-12
- [ ] Store address (`primary_host()`, else `get_url()`): on a hosted site with no primary host yet the screen shows "Your store address is not ready yet" (open **General** on a phone if it starts collapsed); once the host exists it shows with no save → AC-19
- [ ] Store address is never stored: send `store_url` as another address, then as `garbage`, in a save → both save, the answer has the real address, and there is no `store_url` row in `tabSingles` or in the version history → AC-19

## Acceptance-criteria coverage
- AC-1: UI steps 2, 4 · command 1
- AC-2: UI steps 1, 2, 4, 12 · commands 2, 3
- AC-3: UI steps 3, 4, 5, 10, 11 · value source 1
- AC-4: value sources 2, 3, 4
- AC-5: value sources 3 to 7
- AC-6: UI steps 13, 15, 16, 23, 31 · commands 4, 5
- AC-7: UI steps 14, 15, 18 · command 4
- AC-8: UI steps 17 to 23 · commands 4 to 6 · value sources 8 to 10
- AC-12: UI steps 32, 33 · commands 3, 9, 10 · value source 20
- AC-13: UI steps 6, 7
- AC-14: UI steps 34 to 36 · commands 3, 9, 10
- AC-15: UI step 8
- AC-16: UI steps 37, 38 · commands 9, 10 · value sources 18, 19
- AC-18: UI step 39 · commands 3, 9
- AC-19: UI step 40 · commands 3, 9, 10 · value sources 7, 21, 22
- AC-17: UI steps 10, 11 · value source 1
- AC-9: UI steps 25, 27, 28, 31 · command 7 · value sources 11 to 13
- AC-10: UI step 29 · commands 7, 8 · value source 17
- AC-11: UI steps 24 to 26 · commands 7, 8 · value sources 14 to 16
- AC-22: UI step 30 · command 7
- AC-23: UI steps 9, 10, 11
