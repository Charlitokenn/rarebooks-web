# Review, v16-dashboard-features, 2026-12-24

**Reviewed by**: Claude Sonnet 5.6 (author on Opus)
**Scope**: 48 files, `2b637ada..bbd00735` (spec 0041, "Store home and item listing"; PNGs skipped, only store strings checked in translation files)
**Verdict**: Changes requested

## Summary
The change adds server rendered store pages (home, group, search, policies, closed) through a page renderer that steps aside until a shop has opened a store. The guest facing core is careful: fields are named explicitly, values are escaped and checked again before they reach CSS or links, raw paths are decoded once, and the tests are thorough. The one item to settle before merge is that the preview flag hides only the public pages, not the Online Store screen that spec 0041 says should follow it. The rest are edge cases in page claiming and catalogue caching.

How to read this: "traced" means I read the code here and in Frappe 16.65.0 (`/home/user/fb/apps/frappe`). "Run" means I executed it. MariaDB and Redis were not running and I did not start them, so I ran no project tests. `verify.md` records the author's runs, not mine (its design picture check is still unticked).

## Major

### 🟠 The preview flag does not cover the Online Store screen, `frontend/src/utils/sidebarConfig.ts:46`
**Problem**: `books_store_preview` is read in one place only, `preview_on()` in `frappe_books/store/pages.py:42`, which `root_state()` uses. The `/online-store` screen, its sidebar entry, turning the store on, and bulk publish (with its public image copies) are not gated. Spec 0041 says the store stays behind the flag "so real shops never see half a store", and under *Configuration required* that the spec 0040 screen and sidebar entry follow the same flag. The matching Follow-up box is still unticked, and spec 0040 is marked done in the scope. For context: the screen came with spec 0040, is not part of this diff and is not one of AC-1 to AC-22, and the gap is a tracked follow-up that is still open. This finding alone sets the verdict.
**Why it matters**: If this branch reaches real shops before spec 0044, a Manager can fill in the screen, turn the store on, see a store address with Open and Copy buttons, and share that link. Buyers get Frappe's login page. Traced.
**Suggested fix**: Gate the screen and sidebar entry (and decide about publish) on the same flag, sent through boot. If the branch will not ship before 0044, record that decision in the spec and treat this as closed.

## Minor

### 🟡 The store takes over Frappe's maintenance page, `frappe_books/store/renderer.py:22`
**Problem**: `can_render()` looks only at the request address and ignores the page Frappe asked it to resolve. With `maintenance_mode` on and `allow_reads_during_maintenance` off, Frappe raises `SessionStopped` and then calls `get_response("message", 503)` to draw "Updating" (`frappe/utils/response.py:361`). For `GET /`, `/search`, `/group/...` or `/policies/...` on a site with an opened store, `StorePage` claims that call and answers with the store and status 200.
**Why it matters**: Buyers get a live looking page, or an error if the schema is half migrated, where Frappe meant to say 503. The same would happen to any other internal message page drawn during a request to a store address. Traced, not run. The setting is not the default.
**Suggested fix**: Decline in `can_render()` when `self.path` is Frappe's internal `message` page. `self.path` is reliable for that even though it is not for `/`, and it also covers `as_page()`, which can draw the same page with status 200.

### 🟡 A rebuild can still store old rows after a change, `frappe_books/store/catalogue.py:124`
**Problem**: `_build_and_store` reads the version number and then reads the database, but the request's database snapshot was already taken earlier (`root_state()` reads before this, and Frappe does not change MariaDB's default repeatable read). If another request commits and runs `_clear` between that first read and `frappe.cache.get(VERSION_KEY)`, the two version reads match and the old rows are cached.
**Why it matters**: An item just unpublished, or an old price, can stay visible for up to 60 seconds. This breaks the spec invariant that the cache "never keeps an old one". The window is a few milliseconds, so it is rare. Traced, not run. `test_a_list_read_before_a_change_is_not_kept` covers only a change made during the build.
**Suggested fix**: Read the version before the request's first database read, or start a fresh read transaction after reading the version (safe only because these requests write nothing), or accept it and correct the spec wording.

