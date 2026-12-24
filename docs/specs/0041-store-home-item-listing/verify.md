# Verify: store home and item listing · spec 0041 · updated 2026-12-24
_Steps derived from spec 0041 acceptance criteria. `/check verify` runs these; `/test` locks the durable ones._

## UI / manual
Setup: a test site with the setup wizard done, some items published and a store ready to turn on. Set the flag with the first command below, then wait up to a minute.

- [x] Before setting the flag, open `/` signed out and as a Books Manager → the same page Frappe showed before this feature; `/group/x`, `/search` and `/policies/privacy` give Frappe's own 404 → AC-1, AC-2
- [x] Set the flag on a site whose store was never on → `/` is still Frappe's page → AC-1, AC-2
- [x] Turn the store on and save, open `/` signed out → the store home: logo, name and tagline on the brand colour, banner, search box, one section per item group in name order, then **More items** → AC-1, AC-3, AC-5
- [x] A group with more than 8 items → 8 cards and a **See all** link to its group page; a group with 8 or fewer has no link → AC-5
- [x] Unpublish every item → "No items yet." between the header and the footer → AC-5
- [x] Set a published item's `item_usage` to Purchases straight in the database, wait a minute → it is not listed → AC-6
- [x] Read a card → image or box drawing, Item Name, price, and a link to `/item/<encoded name>` (that page answers 404 until spec 0042 is built) → AC-7
- [x] View the page source → no cost, account, location, stock quantity, description, barcode or unpublished item → AC-6, AC-7, AC-20
- [x] An item priced 12000 with unit Kg on a TZS site → `TZS 12,000 / Kg`; with unit Unit → no unit shown → AC-8
- [x] Give the store a price list that holds an item's price → the card shows the list price; an item not on the list shows its own rate → AC-8
- [x] An item with price 0 → **Ask for price** opens WhatsApp with "Hello, what is the price of <item>?"; with no WhatsApp number it is plain text → AC-8
- [x] A tracked item with no stock → **Sold out** and last in its group; turn inventory off and wait a minute → no item is sold out → AC-9, AC-10
- [x] Open a group with more than 24 items → 24 cards, **Next** and **Previous** work; `?page=0`, `?page=x` and a page past the last → not found → AC-11
- [x] Open `/group/_more` → the items with no group; a group named `a/b?c` opens from its **See all** link → AC-11
- [x] Search one letter → "Type at least 2 letters to search."; search `zzz` → "No items match zzz."; search part of a name in capitals → the item is found → AC-11
- [x] Footer → phone, email, address with its line breaks, WhatsApp, and only the social links and policies that are filled in → AC-12
- [x] Open `/policies/returns` with text → line breaks kept; empty the text and save → the page is not found and its footer link is gone → AC-13
- [x] The header **WhatsApp** button opens `wa.me` with the shop's number; clear the number → the button is gone → AC-14
- [x] Open `/` as a Books User → a bar says "You are viewing your online store" with **Open Books**; signed out, or as a Website User → no bar → AC-15
- [x] On a hosted site's temporary address, open `/`, `/search?q=ab`, `/group/x` and `/policies/privacy` → each moves to the shop's own address → AC-16
- [x] Set the user's language to Swahili → the store pages stay in English → AC-17
- [x] Name an item with quotes and `&`, search `<script>alert(1)</script>` → both show as text and nothing runs → AC-18
- [x] Write `red;}body{display:none` to `brand_color` straight in the database → the page draws with the default dark colour → AC-18
- [x] Publish an item, reload the home → it shows at once; sell the last one of a tracked item → **Sold out** within a minute → AC-19
- [x] Turn the store off → `/`, `/search?q=ab` and `/policies/privacy` all answer 200 with the shop's name, logo, "This store is closed right now." and WhatsApp → AC-4
- [x] Empty the store name with the store off → the closed page shows the Print Settings company name → AC-4
- [x] Lock the site with the store on → the same closed page as a store turned off, with no error → AC-4, AC-21
- [x] At 375 px on home, a group, search and the closed page → two cards per row, no sideways scroll, every link and button easy to tap → AC-22
- [ ] Compare the look with the pictures in `design/` → you are happy with it → AC-22

## Commands
- [x] `bench --site <site> set-config books_store_preview 1 --parse`, then `bench --site <site> clear-cache` → the store can show on this test site → AC-1
- [x] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_store_root` → OK → AC-1 to AC-4, AC-17, AC-21
- [x] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_store_pages` → OK → AC-5 to AC-15, AC-18 to AC-20
- [x] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_subscription_address` → OK → AC-16
- [x] `cd frontend && yarn test:ui online-store-pages --trace off` with `BOOKS_TEST_URL`, `BOOKS_FILTER_TEST_BENCH` and `BOOKS_FILTER_TEST_SITE` set → passes → AC-4, AC-11, AC-19, AC-22
- [x] `curl -sI <site>/` with the store open → `Cache-Control: private, no-cache` and `Vary: Cookie` → AC-19
- [x] `curl -s <site>/ | grep -ci '<script\|/assets/'` with the store open → 0 → AC-19, AC-21

## Acceptance-criteria coverage
AC-1 to AC-22 each have at least one step above. AC-20 (no permission checks as Guest) is proved by `test_store_pages`.
