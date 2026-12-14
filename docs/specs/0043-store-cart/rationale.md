# 0043. Store cart: rationale

Decision record for [index.md](index.md). /develop builds from index.md; this file explains why.

## Context

Spec 0042 already stores the buyer's cart in the browser under `books_store_cart_v1`, holding only item codes and whole quantities, on purpose: prices must never be trusted from the browser. The scope asks for a cart page that survives a reload, lets the buyer change quantities and remove items, shows the subtotal, the delivery fee or pickup, and the total, checks prices and stock again on the server, shows a changed price or a sold out item to the buyer instead of charging it silently, and offers a way back when empty.

The server can't see `localStorage`, so the page needs some way to get the lines to the server and live numbers back. The store so far is plain HTML built on the server, with one inline script, no JSON method and no network request (specs 0041 and 0042). Buyers are on cheap phones and slow mobile data, and some arrive through a shared carrier IP. Signed in staff browse the store too, and Frappe 16 refuses a POST from a signed in session that has no CSRF token.

Several numbers are less simple than they look. Books adds item tax on top of the price (the item's `tax`, else its group's, in `accounting/invoice.py`), so a total without tax would differ from what checkout charges. Stock is a sum over the ledger by location, and spec 0040 AC-17 says the cart must show whether the chosen pickup point's location has the quantity, while spec 0041's `available_quantities()` only sums every location. Spec 0040 also leaves delivery unclear: holds at `delivery_location`, yet it accepts promising stock that sits elsewhere. And because the cart stores no price, "a changed price" has no baseline unless something records the price the buyer saw.

## Options considered

### Option 1: Server drawn shell, one guest method that returns the cart as escaped HTML

`/cart` is a shell. The shared script POSTs the stored lines, the fulfilment choice and the seen prices to `frappe_books.store.cart.quote`, which checks everything live, renders the cart fragment with Jinja, and returns it with the corrected keys.

**Pros**:
- All money formatting, wording and escaping stay on the server, as in specs 0041 and 0042.
- A POST body has no URL length limit, so 50 lines of long item codes are fine.
- The script stays small: swap in HTML, save what came back.
- Checkout can reuse the same method's building blocks.

**Cons**:
- A new guest JSON method with no cache in front, so it needs a rate limit and input limits.
- The page shows nothing useful without JavaScript, and each change is a round trip.
- Signed in staff need a CSRF token rendered into the page.

### Option 2: Guest method returns JSON, the script draws the cart

Same method, but it returns data and the script builds the DOM.

**Pros**:
- Smaller answers; the script can update one line without redrawing the cart.

**Cons**:
- Formatting and every message must be passed to the script or done there, which spec 0042 forbids (no English text in the script).
- More script, and every value must go in with `textContent`, a second place where escaping can go wrong.

### Option 3: Cart in the URL, page drawn fully on the server

The script reloads `/cart?lines=code:qty,...` and the renderer draws the whole page; no JSON method.

**Pros**:
- No new API, no CSRF question, works with Back and plain links.

**Cons**:
- Long item codes can push 50 lines past an 8 KB request line, which fails before Frappe sees it.
- Every quantity tap reloads the whole page, and the cart ends up in logs and shared links.

## Rationale

Option 1 keeps the property that makes the store safe and simple: the server is the only place that formats, words and escapes anything. It costs one guest method, and that cost is bounded: 50 lines at most, a few indexed queries per call, 60 calls a minute per IP, read only. Option 3 looked simplest, but its URL limit fails in exactly the shops with long codes and its full reloads are worst on slow phones. Option 2 moves formatting into the script, against spec 0042's rule.

The price baseline comes from recording the price shown at Add to cart in its own key, not in `books_store_cart_v1`. This keeps spec 0042's "codes and quantities only" contract and still catches the common case: a buyer adds today and comes back tomorrow. The mark shows once. Checkout's guard (spec 0044 refuses when its total differs from the one the cart showed) covers any change after the cart view. The fulfilment choice also has its own key, because spec 0042's writer rewrites the whole cart value and would erase anything else stored in it.

Tax goes into the cart total through one shared `store_totals`, because a cart total before tax would make checkout look like a silent change. Delivery stock uses the total across locations, matching what the listing and item page promised. Quantities above stock are lowered with a message rather than blocking. Lines that can't be ordered stay visible but out of the total, so a buyer can switch pickup point instead of losing them. Each of these follows the scope's rule that nothing is charged silently, while keeping the buyer moving toward checkout.

The engineer picked each of these in the design conversation, with no override of a recommendation.

### Cross check changes

A read only review by another model found 20 gaps, and the engineer chose to apply every recommended fix. The ones that changed the design:

- Frappe's Jinja environment does not escape by default, so every store partial now wraps its body in `{% autoescape true %}`. The same holds for specs 0041 and 0042.
- The script sends JSON with `Content-Type: application/json` and reads Frappe's `message` wrapper.
- The cart follows spec 0042's stock limit (a count only when 5 or fewer are left). Too much for a larger stock shows "Try fewer" with no number.
- The server never writes quantities into the key, so trying pickup points can't shrink the cart. It only drops unlisted items and decides the choice and the seen prices.
- Notices are returned apart from the HTML and stay for the page view. The seen prices read at page load are reused for every quote in that view.
- The quote call omits cookies, so it is always a Guest call. This removes the CSRF token and the failures when a session changes.
- One `build_cart` holds every cart rule, so checkout can't drift from it. The cart no longer saves a total; checkout's guard uses its own page.
- The rate limit is 300 a minute, because many buyers share a carrier IP, and a 429 keeps the last answer on screen.
