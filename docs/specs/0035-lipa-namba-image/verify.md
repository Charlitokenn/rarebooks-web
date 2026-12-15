# Verify: Lipa Namba fallback as a swappable payment image · spec 0035 · updated 2026-12-09 (contact button amendment)
_Steps derived from spec 0035 acceptance criteria. `/check verify` runs these; `/test` locks the durable ones._

Setup used during the build, which you may reuse: a Tanzanian customer site (`shots-tzs.localhost`) whose `books_control_url` points at a local control site served on its own port (`http://control.localhost:8001`, developer mode; one dev server can't call itself), a Books Hosted Site row with the same `control_secret`, a ClickPesa Yearly Books Plan of TZS 120,000, Books Lipa Namba Settings filled with a made up image, number `12345678` and WhatsApp `255700000001`, and the customer site locked. ClickPesa has no credentials locally, so Subscribe really fails. Remember that a web worker keeps `site_config.json` for up to a minute, so restart the server after you change it.

## UI / manual
- [x] On the locked ClickPesa site, press Subscribe → it fails and the panel shows the image, the number with Copy, "TZS 120,000", "After paying, send us your confirmation message so we can unlock your books." and one full width solid "Send payment confirmation" button, with no WhatsApp button and no "Questions about your subscription?" card below → AC-1, AC-2, AC-4, AC-6, AC-15
- [x] On a ClickPesa site still in its trial (not read only) with billing down → the panel line reads "After paying, send us your confirmation message so we can activate your subscription." → AC-2 (value source: the status `locked` flag, then the phase)
- [x] On a ClickPesa site in `grace` (or `renew_soon`) with billing down → the panel line reads "After paying, send us your confirmation message so we can renew your subscription." → AC-2 (value source: the phase)
- [x] With ClickPesa working (a checkout link comes back) → the normal Subscribe button only, no panel → AC-1
- [x] Turn the ClickPesa Yearly plan off on the control site → no plans, no error, and the panel shows → AC-1
- [x] On a USD (PayPal) site, in the active phase, on an exempt site, and for the `being_removed` and `already_subscribed` refusals → no panel → AC-1
- [x] Tap the image → a full screen view; Escape, the close button and a tap on the dark backdrop each close it, and focus goes back to the image → AC-2
- [x] Tab to the image with the keyboard → a visible focus ring → AC-2
- [x] Save image → downloads `lipa-namba.png` (or `.jpg`, `.webp`) from the site's own `/files/` → AC-2
- [x] Copy → shows "Copied" for 2 seconds, and the clipboard holds the number → AC-2
- [x] Inspect the image → alt text "Lipa Namba 12345678, LIPA DUKA LA MFANO" → AC-2
- [x] Tap "Send payment confirmation" → the support chat opens → AC-4
- [x] Open the page with no panel (ClickPesa working, or a USD site) and chat set up → the "Questions about your subscription?" card shows again → AC-15
- [x] With no image cached → "Ask us how to pay." and a full width "Chat with support" button, no WhatsApp button → AC-3, AC-4
- [x] (link still built, not shown) `get_subscription` returns `whatsapp_url` `https://wa.me/255700000001?text=...` and the text reads "I paid TZS 120,000 by Lipa Namba for <site>. My confirmation message:" → AC-4
- [x] With `host_name` set to the shop's subdomain, the WhatsApp text names that host; with no `host_name`, it names the Frappe site name, never the address you opened the page on → AC-4 (value source: site address)
- [x] With no ClickPesa plan in the cache and `last_yearly_price` empty → no Amount row, and the WhatsApp text reads "I paid by Lipa Namba for <site>. My confirmation message:" → AC-4, AC-6 (value source: amount)
- [x] Change the plan to 150,000 and reopen once the plans cache expires → the panel and the WhatsApp text say TZS 150,000 → AC-6 (value source: plans cache first)
- [x] With support chat set up for the user → "Send payment confirmation" shows; with chat off and `books_support_email` set → "Email us at ..." shows and no button → AC-4 (value source: support email read from site config)
- [x] Turn the settings off on the control site, then open the page after a pull → "Ask us how to pay.", no payment details, and no `books-lipa-namba-*` file left on the customer site → AC-3
- [x] Delete the cached `books-lipa-namba-*` file by hand → the panel falls back to "Ask us how to pay."; the next pull sends a null `lipa_namba_hash` and downloads the image again → AC-3, AC-8 (value source: the file exists test)
- [x] Stop the control site, clear the plans cache, and open the locked site → "Couldn't reach billing. Try again." and the full cached panel with image, number, amount and the "Send payment confirmation" button → AC-10
- [x] Swap the image on the control site → the next pull writes the new file once, the old file is gone after the commit, and a later pull sends the new hash and gets no bytes → AC-7, AC-8, AC-9
- [x] Change only the number or the WhatsApp number on the control site → the next pull updates them with no image download → AC-7, AC-9
- [x] Switch the user's language to Swahili → "Lipa kwa M-Pesa Lipa Namba", "Nakili", "Hifadhi picha", "Tuma uthibitisho wa malipo", the line "Baada ya kulipa, tutumie ujumbe wako wa uthibitisho ili tufungue vitabu vyako." (locked), "...ili tuongeze muda wa usajili wako." (`renew_soon` or `grace`) or "...ili tuwezeshe usajili wako." (trial), and the WhatsApp text "Nimelipa TZS 120,000 kwa Lipa Namba kwa ajili ya <site>. Ujumbe wangu wa uthibitisho:" → AC-2, AC-4, AC-14 (value source: the user's language)
- [x] At 375px and 1280px, in English and Swahili, with the full screen view open and closed → no sideways scroll, the image at most 70% of the screen height → AC-14
- [x] On the control site, as a System Manager, open Books Lipa Namba Settings → read only; as a user with no billing role → no access → AC-7
- [x] Save the settings with `image_amount` 300,000 while the plan is 120,000 → "The image shows 300,000 but the ClickPesa Yearly plan is 120,000. Upload a matching image or change the plan." → AC-7
- [x] Save a WhatsApp number starting with 0 → "Write the number in international form, for example 255632668049." → AC-7
- [x] Attach a GIF, or a PDF renamed `.png` → "The image must be a JPEG, PNG or WebP picture." → AC-7
- [x] As a Billing Manager whose own time zone is Asia/Tokyo, then one with none, confirm a Desk record for a Nairobi shop typing `2026-12-08 13:00` → `paid_on` stored as 10:00 UTC both times; typing `2026-12-08T13:00` is refused with "Write the time as YYYY-MM-DD HH:mm, as on the M-Pesa statement." → AC-13 (value source: shop zone, never the user zone)
- [x] Reject a Desk record → the owner email says "Send us your M-Pesa message again on WhatsApp or in the support chat." → AC-12
- [x] An older customer release sends a report → signed 409 `plan_not_offered`, no record, no email, and it shows "Lipa Namba isn't set up yet. Send your transaction ID to us in the support chat." → AC-11

