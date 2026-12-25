# 0046. Rationale: TikTok and Meta pixels on the store

## Context

Shops bring buyers to their store from TikTok, Instagram and Facebook ads. Without a report of what those visits lead to, the ad networks can't find more buyers and the shop can't tell which ad paid off. Shops can't edit the store's pages, and letting them add their own scripts would put unknown code on the address where their books live.

Several forces pull against each other:
- **The store is private by design.** Specs 0041 to 0044 allow one inline script, no outside file and no analytics. This feature has to change that without losing what the rules protect.
- **The thank you page's address is a key.** Anyone with `/order/<token>` can read the order, and pixels send the page's address. The usual place to report a purchase is the one place it must not happen.
- **The checkout form holds a name, phone and address.** Both networks offer automatic matching, which reads form fields and is switched on in the shop's own ad account. Meta documents a line that stops button and page data, but neither network documents page code that stops automatic matching. TikTok's file also reports clicks and page titles by itself, seen when its real file was run on the store on 2026-12-25; no page code to turn that off was found.
- **Most shops sell in Tanzanian shillings.** TikTok's list of supported currencies doesn't have TZS. Meta's list doesn't either, though it doesn't say whether it covers pixels. Meta marks value and currency as required for Purchase.
- **Buyers are on cheap phones and mobile data.** Leaving for the thank you page can cut off a request, and feature 48 needs pixels out of the first paint.
- **Personal data.** Tanzania's Personal Data Protection Act 2022 expects informed consent and easy withdrawal. No rule written for pixels or cookies was found.

## Options considered

### Option 1: Browser pixels loaded by the store's own script on chosen pages

The store loads each network's file itself, late, on a fixed list of pages, and sends Purchase from `/checkout` after removing the form.

**Pros**:
- Works with the ids alone, no keys to paste.
- The page list and the missing form protect the order key and buyer details, whatever the shop's ad account says.

**Cons**:
- Misses blocked and cut off events.
- An outside file runs on the store's address.

### Option 2: Server side events from Books

Books sends each event to the networks from the server, as spec 0039 does for RareBooks' own ads.

**Pros**:
- Not affected by ad blockers or slow phones. No outside script.

**Cons**:
- Each shop must make and paste a secret access token.
- Good matching needs hashed buyer details or browser cookies, which only a pixel sets.
- The scope puts it in Deferred.

### Option 3: Pixels in a hidden frame

A small page of the store in a hidden frame loads the networks' files, so they see only that page's address and no form.

**Pros**:
- Could report from any page, the thank you page too.

**Cons**:
- The networks would see one address for every page, which breaks audiences built on addresses, and their test tools may not follow a frame. Neither behaviour is documented.
- On the same address the frame is no real wall; on another, cookies and matching suffer.

### Option 4: The networks' standard code on every page

Paste both base codes in the shared layout and report Purchase on the thank you page, as most guides show.

**Pros**:
- Least work, and exactly what the networks describe.

**Cons**:
- Sends every order's key to two ad networks, and lets automatic matching read the checkout form.
- Repeats Purchase each time the thank you page is opened.

## Rationale

Option 4 is ruled out by the order key and the form. Option 2 asks too much of a shop owner today, but stays the natural next step, and the event id is ready for it. Option 3 rests on behaviour nobody documents. Option 1 keeps to documented calls and puts the protection in the choice of pages, which a test can check (basis: spec 0044 AC-15; Meta Pixel advanced page; TikTok advanced matching page).

The engineer chose notice plus opt out over a banner. A banner would be the stronger legal footing, but most buyers ignore banners, and this design sends no buyer details. The follow up asks for a legal check. They also chose never to send buyer details, guests only, the grand total, and Add to cart only from its button.

Purchase waits at most 2 seconds, then is remembered for 24 hours. Repeating an event is worse than losing one here: neither network's pages that were read say that two browser events with one id count once, so the store guards against repeats itself and sends the id as a second line of defence (basis: idempotency keys; Meta Pixel reference).

TikTok's own click and page title reports were found after the build. They hold no buyer details, because the pages that load a pixel show none and link to no order. So the choice was to accept them, name the presses in the notice, and make sure the opt out stops them, through the two consent calls TikTok documents (basis: data minimisation; TikTok consent mode page). Holding consent off between events would hide them too, but TikTok doesn't describe that use and an event could be lost.

For currency, a wrong number is worse than none, so with no rate the value is left out. The rate is typed by the shop because an outside rate service adds a failure for little gain in ad reports.

## References

**Project sources**:
- `frappe_books/store/AGENTS.md`, script, guest and privacy rules of the store
- Spec 0039 (server side events for RareBooks' own ads), spec 0040 AC-5 and AC-11, spec 0041 AC-18 to AC-21, spec 0042 AC-17, spec 0043 AC-19 and AC-22, spec 0044 AC-13 to AC-15, AC-20 and AC-23
- Scope features 46 to 49 in `docs/scope/scope.md`

**Practices & standards**:
- Idempotency keys for anything that must count once
- Global Privacy Control, the browser signal
- Data minimisation: don't send what isn't needed

**Links** (read on 2026-12-25):
- TikTok, About Parameters (currency list): https://ads.tiktok.com/help/article/about-parameters
- TikTok, Standard Events: https://ads.tiktok.com/help/article/standard-events-parameters
- TikTok, Advanced Matching for Web: https://ads.tiktok.com/help/article/advanced-matching-web
- TikTok, Pixel Consent Mode: https://ads.tiktok.com/help/article/about-tiktok-pixel-consent-mode
- Meta Pixel reference (events, required values, `eventID`): https://developers.facebook.com/docs/meta-pixel/reference
- Meta Pixel advanced (`autoConfig`): https://developers.facebook.com/docs/meta-pixel/advanced
- Meta Pixel advanced matching: https://developers.facebook.com/docs/meta-pixel/advanced/advanced-matching
- Meta supported currencies: https://developers.facebook.com/docs/payments/reference/supportedcurrencies
