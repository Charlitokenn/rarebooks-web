# 0042. Store item page: rationale

Decision record for [index.md](index.md). /develop builds from index.md; this file explains why.

## Context

Spec 0041 lists published items on the shop's root address as plain HTML built on the server, with a 60 second cached catalogue, no JavaScript, and cards that link to `/item/<item_code>`. Nothing yet draws that page. The scope asks for one page per published item with images, description, price, stock state and units, where a buyer can add a quantity up to what is available, and where an unpublished or deleted item shows a not found page.

Several forces pull against each other. Spec 0041 promises buyers never see a stock quantity, but limiting a quantity box to what is available puts that number in the page. The cart is feature 43, yet Add to cart has to do something now for the page to be tested end to end. Books Item has one `image`, one free `description` that staff use for internal notes, and extra units in `uom_conversions`; spec 0040 left it to this spec to decide whether an item needs more than one image and how a description reaches guests. Buyers still arrive on cheap phones from TikTok and WhatsApp links, so the page has to stay light, and a link shared from the page must open the same shop address.

Stock in Books is a sum over the ledger, not a stored balance, and spec 0044 will subtract held quantities inside spec 0041's `available_quantities()`. Any availability the page shows has to go through that one function.

## Options considered

### Option 1: Server rendered page, live stock for this item, a small inline cart script

The existing store page renderer draws `/item/<code>` from the cached catalogue, plus a live stock sum for this one item and a direct read of a new Managers only `store_description`. One shared inline script writes a versioned `localStorage` key on Add to cart, fills the header count on every page, and handles Share.

**Pros**:
- Keeps spec 0041's one answer, no bundle approach; the page works without JavaScript except Add to cart, which falls back to a WhatsApp order link.
- Stock is right when the buyer acts, and the limit shows a count only when it is low.
- The cart contract exists now, so the page is testable end to end and spec 0043 only builds on it.
- No new public JSON method.

**Cons**:
- Ends spec 0041's script free rule.
- One database query per item view.
- The listing and the item page can disagree for up to 60 seconds.

### Option 2: Fully cached page, no script until feature 43

Everything, including a capped quantity, comes from the 60 second catalogue. The buy box is drawn but disabled until spec 0043 wires a script.

**Pros**:
- No query per view and no JavaScript yet.
- Listing and item page always agree.

**Cons**:
- The limit can be a minute old when a buyer acts, which matters most for the last few units.
- The page can't be tested end to end until 43, against the Tracer Bullet approach.
- The catalogue would carry a capped quantity for every item.

### Option 3: Server side cart in a signed cookie

Add to cart is a plain form POST that stores the cart in a signed cookie and redirects back, so it works with no JavaScript at all.

**Pros**:
- Works on any browser, script or not.
- The server always knows the cart.

**Cons**:
- A new public POST endpoint, with CSRF handling for guests and its own abuse surface.
- Every request carries the cart, and every add is a full page reload on slow data.
- Spec 0043's "kept in their browser" cart would have to be built around a cookie.

## Rationale

Option 1 fits the two forces that matter most for this page: buyers act on stock, so stock must be fresh when they press Add to cart, and the slice is built as a thin thread, so the page has to add to a real cart now. One indexed sum for one item per view is a small, measured cost, far below the load the catalogue cache already absorbs. A small inline script is the least JavaScript that delivers a cart kept in the browser, and keeping it to codes and quantities means the browser is never trusted for a price. Option 2 saves a query but serves stale limits at exactly the moment they matter, and delays testing. Option 3 works without JavaScript, but it opens a public write endpoint and makes every add a reload on slow mobile data, which is worse for the audience.

Calls the engineer made in the conversation: one image (a gallery can be its own feature); a new Managers only `store_description` so staff notes stay private; the stock unit only and whole numbers only, so the cart, hold and checkout carry no unit factor; the low stock line at 5 or fewer with a limit of 20 otherwise; live stock on this page; write the cart to browser storage now; no Add to cart for a 0 price; a back link, Ask on WhatsApp, More from this group and Share; Add to cart inline under the price; the 0041 look with no new screenshot; adding to an existing line up to the limit; the cart count on every store page; and a store 404 page for missing items.

Small calls made here: the item is matched by exact code in the catalogue, so the page can never show more than the listing would (runner up: a direct database read, which would need its own copy of the listed item rules). Stock is rounded down to whole units, so 0.5 left reads as sold out, because a buyer can only order whole units. The cart holds at most 50 lines, to keep spec 0043's server check bounded. Database values reach the script only through `data-*` attributes, never inside script text, so escaping stays Jinja's job. The page link for WhatsApp comes from `store_url`, so a message never carries a temporary `.frappe.cloud` address. The cart count shows the total quantity, the usual meaning of the badge.

### Cross check changes

A read only cross check on a different model, checked against Frappe's source, found that `request.path` is already decoded, so item codes with `/`, `%` or `?` need the raw request URI split before decoding. It also found that Frappe guesses a response's type from a dot in the path (so the renderer sets `text/html` itself), and that an item with no ledger rows is missing from the stock result. The same pass added: the bare `/item` route, a pure `item_limit(row, n, inventory_on)`, the cart rules for lines already above the limit and for bad lines, when clamping runs, translated script messages through `data-msg-*` attributes, a visible fallback link when storage is blocked (the `<noscript>` one never shows with JavaScript on), the `[hidden]` CSS rule, a recount on `pageshow`, the store name fallback and not found title, a length check only on change, the advisory nature of the limit, and the full list of spec 0041 amendments. The engineer accepted all of them.

### Change after the review (2026-12-24)

The fresh model review found that Frappe cleans a Small Text value that holds an HTML tag, and does it after `validate`. Unknown tags vanish and `&` is stored as `&amp;`, so buyers would read garbled text with no warning to the shop. AC-4 now refuses a tag with a message. Runner up: turn the cleaner off for the field with `ignore_xss_filter`. It was turned down because Desk's report view shows Small Text unescaped, so a stored tag would run there.
