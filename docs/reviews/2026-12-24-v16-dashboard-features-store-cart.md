# Review, v16-dashboard-features (store cart), 2026-12-24

**Reviewed by**: Sonnet (author on Opus)
**Scope**: 26 files, commits acbb0781 to 7ee48d4d against 6e6d3efe (scope item 43, spec 0043)
**Verdict**: Approve with nits

## Summary
The change adds the buyer's cart at `/cart` and one guest method that prices it live and draws it on the server. It is careful work: input is cleaned, names are escaped, nothing is written, and the tax sums match the invoice rule. I found no security hole, no blocker and no major problem. The real issues are narrow: the script can overwrite a buyer's quantity on an unpriced line, some price changes are never told, and a few spec sentences promise a little more than the code gives.

## Minor

### 🟡 Touching an unpriced line with low stock overwrites the buyer's quantity, `frappe_books/templates/store/cart_script.html:340` and `:388`
Traced.

**Problem**: A line with no price keeps the buyer's quantity (`cart.py:160`). With 3 in stock and 7 asked, the box is drawn as `max="3" value="7"`. `setQty` clamps to `max`, finds 3 is not the drawn 7, and saves 3. The `focusout` handler calls it, so only tabbing or tapping through the box is enough. Pressing plus does the same, so "One more" turns 7 into 3.

**Why it matters**: AC-9 says such a line stays with its quantity unchanged, and the script's own comment says it writes only what the buyer changed. It needs a price that was removed after the item was added, and stock from 1 to 5.

**Suggested fix**: Save only when the buyer changed the value from the one drawn, or draw no quantity box on a line with no price (change the spec if you choose that). Add a browser test that focuses and leaves the box on such a line.

### 🟡 A price change on a line that can't be ordered is never told, `frappe_books/store/cart.py:237`
Traced. The spec and the code agree, so this is a gap in both.

**Problem**: `_price_changes` skips lines that are not orderable, but `quote` returns the new price in `seen` for every line (`cart.py:65`) and the script saves it. An item is added at 10,000, sells out, and goes to 12,000. You open the cart and see no mark. When stock returns you open it again and still see no mark. A removed price is saved as 0, so later the buyer reads "Price changed from TSh 0 to TSh 12,000".

**Why it matters**: The user story says the buyer is told when a price changed since they added the item. The total on screen is still right, so nobody is charged an unseen amount.

**Suggested fix**: Keep the old seen value for a line that can't be ordered, instead of replacing it. Never treat 0 as a price the buyer saw. Amend AC-10 to match.

### 🟡 With `localStorage` set to null, the cart page is only a heading, `frappe_books/templates/store/cart_script.html:150`
Run in node with a stub page.

**Problem**: Some embedded browsers give `null` for `localStorage` and do not throw on access. Reading it then raises a `TypeError`. `onRefused` rethrows everything that is not a `DOMException`, so the page shows no message, no empty state and no WhatsApp link.

**Why it matters**: AC-16 asks for the blocked message and the WhatsApp link when reading storage throws. A buyer who opens the shop inside such an app has no way to order from this page. The item page handles the same case.

**Suggested fix**: Treat a missing `localStorage` as blocked storage, and test it.

### 🟡 One AC-18 sentence disagrees with the code, and no test covers it, `docs/specs/0043-store-cart/index.md:45`
I ran Frappe's argument type check on the signature on its own. I did not call the endpoint.

**Problem**: AC-18 says a `fulfil` that isn't an object counts as no choice. A string or a list gets 417 from Frappe before `quote` runs. A `seen` or `lines` of the wrong type does too. The tests send only objects and nothing.

**Which side is right**: The code. AC-18 also gives the typed signature `dict | None`, and the script only sends an object or null. A caller with a broken type should be refused. The spec sentence is wrong, and it matters a little because spec 0044 builds on it.

**Suggested fix**: Say in AC-18 that a wrong type is refused with 417, and that only an object with bad contents counts as no choice. Add one test. Note also that these refusals happen before the rate limit counts the call, and that a POST with no `lines` at all is a 500 that lands in the Error Log (traced, not run).

### 🟡 The sales invoice applies pricing rules that the cart never sees, `frappe_books/store/totals.py:16`
Traced.

