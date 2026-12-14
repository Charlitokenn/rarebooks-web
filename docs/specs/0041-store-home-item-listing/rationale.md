# 0041. Store home and item listing: rationale

Decision record for [index.md](index.md). /develop builds from index.md; this file explains why.

## Context

Slice 25 gives every shop a public online store on its own address while staff keep using `/books`. Spec 0040 settles the settings, the publish flag and three guest safe helpers (`store_is_open`, `public_settings`, `store_price`). Nothing yet decides how the root address serves the store, what a guest may read, or what the first page looks like.

The forces: buyers arrive from TikTok, Instagram and WhatsApp links on low end Android phones over mobile data, so the first paint must be light. The same pages must later carry link previews and structured data (feature 47) and meet a load target (feature 48), which both favour HTML built on the server. Today `/` on a site falls through to Frappe's default answer (the sign in page for a guest), `redirect_to_primary` moves `/` from the temporary `.frappe.cloud` name to the primary address (spec 0038), and the read only lock runs before every request (spec 0005). Many shops will never turn the store on, and their root must not change. Shops range from tens to a few thousand items, and Books Item has no display name separate from `item_code`, and no stock balance table (stock is a sum over the ledger).

Guests read without an account, so every guest read bypasses Frappe permissions and the location hooks of spec 0029; what reaches the page has to be bounded by code, not by roles. The slice is built as a thin thread first, so the store will exist before checkout (feature 44); a public store without a cart would mislead buyers.

## Options considered

### Option 1: Frappe website pages rendered on the server

A page renderer (Frappe's `page_renderer` hook, already used for the service worker) renders full HTML from Jinja partials and a cached catalogue. It claims `/` and the store paths only while the store is open or closed, and steps aside otherwise. A standalone base template replaces Frappe's website shell, so no Frappe assets load.

**Pros**:
- Smallest possible first paint; works without JavaScript; link previews and search engines see real content.
- No new build step, service or API; same deployment as today.
- Stepping aside keeps today's `/` without copying Frappe's answer; signed in users get the store too.
- Frappe already handles the lock, the redirect hook and Redis.

**Cons**:
- Hand written HTML and CSS, not the Vue components of /books; interactive parts (cart) need some plain JavaScript later.
- Relies on Frappe asking renderers before its own resolution, which a test must guard.

### Option 2: A second small Vue app at `/`

A separate Vite bundle, like `/books`, rendered in the browser from new guest JSON methods.

**Pros**:
- Reuses the team's Vue and Tailwind skills and components.
- Rich interactions (cart, filters) are natural.

**Cons**:
- The phone downloads and runs a JavaScript bundle before showing anything: slow on cheap phones.
- Link previews and search need server rendering added on top.
- Adds guest JSON methods, each a new public surface to secure and rate limit.

### Option 3: A Cloudflare Worker in front of each shop

An edge app on the `rarebooks.cc` zone renders the store from the site's guest API and caches at the edge.

**Pros**:
- Fastest answers worldwide, edge caching for ad traffic spikes.

**Cons**:
- Every shop's traffic and custom domain routes through new infrastructure; self hosted sites get nothing.
- Two systems must agree on what a guest may read; a new guest API is still needed.
- Much more to operate for a feature included in every plan.

## Rationale

Option 1 fits the two forces that matter most: buyers on cheap phones and slow data, and the later need for link previews and search. A server rendered page with inline CSS answers in one round trip, and features 47 and 48 extend it rather than fight it. It also adds no public JSON method, so the security boundary is two small functions with explicit field lists, already pinned by spec 0040's key set test. The cost is that the store's markup is separate from /books; the store is small (five page types), so that is acceptable, and the cart's interactivity is a contained amount of plain JavaScript.

Option 2 would be the natural choice for a team that lives in Vue, but its first paint and its extra public API work against the store's audience. Option 3 is faster still at scale, but nothing measured asks for it, and it would leave self hosted sites without a store.

Supporting calls made in the conversation: today's root stays for shops that never opened a store (so a hidden `store_ever_opened` flag records the first opening); the closed page never reveals a lock; the listing shows only a Sold out mark, never quantities; groups and items are alphabetical with sold out last and no new ordering fields; group sections of 8 with See all and 24 per page plain links keep pages light; search filters the cached catalogue in Python instead of querying with `LIKE`; a 60 second Redis cache, cleared on publish and price edits, carries ad traffic; English only until the Swahili store; no analytics on store pages; and a bench flag keeps the store hidden until checkout ships.

Small calls made here: the closed page answers 200 with noindex rather than 503 (a 503 reads as an outage to link preview bots and some apps); the catalogue cache holds every listed item, which stays small for a few thousand items, and all pages slice from it; CSS is inline because `/assets` is cached immutable for a year and a static file would need cache busting.

### Cross check changes

A read only cross check on a different model found that Frappe's home page hook changes `/` reliably only for guests (signed in users go through Frappe's own home page rules) and cannot hand back today's answer while the store is unused. The first draft therefore moved from a `www` page plus the home page hook to a page renderer that steps aside in state `default`. The same pass added: private cache headers with `Vary: Cookie`, clearing the cache after commit and on renames and deletes, draw time checks for values written straight to the database, strict page number parsing, group name encoding and the `_more` clash, a standalone base template, a real lock test, a rebuild lock on cache miss, and the correction that Frappe has no default rate limit for guest page requests. The engineer accepted all of them.
