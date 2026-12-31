# 0035. Lipa Namba fallback as a swappable payment image

**Date**: 2026-12-08
**Status**: Accepted
**Supersedes**: [0034](../0034-lipa-namba-fallback/index.md)

> **Amended by [spec 0053](../0053-tanzania-monthly-plan/index.md) (2026-12-31, Tanzania monthly plan).** Once 0053 is built: Lipa Namba becomes the normal way to pay, not a fallback. The panel always shows on a payable Tanzanian site with a plan choice, `image_amount` goes, and Confirm takes a period, months and a reason for a different amount.

## Summary

When a Tanzanian site can't use ClickPesa, the Subscription page now shows your Lipa Namba payment image (the M-Pesa QR card) instead of typed details and a transaction ID form. You swap the image, number and WhatsApp number at any time on the control site, in a new Books Lipa Namba Settings page. Each customer site keeps its own copy, so the image still shows when the control site is down. After paying, the customer taps one full width "Send payment confirmation" button that opens the support chat and sends their M-Pesa message there (amended 2026-12-09: the WhatsApp button is hidden, and the separate support card is hidden while the panel shows). A Billing Manager records and confirms the payment in desk, through the same checked path as before.

Spans two repos: `rarebooks-web` (this repo) and `rarebooks_control`. Keeps the show rule, `PaymentUnavailable`, `last_yearly_price` and `billing.confirm_lipa_namba` from 0034. Retires the page form, the customer `report_lipa_namba` method, the waiting note and the ops email. Builds on specs 0005, 0007, 0008, 0009 (support chat) and 0033 (Swahili).

## Requirements

**User stories**:
- As a Books Manager on a Tanzanian site whose ClickPesa checkout fails, I want to see the payment image, the number to copy and the amount, so I can pay by M-Pesa from my phone.
- As a Books Manager who just paid, I want one clear tap to send you my M-Pesa message in the support chat, which already tells you my shop, so you know which site to unlock (amended 2026-12-09, was WhatsApp or chat).
- As a Billing Manager, I want to swap the payment image, number and WhatsApp number from desk at any time, without a release, and have every site pick the change up.
- As a Billing Manager, I want to record a payment someone sent me on WhatsApp and confirm it with the same checks as before, with the statement time read correctly whatever my own time zone.