### 🟡 Waiting requests sleep the full 2 seconds after the builder gave up, `frappe_books/store/catalogue.py:61`
**Problem**: Waiters poll only for the cached list. When the lock holder does not store one (the version changed during its build, or the build raised), the lock is released but the waiters keep sleeping for up to 2 seconds (unless a new request rebuilds and stores the list first), then each builds its own list. Every Item insert bumps the version, published or not, because `has_value_changed` is true for a new document.
**Why it matters**: During an item import, or any steady run of item saves, concurrent store requests each hold a web worker for 2 extra seconds. Those workers also serve `/books`. Traced, not run.
**Suggested fix**: In the wait loop, stop as soon as the lock key is gone, then take the lock or build at once.

### 🟡 A 404 remembered before the flag is turned on stays, `frappe_books/frappe_books/doctype/books_store_settings/books_store_settings.py:107`
**Problem**: Frappe checks its `website_404` cache before any page renderer and the entry has no expiry. It is cleared here on a settings save. Turning the flag on does not clear it. So if a store was saved on with the flag off and someone visited `/group/Tools`, that address still answers 404 after the flag is set, until a settings save, cache clear or migrate.
**Why it matters**: A confusing dead page on test sites while the flag exists. Spec 0044's migrate would clear it. Traced, not run.
**Suggested fix**: Note "clear the cache after setting the flag" beside the set-config command.

## Nits
- ⚪ `frappe_books/store/catalogue.py:60`, the lock is deleted without an owner check, so a build longer than `LOCK_SECONDS` removes another request's lock.
- ⚪ `frappe_books/store/catalogue.py:72`, bulk publish of 500 items queues 500 identical after commit clears (about 1000 Redis calls); queue it once per transaction.
- ⚪ `frappe_books/store/pages.py:182`, a group named `.` or `..` gets a link that browsers collapse, so its "See all" page cannot be reached.
- ⚪ `frappe_books/store/renderer.py:18`, when `allow_cors` is set, Frappe replaces `Vary: Cookie` with `Vary: Origin`. `Cache-Control: private` still protects the page.
- ⚪ `frappe_books/store/catalogue.py:27`, the code and comments say "listed item", which `GLOSSARY.md` lists under *Avoid* for "Published item". Spec 0041 AC-6 uses the term for a narrower idea, so either use "published" or add the term to the glossary.
- ⚪ `frappe_books/store/AGENTS.md:5`, still says no page serves buyers, and the new renderer, pages and catalogue are not listed (run `/sync`).

## Query cost
Traced, not measured: one catalogue rebuild runs a fixed number of queries, however many items there are. The ledger sum filters on `item`, which is indexed. Item rows are read twice, the second time with an `IN` list of every published name (`store_prices`). Each request also parses the whole cached list, which the spec's design accepts. I see no query per item.

## Strengths
- The guest boundary is tight: the catalogue names its fields, only checked values reach CSS and `href`, and the leak test asserts that cost accounts, barcode, description, stock count and unpublished items are absent.
- Escaping is turned on in every template that prints data. I rendered five of the templates with plain Jinja and hostile values (run): no raw `<script>` came through.
- The raw path handling is careful (`%2F`, `%5Fmore`, absolute form request lines), and the move to the primary address keeps the same host whatever the path says.
- The default state claims nothing, and a test records Frappe's own answers to prove it.
- All 29 store strings found in `main.pot` have Swahili text in `sw.po` with matching placeholders (run). The `Previous` line removed from `sw.csv` is in `sw.po`.

## Test coverage
Strong: state rules, the locked and off closed page, listing filters, price and sold out rules, paging and search edges, escaping, cache clearing, lock waiting, Redis being down, redirects, and Playwright checks at phone and desktop widths. Not covered: a request Frappe answers with its own message page at a store address, a change committed between a request's first read and its version read, waiters after a build that stored nothing, and the flag's effect on the /books screen.