**Problem**: With `enable_pricing_rule` on, `BooksSalesInvoice.set_prices` calls `pricing.price`, which can change rates, add discounts or add free items. The cart reads only store prices and tax. `test_the_total_is_a_draft_invoices_total` passes the rates in by hand and leaves rules off.

**Why it matters**: The spec promises that the total the buyer agrees to is the total they are charged. This is not broken today, because no order exists yet. It will be when spec 0045 turns an order into an invoice.

**Suggested fix**: Decide in spec 0044 or 0045: either the store invoice ignores pricing rules, or the cart applies them. Then add a test with a rule turned on.

### 🟡 Exact stock from 6 to 19 can be worked out, `frappe_books/store/cart.py:148`
Traced. This follows the spec (AC-8, second case).

**Problem**: A line flips from orderable to "Try fewer" exactly at the stock count. A guest who sends a few different quantities learns the number, for each pickup point too.

**Why it matters**: Spec 0042 keeps counts above 5 private. No such number is ever printed, but a rival can still find it up to 19.

**Suggested fix**: Accept it and write it under the spec's tradeoffs, or drop that case and let checkout refuse.

## Nits
- ⚪ `cart_script.html:318`, a 429 on the first load leaves only the message and "Try again", with no stored lines and no WhatsApp link. Buyers who share a carrier address could meet this (traced).
- ⚪ `cart_script.html:326`, `showFailed` and `showEmpty` clear the cart without the `swapping` guard and `showFailed` does not move focus. Focus inside the cart is lost. A browser that fires `focusout` on removal could also save a half typed quantity. I am not sure of that part (traced).
- ⚪ `cart.html`, the notices area is not a live region, as the spec asks, so a screen reader is not told of a removed item, a lowered quantity or a changed price (traced).
- ⚪ `cart_script.html:274`, price notices do not name the item, so two items with the same old and new price show one notice. AC-10 asks for that text (traced).
- ⚪ `cart.py:41`, a changed stored cart with more than 50 lines gets 417 on every try, shown as "Check your connection", with no way to remove a line. A name over 140 characters is ignored and never cleared from the browser (traced).
- ⚪ `test_store_cart.py:540`, the leak test looks for "18%", which the cart never formats, so that check proves nothing. It does not look for a price list name, which AC-20 names (traced).
- ⚪ `frappe_books/store/AGENTS.md:5`, `:41` and `:44`, still says the cart is not built and the script makes no network request. It also asks for every store path in the redirect list, and `/checkout` is not there. Run `/sync`, and add `/checkout` to `subscription/address.py` with spec 0044 (traced).

## Strengths
- The listed check compares names exactly in Python, so MariaDB's loose matching can't let `hammer` stand for `Hammer`.
- The guest method is small and safe by shape: POST only, no cookies, at most 50 lines, no whole document reads, and a fixed set of answer keys that a test pins.
- Money stays `Decimal` from price to total, tax is rounded per line and per rate as the invoice does it, and a test holds the two together.
- A missing pickup location counts as no stock rather than all stock.
- The script handles late and stale answers well: it aborts, compares a snapshot of the browser keys, and locks Checkout while prices are pending. Tests cover two tabs, the timeout and held answers.
- I saw no harm outside the cart from the shared changes. `available_quantities` without a location asks what it asked before, the redirect list only gains `/cart`, and the new rounding to 6 places only removes float noise on the item page.
- The `max` helper problem from the item page review is fixed.

## Test coverage
Good. Python tests cover states, bad input, the rate limit, stock per point, escaping, tax and a locked site. Playwright covers the main flow, editing, fallbacks, keyboard and phone width. The gaps are the ones above: wrong argument types, pricing rules on, leaving the box on an unpriced line, `null` storage and a 429 on first load.

## Checked by running
- Ruff 0.14.10 check and format check pass on `frappe_books`.
- The 30 new strings in `sw.po` are translated, none is fuzzy, and the placeholders match.

## Not checked
- I did not run the Python, node or Playwright suites, and I started no server or database. `verify.md` is the author's record, not mine.
- I did not look at the page in a real browser, on a real phone or with a screen reader.
- I did not judge the quality of the Swahili text.