## Commands
- [x] `bench --site <control site> run-tests --app rarebooks_control --module rarebooks_control.tests.test_lipa_namba_settings` → 14 tests pass → AC-7, AC-8
- [x] `bench --site <control site> run-tests --app rarebooks_control --module rarebooks_control.tests.test_lipa_namba` → 27 tests pass → AC-11, AC-12, AC-13
- [x] `bench --site <control site> run-ui-tests rarebooks_control --headless` (or Playwright directly on `playwright/tests/lipa_namba_confirm.spec.js` with `BASE_URL`, `NODE_PATH` and `BENCH_PATH`) → the 3 Confirm dialog tests pass → AC-13
- [x] `bench --site <customer site> run-tests --app frappe_books --module frappe_books.tests.test_subscription_lipa_namba` → 31 tests pass → AC-1 to AC-6, AC-8 to AC-11
- [x] `cd frontend && yarn test` → 918 tests pass, including `lipa-namba-number.test.mjs` (no tracked file in `frontend/` or `frappe_books/` holds the Lipa Namba or WhatsApp number) → AC-5, AC-11
- [x] `grep -rn "67249290\|255632668049" frontend frappe_books --include=*.py --include=*.ts --include=*.vue --include=*.json` → nothing → AC-5
- [x] `cd frontend && yarn lint && yarn typecheck`, and `uvx ruff@0.14.10 check` in both repos → clean

## Acceptance-criteria coverage
- AC-1 covered by the Subscribe failure, working ClickPesa, plan off and no panel steps, and the customer module
- AC-2 by the panel, full screen view, focus ring, Save image, Copy and alt text steps
- AC-3 by the settings off and deleted file steps
- AC-4 by the WhatsApp, site address, no amount, chat and email steps
- AC-5 by the number guard test and the grep
- AC-6 by the amount, plan change and no amount steps
- AC-7 by the swap, text only change, permissions, image amount, number and image type steps, and the settings module
- AC-8 by the swap, deleted file and PayPal steps, and both Python modules
- AC-9 by the swap and text only change steps, and the customer module (tampered, refused once, missing block, not newer state)
- AC-10 by the outage step
- AC-11 by the older release step and the customer and control modules
- AC-12 by the reject step
- AC-13 by the Tokyo and no time zone confirm step and the desk browser test
- AC-14 by the Swahili and layout steps
