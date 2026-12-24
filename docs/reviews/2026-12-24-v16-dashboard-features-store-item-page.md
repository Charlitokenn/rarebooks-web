# Review, v16-dashboard-features (store item page), 2026-12-24

**Reviewed by**: claude-sonnet-5-6 (author on Opus)
**Scope**: 32 files, commits 2fffd327 to e20481a0 (scope item 42, spec 0042)
**Verdict**: Approve with nits

## Summary
The change adds the public page at `/item/<name>` with live stock, a buyer facing store description and one inline cart script. It is small, follows the store's existing patterns, and I found no security hole and no broken acceptance criterion in normal use. The two real problems are that Frappe's HTML cleaner can quietly change a store description before buyers see it, and that the Python test meant to check the quantity box `max` reads a different attribute.

## Minor

### 🟡 A store description with a tag in it loses words and shows `&amp;`, `frappe_books/frappe_books/doctype/books_item/books_item.json:107`
Traced, and the cleaner was run on its own.

**Problem**: Frappe cleans a Small Text value on save when it contains something that looks like an HTML tag (`Document._sanitize_content`). The page then escapes the stored text again. For example `A & B <new> edition` is stored as `A &amp; B  edition`, and `Pack of 3 <br> & more` is stored as `Pack of 3 <br> &amp; more`. Buyers then read the letters `&amp;` where `&` was typed, and the word `<new>` is gone with no message. Text such as `Fits < 10 mm and > 5 mm` or `<3 years` is kept as typed. The 2000 character check (`books_item.py:148`) runs before the cleaner, so a saved value can also end up a little longer than 2000, and the next edit to the description is then refused although the manager typed less.

**Why it matters**: AC-4 says the page shows the description as escaped plain text. A shop that pastes text from another website can get garbled text on its public page. The tests write their attack strings straight to the database, so they never meet the cleaner.

**Suggested fix**: Either turn the cleaner off for this field (`ignore_xss_filter`), after checking that every place that shows it escapes it, or accept the behaviour and write it down. In both cases add a test that saves through the controller with a tag and an `&`. I did not check whether the 0041 policy texts behave the same way. That is outside this change.

### 🟡 The test for the quantity box `max` reads `data-max`, `frappe_books/tests/test_store_item_page.py:24`
Run.

**Problem**: `attribute(html, "max")` searches for `\bmax="`. The boundary `\b` also matches after the hyphen in `data-max="`, and `data-max` comes first in `buy_box.html`. So the checks at lines 72, 177 and 213 test `data-max` again and never test the input.

**Why it matters**: AC-5 and AC-6 ask for `max` on the quantity box. You could remove or break `max="{{ limit }}"` on the input and these tests would still pass. I saw no Playwright assertion on that attribute either, since the script clamps from `data-max`.

**Suggested fix**: Require a space before the attribute name in the helper, or match the `<input>` tag itself.

## Nits
- ⚪ `frappe_books/store/AGENTS.md:5` and `:41`, still says item pages are not built and store pages carry no scripts, and line 37 says pages draw only from settings and the catalogue. Run `/sync` so the next change does not follow the old rules (traced).
- ⚪ `frappe_books/templates/store/cart_script.html`, two lines for the same item are both counted, but Add to cart changes only the first (lines of 3 and 20 became 4 and 20 with "Added to cart."). The script never writes duplicates, so this needs a changed or foreign cart, and spec 0043 merges them on the server (run).
- ⚪ `frappe_books/store/pages.py:126`, a catalogue list cached by the old code has no `track_item`, so an item page opened within 60 seconds of a deploy would raise `KeyError`. It is behind the preview flag and fixes itself. I did not check whether your deploy clears Redis (traced).
- ⚪ `frappe_books/store/pages.py:155`, the parameter `inventory_on` has the same name as the function imported from `catalogue` (traced).
- ⚪ `frappe_books/tests/test_store_item_page.py:221`, the leak test does not look for a price list name, which AC-3 names (traced).

## Strengths
- The item is looked up in the catalogue first and every later read uses the row's own name, so a guest cannot reach an unlisted item through the address.
- Only the limit leaves the server as a stock number, and stock is read live for one item through the same function that will later hold orders.
- No database value or English text is written into the script. I rendered `item.html` with hostile values in plain Jinja with autoescape off by default, as Frappe has it, and only the one real script tag came out (run).
- Cart reading is defensive. I ran the script in node against a stub page: missing, `null` and array values count as empty and are replaced, and a read or write that throws shows the blocked message and the WhatsApp link.
- The permission level reset runs before `validate` on insert and save in Frappe, so the `has_value_changed` check does what its comment says (traced).
- Speed is fine. On top of the cached catalogue and the settings reads, the item page adds one stock sum on the indexed `item` column and one `store_description` read (traced, not timed).
- Ruff 0.14.10 check and format check pass on `frappe_books` (run).

## Test coverage
Good. Python tests cover routing and odd names, the not found cases, every stock case, escaping, permissions and the length rule. Playwright covers adding to the cart, clamping, damaged and full carts, blocked storage, Share, no JavaScript and phone width. The gaps are the two above: the input `max` and a description that goes through Frappe's cleaner.

## Not checked
- I did not run the Python, node or Playwright suites, and I started no server or database. `verify.md` is the author's record, not mine.
- I did not check nginx in front of the site. Its rewrite rules could matter for unusual item names, such as ones ending in `.html` or `/`.
- I did not look at the page in a real browser or with a screen reader, or on a real phone.
- For the `.pot` and `.po` files I only looked over the store strings.
