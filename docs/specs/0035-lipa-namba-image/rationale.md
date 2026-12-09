# 0035. Lipa Namba fallback as a swappable payment image: rationale

## Context

Spec 0034 built a Lipa Namba fallback for Tanzanian sites whose ClickPesa checkout fails. The page lists the network, the number and the account name as text, all held in a Python module. Customers type their M-Pesa transaction ID into a form. The control site keeps each report as a Books Lipa Namba Payment, emails ops, and a Billing Manager confirms it. 0034 is live on some sites.

Running it showed costs. The payment details live in code, so changing the number, the name or how the payment card looks needs a release of the customer app. The typed ID flow added an endpoint, a record state matrix, an ops email, a waiting note and a lock allowlist entry, all to collect a string that customers often get wrong. And in practice customers already send their M-Pesa SMS over WhatsApp or chat. The verify run on 0034 also found that the desk Confirm dialog stores the wrong payment time when the Billing Manager's own time zone differs from the system's.

You have a ready made Vodacom TIPS payment card (QR, number, name, amount) and want it shown as is, swappable at any time from the control site. After paying, the customer should send their confirmation through the support chat or WhatsApp (`255632668049`).

Forces at play:
- The fallback appears exactly when the control site may be unreachable, so anything the page needs must already be on the customer site.
- Payments must still change billing only through a checked confirm (spec 0008 AC-7 as adapted in 0034).
- Live sites run 0034, so the change must not break older releases.
- A phone user can't scan a QR on their own screen; they need the number as text too.

## Options considered

### Option 1: Load the image straight from the control site

The settings hold the image on the control site, and `get_subscription` returns its public URL; the browser loads it from there.

**Pros**:
- Smallest change: no caching, no file writes on customer sites.
- A swap shows at once everywhere.

**Cons**:
- It fails in the very outage the fallback exists for: the control site is down, so the image is too.
- Needs a public control URL known to every site, and the browser leaks the visitor to the control site.

### Option 2: Cached copy sent inside the signed `get_state` answer (chosen)

Each ClickPesa site sends the hash of its cached image with every pull. The control site adds the image bytes only when the hash differs. The site checks the bytes against the signed hash and writes them as a plain public file.

**Pros**:
- Works during an outage and on a locked site.
- The existing signature covers the bytes, so no new trust path or endpoint is needed.
- Bytes travel once per swap per site.

**Cons**:
- A swap reaches a site only at its next pull (up to an hour after the plans cache expires).
- `get_state` answers carry a large payload once per swap.

### Option 3: Separate signed download endpoint

`get_state` returns only the hash, and the site calls a new signed `lipa_namba_image` endpoint to fetch the bytes.

**Pros**:
- Keeps `get_state` answers small and uniform.
- The download can be retried on its own.

**Cons**:
- One more endpoint, signature path and set of tests on both sides, for no gain at this size and frequency.
- Two requests where one does.

### Option 4: Ship the image in the app, with an override from the control site

The current card ships with `frappe_books`; the control site can push a replacement that the site caches.

**Pros**:
- A brand new site shows something even before its first pull.

**Cons**:
- The payment details live in code again, which is what this change removes (AC-5).
- Two sources that can disagree.

## Rationale

The outage force decides between Options 1 and 2. The panel's main trigger is "couldn't reach billing", so an image served from the control site would vanish exactly when needed. Caching on each site is the only way the fallback keeps working, and Option 2 caches with the least new machinery. It rides the pull every ClickPesa site already makes, and the signature that already protects billing state also protects the bytes. Option 3's separate endpoint would matter only if the image were large or changed often; it is one card, swapped rarely. Option 4 brings back the code copy this change exists to remove.

Dropping the typed ID flow follows from how customers really behave: they already send their SMS on WhatsApp or chat, and the form mostly produced reports to clean up. Keeping the desk record and `billing.confirm_lipa_namba` keeps the rule that a payment changes billing only through a checked, locked confirm. It also keeps the receipt, the Payment Event and the analytics event. The cost is honest: matching a payment to a site is manual again. The prefilled WhatsApp message (site address and amount) is what keeps that manual step cheap.

For older releases, the report endpoint answers `plan_not_offered` instead of disappearing. Older pages already map that code to "Send your transaction ID to us in the support chat" with the chat button, which is the new flow anyway, and the control site logs no errors. The Confirm time zone fix belongs here because desk confirm becomes the only path to apply a Lipa Namba payment, so its bug moves onto the main road.

Calls made without asking you:
- `whatsapp_url` is built on the server with `_()`, so translation stays in one place. The runner up was building it in the Vue page with `t`.
- The cached file is named by its hash, so browsers never show a stale card after a swap. The runner up was a fixed name with a cache buster query.
- The Confirm fix uses a plain text field with a `YYYY-MM-DD HH:mm` pattern, so Frappe's Datetime control (which converts between the user's and the system's time zone, differently by version) never touches the value. The runner up, undoing that shift in JS, depends on control internals the cross check flagged as version dependent.
- The image size cap is 2 MB and 4000 pixels per side: enough for a phone screenshot, and small enough for a signed JSON answer.
- An optional `image_amount` on the settings must match the plan, because Confirm refuses any payment that isn't `amount_expected`. A customer who pays what the image says would otherwise be refused. The runner up, a follow-up reminder, can't stop a mismatch going live.
- A refused image's hash is remembered and sent back, so the control site stops resending the same 2.7 MB answer every hour.

The cross check (another model, read only) on 2026-12-09 found these, all applied:
- the pull's commit rule (it commits only for a newer state or a price change)
- missing versus disabled blocks
- file write ordering
- byte signature checks
- where the support email comes from
- the public site address
- the time zone field
- the amount mismatch

It also confirmed that the control site ignores an unknown body key, so the deploy order is flexible.