**Acceptance criteria**:
- **AC-1** (show rule, kept from 0034 AC-1 to AC-4): on a site whose offered provider is ClickPesa, the Lipa Namba panel shows when `get_subscription` returns a `plans_error`, when the plans hold no ClickPesa Yearly plan, or when Subscribe fails with `PaymentUnavailable`. It never shows on a PayPal or no provider site, in the `active`, exempt or unmanaged phases, with `subscription_starts_on` or `first_payment_overdue` set, or for the `being_removed` and `already_subscribed` refusals. The `lipa_namba` key is in every `get_subscription` answer (null when it doesn't apply).
- **AC-2** (panel with an image): "has an image" means `lipa_namba_image_hash`, `lipa_namba_image_url` and `lipa_namba_number` are all set and the cached file exists on disk. Then the panel shows:
  - the image, at most the panel width and 70% of the screen height, with alt text "Lipa Namba {0}, {1}" (number, account name)
  - the number as text with a Copy button, which shows "Copied" for 2 seconds as in 0034
  - the amount (AC-6)
  - the instruction line (wording amended 2026-12-09), chosen first by the status `locked` flag (the same one the page's "Read only" heading follows), then by the phase:
    - read only (`locked` true): "After paying, send us your confirmation message so we can unlock your books."
    - not read only, in `renew_soon` or `grace` (a subscription already exists): "After paying, send us your confirmation message so we can renew your subscription."
    - not read only, any other phase that shows the panel (`trial`, `prompt`): "After paying, send us your confirmation message so we can activate your subscription."
    - Swahili, in the same order: "Baada ya kulipa, tutumie ujumbe wako wa uthibitisho ili tufungue vitabu vyako.", "Baada ya kulipa, tutumie ujumbe wako wa uthibitisho ili tuongeze muda wa usajili wako." and "Baada ya kulipa, tutumie ujumbe wako wa uthibitisho ili tuwezeshe usajili wako."
    - `locked` and `phase` come from the same status object as the block. A status only refresh (`with_plans: false`) replaces both while keeping the block, so the line can change on that refresh while the rest of the panel stays. That is intended. `plans_error` and `PaymentUnavailable` never change them. The props have no default and no fallback.
  - the contact buttons (AC-4)

  Tapping the image opens it in a full screen modal. Escape, the close button or a tap on the backdrop close it, and focus goes back to the image. A Save image link (`<a download="lipa-namba.<ext>">` on the same origin file) downloads it.
- **AC-3** (panel without an image, wording amended 2026-12-09): when the site has no image by the AC-2 test (fields empty, settings turned off, or the file missing), the panel shows "Ask us how to pay." with the contact buttons (AC-4) and no payment details. The chat button here keeps the label "Chat with support", since nothing has been paid yet (amended 2026-12-09; the WhatsApp button no longer shows here either).
- **AC-4** (contact buttons, amended 2026-12-09):
  - **No WhatsApp button.** The panel never shows a WhatsApp button, in any state. The server keeps building `whatsapp_url` and the control site keeps `whatsapp_number` unchanged, so WhatsApp can come back as a panel only change with no control release. The rules below still describe that link, which the page no longer uses.
  - **WhatsApp link** (`whatsapp_url`, built but not shown) is set when `lipa_namba_whatsapp` is set (null otherwise). It is `https://wa.me/<whatsapp_number>?text=<message>`, with the message percent encoded as UTF 8 (`urllib.parse.quote`).
  - The message is translated with `_()` in the user's language, from these exact English templates (wording amended 2026-12-09, "M-Pesa message" became "confirmation message" to match the panel line):
    - with an amount: "I paid {0} by Lipa Namba for {1}. My confirmation message:"
    - without one: "I paid by Lipa Namba for {0}. My confirmation message:"
    - Swahili: "Nimelipa {0} kwa Lipa Namba kwa ajili ya {1}. Ujumbe wangu wa uthibitisho:" and "Nimelipa kwa Lipa Namba kwa ajili ya {0}. Ujumbe wangu wa uthibitisho:"
    - `{amount}` is written "TZS 120,000" (comma thousands, no decimals).
    - `{site}` is the site's public host: the host of `_primary_host()` in `frappe_books/subscription/onboarding.py`, else `frappe.local.site`. That name matches the Books Hosted Site name you look up in desk.
  - **Chat button** shows when the support chat is set up for this user (spec 0009 rules), and opens the chat (`openSupportChat`, nothing prefilled). It is the panel's only button after the payment details, a solid button (`variant="solid"`) as wide as the panel, with the `lucide-message-circle` icon. Its label is "Send payment confirmation" (Swahili "Tuma uthibitisho wa malipo") when the panel has an image (AC-2), and "Chat with support" in the no image state (AC-3).
  - When chat isn't shown and the `books_support_email` site config is set, the panel shows "Email us at {0}", as before. With neither chat nor email, the panel shows no contact option.
- **AC-5**: no file in `frontend/` or `frappe_books/` holds the Lipa Namba number, account name or WhatsApp number; they come only from the control site settings. `frappe_books/subscription/lipa_namba.py` keeps no `NUMBER`, `ACCOUNT_NAME` or `NETWORK` constants.
- **AC-6** (amount): the amount shown and put in the WhatsApp message is the ClickPesa Yearly plan amount from the plans cache when present, else `Books Subscription.last_yearly_price`. With neither, the panel shows no amount, and the WhatsApp message drops the amount part.
- **AC-7** (settings on the control site): Books Lipa Namba Settings is a single DocType.
  - A Billing Manager reads and writes it; a System Manager or Removal Manager reads it; nobody else reads it.
  - When `enabled` is on, `image`, `number`, `account_name` and `whatsapp_number` are required.
  - `number` is 5 to 12 digits, and `whatsapp_number` matches `^[1-9][0-9]{7,14}$`. Saving trims spaces and strips a leading `+`, but refuses a leading `0` with "Write the number in international form, for example 255632668049."
  - The image must be JPEG, PNG or WebP by its content, checked with Pillow (`Image.open` then `verify`), not only by the file name. It must be 2 MB at most and 4000 pixels per side at most.
  - `image_amount` (optional, whole TZS) is the amount printed on the image, if any. When `enabled` is on and it is set, it must equal the enabled ClickPesa Yearly plan's amount (not a test plan). Otherwise the save is refused with "The image shows {0} but the ClickPesa Yearly plan is {1}. Upload a matching image or change the plan."
  - On save, `image_hash` becomes the SHA256 (64 lowercase hex characters) of the image bytes, read through the File document's `get_content()`.
- **AC-8** (sending the settings):
  - A customer site whose offered provider is ClickPesa sends `lipa_namba_hash` in every `get_state` request. The value is its cached hash, or null when it has none or the cached file is missing. When it has a refused hash (AC-9), it sends that one instead.
  - When the request carries that key, the signed answer carries a `lipa_namba` block: `enabled`, `hash`, `number`, `account_name` and `whatsapp_number`. It also carries `image` (base64), but only when `enabled` is on and `hash` differs from the sent hash.
  - The control site reads the bytes through the File document's `get_content()` and hashes them again before sending. If they don't match the stored `image_hash`, it sends the block without `image` and logs "Lipa Namba image changed outside the settings". Bytes never travel under a hash that doesn't match them.
  - A request without the key (a PayPal site, or an older release) gets no block.
- **AC-9** (caching on the customer site):
  - **No block.** A missing or malformed block (a refusal, an older or rolled back control site) changes nothing. Only a block with `enabled: false` clears the fields and the cached files.
  - **Checks.** Before writing, the site checks:
    - `hash` is 64 lowercase hex characters
    - the base64 string is at most 2,800,000 characters before decoding
    - the decoded bytes hash to `hash`
    - the first bytes are a JPEG (`FF D8 FF`), PNG (`89 50 4E 47 0D 0A 1A 0A`) or WebP (`RIFF`, then `WEBP` at byte 8) signature, which also gives the extension
    - nothing else (no sent content type) is trusted.
  - **Write.** It writes to a temporary name in the site's public files folder, then renames it to `books-lipa-namba-<first 12 of hash>.<ext>` with `os.replace`. It is a plain file with no File document, so the lock's doc event never fires.
  - **Save.** The five fields are saved through a new `state.save_lipa_namba(block, file_url)` under `_locked_facts()`. That step is separate from `apply_synced_state`, so it runs whether or not the state was newer. The pull sets `frappe.local.flags.commit` whenever those fields changed.
  - **Clean up.** After the commit (`frappe.db.after_commit`), the site deletes every `books-lipa-namba-*` file except the current one. That also clears leftovers from a crash.
  - **Bad image.** A failed check keeps the previous copy and fields and stores the bad hash in `lipa_namba_refused_hash`. It logs one "Books billing: Lipa Namba image refused" error per refused hash and does not fail the pull. A later block with a different hash clears `lipa_namba_refused_hash`.
- **AC-10** (works in an outage): with the control site down and the site locked, the panel still shows the cached image, number, amount and buttons from Books Subscription.
- **AC-11** (retire the 0034 report flow):
  - On the customer site:
    - the transaction ID form, the waiting note and `report_lipa_namba` are gone (also from `__init__.py` and `ALLOWED_METHODS`)
    - `lipa_namba_reference` and `lipa_namba_reported_on` are hidden, no longer written, and cleared by a patch
  - On the control site, `rarebooks_control.api.report_lipa_namba` still verifies the signature, then answers a signed 409 `plan_not_offered`. It creates no record and sends no email. An older customer release then shows its existing "Lipa Namba isn't set up yet. Send your transaction ID to us in the support chat." message.
  - Existing `Page` source records stay readable and confirmable.
- **AC-12** (desk record and confirm, kept from 0034 AC-10 to AC-13, AC-15, AC-16): a Billing Manager creates a Books Lipa Namba Payment in desk (source `Desk`) from the message the customer sent, and confirms or rejects it through `billing.confirm_lipa_namba` and `billing.reject_lipa_namba` with every 0034 check unchanged.
  - The rejection email no longer says to report again from the Subscription page. It says "Send us your M-Pesa message again on WhatsApp or in the support chat."
  - A report never changes billing; only a confirm does.
- **AC-13** (statement time zone fix): the Confirm dialog's payment time is a plain text (Data) field with the placeholder `YYYY-MM-DD HH:mm`, not a Datetime control. The browser then sends exactly what was typed, and `billing.statement_time` reads it in the shop's time zone (the Hosted Site `time_zone`, else `Africa/Dar_es_Salaam`), whatever the Billing Manager's own User time zone.
  - The preview and the stored `paid_on` use that reading.
  - Typing `2026-12-08 13:00` for a Nairobi shop stores `10:00` UTC, both for a Billing Manager on Asia/Tokyo and for one with no User time zone.
  - Text that isn't that pattern is refused with "Write the time as YYYY-MM-DD HH:mm, as on the M-Pesa statement."
- **AC-14** (language and layout):
  - Every new or changed user facing string is translated, with Swahili in `frappe_books/locale/sw.po` and `rarebooks_control/translations/sw.csv`.
  - The panel, the image, the buttons and the full screen view fit at 375px and 1280px wide with no sideways scroll, in English and Swahili.
- **AC-15** (support card, added 2026-12-09): the Subscription page's "Questions about your subscription?" card is hidden whenever the Lipa Namba panel shows (the same `showLipaNamba && status.lipa_namba` condition), so the page has one chat button, not two. When the panel isn't shown, the card shows as before (when chat is set up).

## Decision

**Chosen option**: Option 2: cached image block in the signed `get_state` answer, desk only confirm.

Each Tanzanian customer site gets the image, number and WhatsApp number from a new control site single through the signed `get_state` pull, and keeps a checked local copy. The page shows that copy with one full width "Send payment confirmation" chat button (amended 2026-12-09, the WhatsApp button is hidden). Payments are recorded and confirmed by a Billing Manager in desk through `billing.confirm_lipa_namba`.

**Implementation skills**: `frappe-app-dev` (`frappe/skills`, `.agents/skills/frappe-app-dev/`) · `vue-best-practices` (`vuejs-ai/skills`, `.agents/skills/vue-best-practices/`) · `code-style` (`frappe/skills`, `.agents/skills/code-style/`) · `frappe-code-review` (`frappe/skills`, `.agents/skills/frappe-code-review/`)

## Rationale

Reasoning and options: see [rationale.md](rationale.md).

## Feature design

### Data model

**Control site (`rarebooks_control`)**

Books Lipa Namba Settings (new single, `issingle: 1`, track changes on)

| Field | Type | Rule |
|---|---|---|
| `enabled` | Check | default 0 |
| `image` | Attach Image | public file; required when enabled; JPEG, PNG or WebP, 2 MB at most |
| `image_hash` | Data, read only | SHA256 hex of the image bytes, set in `validate` |
| `number` | Data | required when enabled; 5 to 12 digits |
| `account_name` | Data | required when enabled |
| `whatsapp_number` | Data | required when enabled; `^[1-9][0-9]{7,14}$` after trimming and stripping `+` |
| `image_amount` | Int | optional; the amount printed on the image; when set and enabled, must equal the ClickPesa Yearly plan amount (AC-7) |

Books Lipa Namba Payment (existing): no field change. `source` keeps both `Page` and `Desk`; only `Desk` records are created from now on.

**Customer site (`frappe_books`)**

Books Subscription (single, written only through `state.py`), new fields, all read only in desk:

| Field | Type | Meaning |
|---|---|---|
| `lipa_namba_image_hash` | Data | hash of the cached image |
| `lipa_namba_image_url` | Data | `/files/books-lipa-namba-<hash12>.<ext>` |
| `lipa_namba_number` | Data | copy of the settings `number` |
| `lipa_namba_account_name` | Data | copy of `account_name` |
| `lipa_namba_whatsapp` | Data | copy of `whatsapp_number` |
| `lipa_namba_refused_hash` | Data, hidden | the last hash whose image failed the AC-9 checks, sent instead of the cached hash so the same bad image isn't sent again |

`lipa_namba_reference` and `lipa_namba_reported_on` become hidden and unused; the patch `frappe_books/patches/retire_lipa_namba_reports.py` (listed in `patches.txt`, post model sync) clears them. The columns stay (Frappe keeps a removed field's column), so nothing is dropped. `last_yearly_price` is kept.

### API surface

| Where | Method | Key inputs | Key outputs | Auth | Key errors |
|---|---|---|---|---|---|
| control `rarebooks_control.api.get_state` (changed) | POST, signed | adds `lipa_namba_hash: str \| null` (sent only by a ClickPesa site) | adds `lipa_namba: {enabled, hash, number, account_name, whatsapp_number, image?}` when the key was sent (`image` is base64, only when the hashes differ) | site signature | unchanged |
| control `rarebooks_control.api.report_lipa_namba` (retired) | POST, signed | any | signed 409 `{"refusal": "plan_not_offered"}` | site signature | 401 on a bad signature, as today |
| customer `frappe_books.subscription.get_subscription` (changed) | GET/POST | unchanged | `lipa_namba: {image_url, alt, number, account_name, amount, amount_text, currency, whatsapp_url, support_email} \| null`; `image_url`, `alt` and `number` are null when there is no image (AC-3), `whatsapp_url` is null with no WhatsApp number, `support_email` is null unless set | Books User and up (read), plans for `SUBSCRIBER_ROLES` | unchanged |
| customer `frappe_books.subscription.report_lipa_namba` | removed | | | | |
| control `billing.confirm_lipa_namba`, `preview_lipa_namba`, `reject_lipa_namba` | unchanged server side | `paid_on` is now the shop time as typed (AC-13) | unchanged | Billing Manager | unchanged |

The `whatsapp_url` is built on the server with `_()` in the user's language, so translation stays in one place and the page only opens the link.

### Value sourcing

| Action | Value | Source |
|---|---|---|
| panel | image | `Books Subscription.lipa_namba_image_url` (cached from settings `image`) |
| panel | shown as having an image | the AC-2 test: hash, URL and number set, and the file exists (`os.path.exists` on the site's public files path) |
| panel | alt text | server, `_("Lipa Namba {0}, {1}")` with `lipa_namba_number`, `lipa_namba_account_name`, as `alt` |
| panel, WhatsApp text | amount text | server, `f"TZS {amount:,}"` from the AC-6 amount, as `amount_text` |
| panel | number to copy | `Books Subscription.lipa_namba_number` |
| panel | instruction line | first `subscriptionStatus.locked` (the `locked` key of `get_subscription`), so any locked phase, `lapsed` included, says "unlock"; then `subscriptionStatus.phase` in (`renew_soon`, `grace`) says "renew", else "activate". Both reach `LipaNambaPanel.vue` as `locked` and `phase` props from `Subscription.vue` |
| panel, WhatsApp text | amount | `lipa_namba.yearly_amount(plans cache)`, else `Books Subscription.last_yearly_price`, else none (AC-6) |
| WhatsApp link | phone | `Books Subscription.lipa_namba_whatsapp` |
| WhatsApp text | site address | the host of `_primary_host()` in `frappe_books/subscription/onboarding.py`, else `frappe.local.site` (never `get_url()`, which can be the request host) |
| WhatsApp text | language | the session user's language through `_()` |
| WhatsApp link | encoding | `urllib.parse.quote(message, safe="")` |
| chat button | shown or not | `hasSupportChat()` from the boot block (spec 0009) |
| chat button | label | `details.image_url` set: "Send payment confirmation"; null: "Chat with support" (AC-4) |
| support card on the page | shown or not | `canChat && !(showLipaNamba && status.lipa_namba)` in `Subscription.vue` (AC-15) |
| email line | address | `frappe.conf.get("books_support_email")` read directly in `lipa_namba.details()` (the support chat block exists only when chat is on), as `support_email` |
| `get_state` request | `lipa_namba_hash` | `lipa_namba_refused_hash` if set, else `lipa_namba_image_hash` when its file exists, else null; sent only when `offered_plan()` is ClickPesa |
| `get_state` answer | image bytes | the settings `image` File document's `get_content()`, hashed again before sending, base64 encoded |
| file name on the customer site | `<hash12>.<ext>` | first 12 hex of `hash`; extension from the byte signature (`jpg`, `png` or `webp`), never from a sent content type |
| settings validation | plan amount to compare | the enabled, not test only ClickPesa Yearly Books Plan's `amount` |
| desk record | `amount_expected`, `plan` | as 0034 desk records: the ClickPesa Yearly plan the site is offered, at creation |
| confirm | `paid_on` | the dialog's Data field text exactly as typed, read in the shop zone (`Books Hosted Site.time_zone`, else `Africa/Dar_es_Salaam`) and turned into UTC by `billing.statement_time` |

### Key invariants

- Payment details exist in one place: Books Lipa Namba Settings. No code file carries them (AC-5).
- A cached image is written only when its bytes hash to the signed `hash` (AC-9); the signature on the `get_state` answer covers the bytes.
- The image bytes travel only when the hashes differ, so a normal pull stays small.
- Only `billing.confirm_lipa_namba`, run by a Billing Manager, changes billing for a Lipa Namba payment (spec 0008 AC-7 as adapted in 0034).
- The cached image is a plain public file, never a File document, so a locked site can update it (the wildcard `refuse_when_locked` doc event never fires).
- Writes to Books Subscription stay in `state.py` under `_locked_facts()`, after the control call has returned.
- An old cached file is deleted only after the commit, so a rolled back write never points at a deleted file.
- A PayPal site never sends the hash, so it never gets bytes. A site that switches from ClickPesa to PayPal keeps stale fields and a file, which is harmless because the show rule hides the panel.

### Security model

- Settings: Billing Manager writes; System Manager and Removal Manager read; no one deletes. This follows every other billing record (`doctype/AGENTS.md`).
- The image is a payment QR meant to be shared, so a public file on both sites is fine. Nothing secret is cached.
- `get_state` stays signed both ways; the image can't be swapped by anyone without the site's `control_secret`.
- No personal data is added. The WhatsApp message carries only the site address and amount.

### Configuration required

- No new config keys. The Billing Manager fills Books Lipa Namba Settings after the control site deploy: the image, `number` `67249290`, `account_name` `LIPA CHARLES KENEDY NKONOKI`, `whatsapp_number` `255632668049`, then `enabled`.

### Critical test scenarios

- Happy path, a ClickPesa site with billing down and the image cached: the panel shows the image, number, Copy, amount and one full width "Send payment confirmation" button, no WhatsApp button, and the "Questions about your subscription?" card is gone, verifies **AC-15**, **AC-1**, **AC-2**, **AC-4**, **AC-6**, **AC-10**
- Swap: replace the image on the control site; the next pull downloads it once, the old file is deleted, and a second pull sends no bytes, verifies **AC-7**, **AC-8**, **AC-9**
- Tampered bytes (the hash doesn't match) or a non image file: the old copy is kept, `lipa_namba_refused_hash` is set, one error is logged, the next pull sends the refused hash and gets no bytes, and plans still load, verifies **AC-8**, **AC-9**
- Swap with a state that isn't newer and the same price: the new fields are committed anyway, verifies **AC-9**
- Missing block (control site answers without it): the fields and file stay, verifies **AC-9**
- Cached file deleted by hand: the panel falls back to AC-3, and the next pull sends a null hash and downloads again, verifies **AC-3**, **AC-8**
- Settings save with `image_amount` 300,000 while the plan is 120,000: refused, verifies **AC-7**
- Disabled settings: the fields and file are cleared and the panel shows "Ask us how to pay.", verifies **AC-3**
- PayPal site: the request sends no `lipa_namba_hash`, no block comes back and no panel shows, verifies **AC-1**, **AC-8**
- Old customer release calls `report_lipa_namba`: it gets signed 409 `plan_not_offered`, no record and no email, verifies **AC-11**
- Confirm as a Billing Manager on Asia/Tokyo, and again as one with no User time zone, typing `2026-12-08 13:00` for a Nairobi shop: `paid_on` is stored as 10:00 UTC both times (browser test), verifies **AC-13**
- Settings permissions: a System Manager can read but not write; a Books User or Billing Manager with no role gets nothing, verifies **AC-7**
- Number grep: `67249290` and `255632668049` appear in no code file, verifies **AC-5**
- 375px and 1280px, English and Swahili, with the full screen view open: no sideways scroll, verifies **AC-14**
- Instruction line: a locked site reads "...so we can unlock your books.", a `grace` (or `renew_soon`) site reads "...so we can renew your subscription.", a trial (unlocked) site with billing down reads "...so we can activate your subscription.", each in English and Swahili, verifies **AC-2**, **AC-14**
- A status only refresh that turns `locked` on while the panel is open: the line changes to "unlock" and the image, number and amount stay, verifies **AC-2**

## Build plan

Tracer Bullet: the first slice carries one image from desk to the page end to end, then the rest thickens it.

1. Control: Books Lipa Namba Settings single, plus its tests, satisfies **AC-7**
   - schema exported from desk, and permissions
   - `validate`: the number rules, the Pillow content, size and pixel checks, `image_amount` against the plan, and `image_hash` from `get_content()`
2. Control: the `lipa_namba` block in `get_state`, plus tests, satisfies **AC-8**
   - read the hash from the body
   - bytes only when enabled and different
   - hash the bytes again before sending
3. Customer: Books Subscription fields and patch, satisfies **AC-8**, **AC-9**
   - new fields, including `lipa_namba_refused_hash`; the patch `retire_lipa_namba_reports.py` hides and clears the two retired fields
   - `pull_state` sends `lipa_namba_hash` for a ClickPesa site (refused hash, else the cached hash when its file exists, else null)
   - a new `lipa_namba.store_image(block)` checks and writes the file (temp name, then `os.replace`)
   - a new `state.save_lipa_namba(...)` saves the fields under `_locked_facts()`, separate from `apply_synced_state`
   - the pull commits whenever those fields changed, and an `after_commit` hook removes every other `books-lipa-namba-*` file
4. Customer: `lipa_namba.details()` reshaped to the new block (`image_url`, `alt`, `number`, `account_name`, `amount`, `amount_text`, `currency`, `whatsapp_url`, `support_email`), with the file exists test and the exact WhatsApp templates; constants removed, satisfies **AC-1**, **AC-2**, **AC-3**, **AC-4**, **AC-5**, **AC-6**
5. Frontend: `LipaNambaPanel.vue` rewritten (image with alt text, Copy, amount, instruction line, WhatsApp, chat or email line, full screen view, Save image, no image state); `SubscriptionStatus` type and `getLipaNambaPendingNote` removed; the show rule kept. Run it against a local control bench (thin thread done here), satisfies **AC-1**, **AC-2**, **AC-3**, **AC-4**, **AC-10**
6. Customer: retire `report_lipa_namba` (method, re-export, `ALLOWED_METHODS` entry and allowlist test), `mark_lipa_namba_reported`, the pending clear in `set_facts`, and their tests, satisfies **AC-11**
7. Control: `report_lipa_namba` answers signed 409 `plan_not_offered` after verification; the rejection email text changes; tests updated, satisfies **AC-11**, **AC-12**
8. Control: Confirm dialog `paid_on` becomes a Data field with the `YYYY-MM-DD HH:mm` pattern, checked on the server in `billing.statement_time`, satisfies **AC-13**
   - the preview uses the same field
   - a Playwright desk test covers a Billing Manager on Asia/Tokyo and one with no User time zone
9. Swahili for every new or changed string in both repos; the layout checks at 375px and 1280px, satisfies **AC-14**
10. Update `verify.md` for this spec and the frontend number guard test (`lipa-namba-number.test.mjs`) to also cover `frappe_books/` and the WhatsApp number, satisfies **AC-5**
11. Wording amendment (2026-12-09), customer repo only, satisfies **AC-2**, **AC-4**, **AC-14**
   - `LipaNambaPanel.vue` takes `locked` and `phase` props from `Subscription.vue` and shows one of the three instruction lines (a small pure helper in `src/utils/subscription.ts` picks it, so a node test covers every phase)
   - `lipa_namba.whatsapp_url` uses the two "My confirmation message:" templates
   - `main.pot` (regenerated, not edited by hand) and `sw.po`: the five new strings with the Swahili above. Three retired strings are removed: "After paying, send us your M-Pesa message so we can unlock your books.", "I paid {0} by Lipa Namba for {1}. My M-Pesa message:" and "I paid by Lipa Namba for {0}. My M-Pesa message:"
   - tests, with no old literal left: in `frappe_books/tests/test_subscription_lipa_namba.py`, the English and Swahili WhatsApp messages; in `frontend/tests/ui/lipa-namba-panel.spec.ts`, `WHATSAPP_URL`, `INSTRUCTION` and the Swahili line, plus a `grace` case and a trial (unlocked) case; a node test for the line helper over every phase and for the refresh that turns `locked` on
   - left as they are, on purpose: the control site rejection email ("Send us your M-Pesa message again...", so no control release and no migration), the feature prose in `docs/scope/scope.md`, `rationale.md` and spec 0034 (history), the retired field description in `books_subscription.json`, and the user docs in `rarebooks-site` (checked: they don't quote this text)

12. Contact button amendment (2026-12-09), frontend only, satisfies **AC-3**, **AC-4**, **AC-14**, **AC-15**
   - `LipaNambaPanel.vue`: remove the `Send on WhatsApp` button and its `whatsapp_url` check from the button row; the chat button becomes `variant="solid"`, full width (`w-full` on the button, the row a plain block), labelled by `details.image_url` as in AC-4. Keep `data-testid="lipa-namba-chat"`
   - `Subscription.vue`: the support card's `v-if` becomes `canChat && !(showLipaNamba && status?.lipa_namba)` (a small computed keeps it readable)
   - `main.pot` regenerated and `sw.po`: add "Send payment confirmation" with "Tuma uthibitisho wa malipo"; remove "Send on WhatsApp" (the panel was its only user)
   - tests: `frontend/tests/ui/lipa-namba-panel.spec.ts` asserts no `lipa-namba-whatsapp` in both states, the new label and full width (the button's box width equals the button row's) with an image, "Chat with support" without one, and the support card (`subscription-support-chat`) absent while the panel shows and present when it doesn't; `support-chat.spec.ts` still opens the card on a page with no panel
   - left as they are, on purpose: the server `whatsapp_url` and its templates and tests, the control site field, and the rejection email, which still says "on WhatsApp or in the support chat" (a control release for one sentence isn't worth it; customers who write on WhatsApp are still served)
   - `verify.md`: steps that expect Send on WhatsApp now expect the chat button

## Migration plan

**Strategy**: staged deploy, control site first (live sites run 0034).

**Phases**:
1. Deploy `rarebooks_control` (steps 1, 2, 7, 8). Older customer sites ignore the new `lipa_namba` block, because `pull_state` reads only `state` and `plans`, and they never send `lipa_namba_hash`, so they never get bytes. Their report calls now get `plan_not_offered`, so they send people to the support chat.
2. As a Billing Manager, fill Books Lipa Namba Settings and turn it on. The attached image says TSH 300,000 while the plan is TZS 120,000, so do one of these: set `image_amount` and change the plan to match, upload a matching image, or upload one with no amount and leave `image_amount` empty. The save refuses a mismatch.
3. Deploy `frappe_books` (steps 3 to 6, 9, 10) with `bench migrate`. Each ClickPesa site downloads the image on its next pull (when someone opens the Subscription page after the plans cache expires, within an hour).

**Rollback**:
- Reverting the customer release is safe. Cached files and the new columns stay, unused, and the control site's block is ignored.
- Reverting only the control site, while customers run 0035, is also safe: answers then lack the block, which changes nothing (AC-9). Sites keep their cached image, and the report endpoint comes back.

**Risks**:
- The order is flexible. The control site's `_verify_site` and `_store_facts` read named keys only (`api.py:252`, `:270`), so an unknown `lipa_namba_hash` is ignored. Control first is still the better order, so sites get the image on their first pull.
- A site that never pulls while the control site is up shows the no image panel (AC-3) until it does.
- A full site restore can bring back fields without the file; the file exists test and the null hash recover it on the next pull.
- `get_state` answers grow by the image size (base64, about 1.35 times the file) once per swap per site.

## Consequences

**Positive**:
- You change the image, number or WhatsApp number in desk with no release, and every TZS site picks it up.
- The page is simpler: no form, no report endpoint, no ops email, no waiting note.
- The fallback still works during an outage, because each site keeps its own copy.
- The time zone bug in Confirm is fixed on the path that is now the only one.

**Negative / tradeoffs**:
- Matching a payment to a site is manual again: you read the WhatsApp or chat message and create the desk record yourself. There is no queue of reports.
- The image can disagree with the plan price if you change one and not the other; the page amount comes from the plan, the image amount from you.
- A swap reaches a site only at its next pull, which can take up to an hour after the plans cache expires, and only when the page is opened.
- WhatsApp messages sit outside RareBooks, so there is no audit trail of what a customer sent until you record it.
- Since 2026-12-09 the chat opens empty: the customer types or pastes the M-Pesa message themselves, where WhatsApp had the shop and amount written for them. The chat still tells you the shop through the visitor attributes (spec 0009).
- A user without support chat and without `books_support_email` has no contact option on the panel.

**Neutral**:
- Two Books Subscription columns stay in the database, unused.
- `whatsapp_url` and its two message templates are still built on every `get_subscription` call, unused by the page.
- `Page` records from 0034 stay as history.

## Follow-up

- [ ] Before you turn the settings on, settle the amount: the image says TSH 300,000, but the plan is TZS 120,000 (AC-7 refuses a mismatch when `image_amount` is set).
- [ ] Decide later whether WhatsApp comes back (a panel only change) or goes for good (remove `whatsapp_url`, its templates and Swahili lines, then the control site `whatsapp_number` and the rejection email wording).
- [ ] Later, once no live site runs the 0034 customer release, remove the control site `report_lipa_namba` endpoint entirely.
