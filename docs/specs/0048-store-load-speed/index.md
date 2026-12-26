# 0048. Store load speed on cheap phones

**Date**: 2026-12-26
**Status**: In Progress

## Summary

The online store will open fast on a cheap phone with a slow connection. Today every card loads the shop's original photo, which can be 5 MB. A background job will make small, light copies of each item photo, the banner and the logo, and the pages will use those. The first view of a page must appear within 2.5 seconds and download at most 300 KB. Pictures the store shows will also lose their hidden photo data, such as the place they were taken.

## Requirements

**User stories**:
- As a buyer on a cheap phone, I want a store page to open quickly, so that I don't give up on the ad or link I tapped.
- As a buyer who pays for data, I want to look at a shop without spending megabytes.
- As a shop owner, I want to upload photos straight from my phone and not think about their size.
- As a shop owner, I want my photos to not say where they were taken.

**Acceptance criteria**:

*The target*

- **AC-1**: Speed. On a public staging store, with no pixel set, the median of 3 Lighthouse mobile runs on home, a group page and an item page shows LCP (when the biggest thing on screen appears) ≤ 2.5 s, CLS (how much the page jumps) ≤ 0.1 and TBT (time the phone is too busy to answer) ≤ 200 ms. The profile is Lighthouse's own slow 4G phone, run with `--throttling-method=devtools`, so the browser really is slowed down. The store has a banner, a logo, at least 3 groups of 8 or more items, one group of 24 or more, and real phone photos.
- **AC-2**: The server's share. On the same three pages, the server's answer time (`time_starttransfer` minus `time_appconnect` in `curl`, median of 5 after one warming call) should be at most 800 ms. If it is more, the extra is taken off the LCP before it is compared with 2.5 s, the numbers go into `verify.md`, and a follow-up is opened on hosting. That alone doesn't keep this feature open.
- **AC-3**: With both pixels set, no request goes to an ad network before the window `load` event, and AC-1's LCP and CLS limits still pass. TBT is written down with no limit, since that code is TikTok's and Meta's. Spec 0046's loading rules don't change.
- **AC-4**: Data. A first visit to home, a group or an item page downloads at most 300 KB before the buyer scrolls. That counts the page as sent (compressed) and every picture, on a 412 by 823 screen at 1.75 pixel density on the slow 4G profile, with no pixel set. The connection matters: on a slow one Chrome loads pictures further down the page, about 22 cards on home instead of 14.

*The small copies*

- **AC-5**: What is made. Each is a WebP, upright, with no hidden photo data:

  | Copy | Shape | Sizes tried, px | Limit (1 KB is 1024 bytes) |
  |---|---|---|---|
  | `store_image_small` | square, cut from the centre | 360, 300, 240 | 10 KB |
  | `store_image_medium` | square, cut from the centre | 720, 600, 480 | 50 KB |
  | `logo_small` | whole logo, fitted in a square | 176 | 6 KB |
  | `banner_small` | whole banner, by width | 720, 600, 480 | 40 KB |
  | `banner_large` | whole banner, by width | 1440 | 150 KB |

  - For each size, WebP quality 75, 65, 55 and 45 are tried in that order; the first result within the limit wins. If none fits, the last one is kept.
  - Each is made from the full size public picture, never from the 1200 px share copy, which would be too small for a wide photo.
  - A copy is never larger than its source. A square's side is at most the photo's short side.
  - A banner taller than one and a half times its width is cut from the centre to that shape first. The page never shows more of it.
  - Transparent parts stay transparent. A photo with its own colour profile is changed to standard colours (sRGB); a profile that can't be read is ignored.
  - The rules for what can be read (formats, whole files only, at most 64 million pixels) are those of spec 0047 AC-10 and AC-12.
- **AC-6**: One job. The copies are made by the jobs of spec 0047 (`update_share_images`, `update_missing_share_images`), with the same queueing, lock checks, stop rules and fresh transaction before each write. A save never makes, waits for or fails over a small copy. The work is split into four picture sets, each done and committed on its own:

  | Set | Source | Marker (what it was made from) | Copies |
  |---|---|---|---|
  | Item | `store_image` | `share_source` | `share_image` with its size, `store_image_small`, `store_image_medium` |
  | Shop share picture | `banner`, else `logo` | `share_source` | `share_image` with its size |
  | Logo | `logo` | `logo_source` | `logo_small` |
  | Banner | `banner` | `banner_source` | `banner_small`, `banner_large`, `banner_width`, `banner_height` |

  - A set's copies are written together and emptied together, with one exception: when an item's share picture can be made but a small copy fails, the share picture is kept, both small fields stay empty and the failure is logged. The daily job tries those again (AC-7).
  - Everything the job does is per set: the check under the lock compares that set's source, marker and every copy; the commit, the error log and the list of what was already tried in this run are per set too. So one failing settings set never skips the other two.
  - When a deleted address is found in several sets, each of them is handled.

  `banner_width` and `banner_height` are the size of `banner_large`.
- **AC-7**: When a set needs work: its source differs from its marker (for an unlisted item, only if it has a copy to take away, as in spec 0047 AC-11); or a copy's file is missing from the disk; or, for an item listed in the store, `share_image` is set but a small copy is empty, which is an item published before this spec or one whose small copies failed. An unlisted item never needs work for that last reason, so an item taken off the store keeps its share picture (spec 0047 AC-15). A source that can't be made into a picture stores the marker with empty copies and is not tried again. A patch queues the catch up job once, for pictures already in the store. `queue_missing` uses the same job id as the other catch up calls, so two patches in one update queue one job.
- **AC-8**: Deleting. When a source's File is deleted, every copy of its set goes offline and its marker is emptied, by the rules of spec 0047 AC-15. When the File of any one copy is deleted, the whole set's copies go and the marker stays, so they are not made again until the source changes. Equal pictures share one address, so before a File row goes, the job and the hook leave out every address that any set of the same record still uses, as a copy or as a source. Bytes go only when no File row has the address. A set deletes only File rows whose name starts with its own prefix (see Value sourcing).
- **AC-9**: Nobody edits the fields. The nine new fields are hidden, read only and `no_copy`. Both controllers put back the stored values on every save and start empty on a new record, as spec 0047 AC-14 does for the `share_*` fields. The job writes without touching `modified`.

*The pages*

- **AC-10**: Which picture shows. A small copy is used only while its marker equals the current source; otherwise the page shows the full picture, as today. With no picture, the placeholder shows, as today.

  | Place | Picture |
  |---|---|
  | Cards on home, group, search and "More from", and cart lines | `store_image_small` |
  | Item page, main picture | `store_image_medium` |
  | Header logo, closed page logo, browser tab icon | `logo_small` |
  | Banner below 720 px screen width | `banner_small` |
  | Banner from 720 px | `banner_large` |

- **AC-11**: The banner is a `<picture>` with one `<source media="(min-width: 720px)">` for the large copy and the small one as its `<img>`, so a phone never takes the large one whatever its pixel density. It carries `width` and `height`, so nothing jumps. While only the full banner exists it has neither, as today.
- **AC-12**: Order of loading. Exactly one picture on a page has `fetchpriority="high"` (load this first): the banner on home, else the first card with a picture on home, group or search, and the main picture on an item page. It is never `loading="lazy"`. The other `loading` rules stay as in spec 0041 AC-7: the first four cards at once, the rest lazy.
- **AC-13**: Facts and previews keep their pictures. The facts block still names the full `store_image` and the full `logo`, and preview tags still use the share copy (spec 0047 AC-7, AC-16).
- **AC-14**: What a guest gets. `public_settings()` gains two worked out keys: `logo_small` (an address or `None`) and `banner_copies` (`{small, large, width, height}` or `None`), both `None` unless current. The marker fields never reach a page. Every address still passes `_image_url`.

*Clean photos*

- **AC-15**: Every picture the store shows is clean. `images.public_url` always gives the address of a file with no hidden data:
  - A private source is copied, cleaned (changes spec 0040 AC-9 only in the cleaning).
  - A public source is cleaned too. If that changes nothing, its own address is kept. Otherwise the store uses a new clean copy, and the shop's own file is left alone. So a public source must now also be a JPEG, PNG or WebP of at most 5 MB.
  - Deleting the shop's own file doesn't take the store's clean copy down, as is already so for a private source. To take a picture down, remove it from the item or settings, or delete the store's copy.
  - `images.is_usable` follows the same rules, so a logo filled in from Print Settings never refuses the first save.
- **AC-16**: How it is cleaned. Hidden data is cut out of the file without encoding the picture again, so it is quick and loses no quality:
  - JPEG keeps its picture data, `APP0`, the colour profile (`APP2` with `ICC_PROFILE`) and `APP14`. Every other `APPn` block, every comment and anything after the end of the main picture is dropped (phones put a second picture or a short video there).
  - PNG keeps only `IHDR`, `PLTE`, `IDAT`, `IEND`, `tRNS`, the colour blocks (`cHRM`, `gAMA`, `iCCP`, `sBIT`, `sRGB`, `cICP`) and `pHYs`. Every other block, known or not, and anything after `IEND` is dropped.
  - WebP keeps only `VP8X`, `VP8 `, `VP8L`, `ALPH`, `ANIM`, `ANMF` and `ICCP`. Every other chunk is dropped, and the header flags and total size are put right.
  - If the photo said it must be turned, a new EXIF block with only that one value is added.
  - Cleaning a clean file gives the same bytes.
  - With Frappe's own "Strip EXIF tags from uploaded images" setting on (its default), saving a JPEG that still holds the turn value makes Frappe turn the picture itself and encode it once more. That is accepted: the result is still clean and upright, though it loses its colour profile, so colours may shift slightly.
- **AC-17**: What can't be cleaned. The rule is where the file goes wrong:

  | Where it breaks | What happens |
  |---|---|
  | It ends inside the picture data (JPEG after its first scan starts, PNG `IDAT`, WebP `VP8 `, `VP8L`, `ALPH` or `ANMF`), or right after it | Saves, as today, with what is there |
  | It ends inside a block that is dropped anyway | That block goes; the save is refused only if no picture data came before it |
  | Anything else before the picture data can't be followed | The save is refused with today's message, "The image could not be prepared for the online store." |

*Proof*

- **AC-18**: The guard. A Playwright test in the existing browser suite opens home, a group and an item page on the AC-4 screen and slowed connection, and fails above 300 KB, above 0.1 CLS, or when a page asks for a full size picture. It rests on these, or it proves nothing:
  - its helper runs the copy job itself, since CI has no queue worker;
  - its photos are detailed like real ones, each one different (equal ones share an address and load once), with card copies of 5 KB or more on average;
  - it counts the HTML compressed, since `bench serve` may send it plain.
- **AC-19**: Repeat visits. On staging, `verify.md` records whether HTML comes compressed, and the `Cache-Control`, `ETag` and `Last-Modified` headers of a `/files/` picture. Copies keep random names, so a new picture always has a new address and a long cache time is safe to add later. This spec sets none.

## Decision

**Chosen option**: Option 1: small WebP copies made ahead of time by the background job of spec 0047, with their addresses in hidden fields.

The pages stay as they are, server drawn with inline styles and one script; only their pictures change.

Calls made while writing:
- **A limit per copy, not one fixed quality.** Home can only stay under 300 KB if no card is heavy: about 22 cards at 10 KB, a 40 KB banner, a 6 KB logo and under 20 KB of HTML. Runner up: a fixed quality of 75, where one detailed photo came out at 34 KB.
- **`<picture>` for the banner rather than `srcset` widths.** With widths, a phone with a sharp screen picks the large file. Runner up: `srcset` with `sizes`.
- **The size name, not a list of sizes, in the fields.** Runner up: one JSON field, which can't be checked or searched as easily.
- **Cutting the hidden data out rather than saving the picture again.** Publishing runs in batches of 50 inside one web request, and decoding 50 big photos could pass its time limit. Runner up: Pillow, which is less code but slower and loses quality.
- **The script and styles stay inline.** They are about 12 KB compressed. Runner up: a separate cached file, which adds a request to the first visit, the one that matters.

**Implementation skills**: `frappe-app-dev` (`frappe/skills`, `.agents/skills/frappe-app-dev/`) · `code-style` (`frappe/skills`, `.agents/skills/code-style/`) · `web-perf` (the Lighthouse runs) · `playwright-best-practices` (the AC-18 test)

## Rationale

Reasoning, options and measurements: see [rationale.md](rationale.md).

## Feature design

**Data model sketch** (signed off by the engineer): nine fields in one migration. No new DocType, link or index.

| Record | Field | Type | Required | Notes |
|---|---|---|---|---|
| Books Item | `store_image_small` | Data | no | `/files/...` |
| Books Item | `store_image_medium` | Data | no | `/files/...` |
| Books Store Settings | `logo_small` | Data | no | `/files/...` |
| Books Store Settings | `logo_source` | Data | no | the `logo` it was made from |
| Books Store Settings | `banner_small` | Data | no | `/files/...` |
| Books Store Settings | `banner_large` | Data | no | `/files/...` |
| Books Store Settings | `banner_source` | Data | no | the `banner` it was made from |
| Books Store Settings | `banner_width` | Int | no | pixels, of `banner_large` |
| Books Store Settings | `banner_height` | Int | no | pixels, of `banner_large` |

Each filled address points to one public `File` attached to the same record, with no field name. Items reuse the existing `share_source` as their marker.

**State transitions** (per set, worked out and never stored):

| State | Marker | Copies | Page shows | Leaves it when |
|---|---|---|---|---|
| None needed | empty, and no source | empty | placeholder, or nothing | a source appears |
| Missing or old | differs from the source | any | full picture | the job runs |
| Made before this spec (items) | equals the source | only `share_image` | full picture | the job runs |
| Small copies failed (items) | equals the source | only `share_image` | full picture | the daily job makes them, or the source changes |
| Ready | equals the source | all set | small copies | the source changes, a File is deleted, or a file is lost |
| Can't be made, or a copy deleted | equals the source | all empty | full picture | the source changes |

**Files**:
- `store/sharing.py`: the four sets, and the job for each. `_state`, `_needs_work`, `_update`, `_drop_copy` and `on_file_trash` assume one picture per record today, so they change to work per set.
- New `store/pictures.py`: making pictures (the share picture code moves here from `sharing.py`) and `clean(content)`.
- `store/images.py`: `public_url`, `is_usable`, and cleaning in the copy.
- `store/settings.py`: one helper that gives a copy only while it is current, used by the catalogue, cart, item page and `public_settings()`.
- `store/catalogue.py`, `cart.py`, `pages.py`; `templates/store/` (`base.html`, `header.html`, `closed.html`, `home.html`, `item.html`, `item_card.html`, `grid.html`, `cart_line.html`).
- The two doctypes and their controllers; `Item.ts` and `StoreSettings.ts` (`omitFields`); `patches/make_store_small_images.py`, `patches.txt`.
- Tests: `test_store_pictures.py`, more in the existing `test_store_*.py`, the helper in `tests/online_store.py`, and `frontend/tests/ui/online-store-speed.spec.ts`.

**API surface**: no new method and no new address.

| Function | Key inputs | Key outputs | Auth | Key errors |
|---|---|---|---|---|
| `sharing.update_share_images(items, settings)` | item names, whether the settings too | every set of each record matches its source | not whitelisted | as spec 0047 AC-12 |
| `sharing.update_missing_share_images()` | none | every set that needs work, AC-7 | not whitelisted | as spec 0047 AC-12 |
| `pictures.clean(content)` | bytes | the same picture without hidden data | internal | raises when the blocks can't be followed |
| `images.public_url(doc, url, label)` | a File address | the address of a clean public file | internal | `StoreImageError` refuses the save |
| `public_settings()` | none | today's keys, `logo_small`, `banner_copies` | internal | none |

**Value sourcing**:

| Action | Value | Source |
|---|---|---|
| Card | picture | catalogue row `image_small`, worked out in `build_catalogue` from `store_image`, `share_source`, `store_image_small`; else `store_image` |
| Cart line | picture | the same three fields, added to the live read in `cart._listed` |
| Item page | main picture | `store_image_medium`, added to `pages.ITEM_PAGE_FIELDS`, checked against `share_source` and `store_image` from that same read; else the card's full `store_image` |
| Header, closed page, tab icon | logo | `public_settings()["logo_small"]`, else `logo` |
| Banner | two addresses, width, height | `public_settings()["banner_copies"]`, else `banner` with no size |
| Facts | item picture, shop logo | `store_image` and `logo`, unchanged. The card's small picture gets its own key (`picture`), so `item["image"]` stays full size |
| First to load | which picture | worked out per page: `store.banner`, else the first card with a picture |
| Copies | size and quality | the AC-5 table |
| Copies | file name | a prefix plus 16 random characters: `share-`, `small-` and `medium-` for an item, `share-` for the shop share picture, `logo-` for the logo, `banner-` for the banner |
| Clean copy | file name | `store-` plus 16 random characters, never the name of its source |
| Clean copy | which way up | the EXIF orientation of the source |
| AC-1, AC-2 | timings | Lighthouse and `curl` on staging |
| AC-4 | bytes | the browser's own count for pictures; the HTML compressed with gzip when it came plain |

**Key invariants**:
- A copy whose marker differs from the current picture is never shown.
- A picture on a page is never missing because a copy is: the full one stands in.
- Every store picture made or saved from now on is free of hidden data.
- Only the job writes the nine fields, and never through the File hook.
- Before a File row or its bytes go, every address any set of the record still uses is left out, sources included: two copies of a tiny photo, or a logo and banner made from the same picture, can be the same file.
- The job writes around the controller, so it calls `clear_catalogue()` once at the end of a run that changed an item. That call only waits for a commit and a rollback drops it, so it is made in a `finally`, after the last rollback, and followed by a commit. Also, the File hook calls it when it empties an item's copies. If a job dies first, the kept list expires within a minute.
- The catalogue's kept rows change shape, so `CACHE_KEY` changes with them. Otherwise rows kept by the old code break pages for up to a minute after an update.

**Security model**: Guests read only addresses of public files, as today. The job and helpers can't be called over the API, and the marker fields are never exposed. Copies are made only from public pictures. Removing hidden data protects shop owners' personal data (home addresses in phone photos). It does not clean the private originals staff see, nor a public file the shop made itself.

**Configuration required**: none in the app. AC-1 to AC-3 and AC-19 need the public staging store of specs 0046 and 0047.

**Critical test scenarios**:
- Happy path: publish an item with a 4 MB phone photo; before the job the card shows the full picture; after it, the card has the 360 px copy, the item page the 720 px one and the facts the full one; verifies **AC-5**, **AC-6**, **AC-10**, **AC-13**
- Weight: a very detailed photo steps down in quality, then in size, to 10 KB; a plain one stays at 360 px; verifies **AC-5**
- Shapes: a 4000 by 1000 photo, a sideways one, a 200 px one, a see through logo, a very tall banner, a CMYK JPEG, one with a wide colour profile and one with a broken profile; verifies **AC-5**
- Races: the photo changed while the job runs; two jobs at once; a form opened before the job and saved after; an API caller who sends `logo_small`; verifies **AC-6**, **AC-9**
- Old items: `share_image` set and small copies empty gets its small ones; an unlisted one keeps its share picture and gets none; a photo that can't be read is not tried again; a small copy that fails leaves the share picture and is tried the next day; one failing settings set leaves the other two done; two patches queue one job; verifies **AC-7**
- Deleting: the source, each copy on its own, two items with equal photos, a tiny photo whose two copies are the same file, one tiny picture used as logo and banner, and a banner set to the store's own large copy; verifies **AC-8**
- Stale: change the photo and open the page before the job runs; the old small copy never shows on cards, the item page or the cart; verifies **AC-10**
- Update: rows kept by the old code in Redis don't break a page; verifies **AC-10**
- Banner: right file at 375 px with pixel density 3 and at 1280 px; no jump; one `fetchpriority` on each page, with and without a banner, and when the first card has no picture; verifies **AC-11**, **AC-12**
- Key set: the pinned `public_settings()` test holds the two new keys and no marker; verifies **AC-14**
- Cleaning: a JPEG with a GPS place, XMP, a comment and a second picture after the end; a PNG with text; a WebP with EXIF; a PNG and a WebP with an unknown block; each reads back the same pixels, the right way up, with no hidden data; twice gives the same bytes; each row of the AC-17 table in all three formats; verifies **AC-15**, **AC-16**, **AC-17**
- Public source: a public photo with a GPS place gives a new clean copy and leaves the file alone; a clean one keeps its address; a public GIF or SVG logo is refused, and is left out when it comes from Print Settings; verifies **AC-15**
- Time: publishing 50 items with 5 MB photos in one call stays well inside the web request's limit; verifies **AC-16**
- Pixels: with both set, no ad network request before `load`; verifies **AC-3**
- Locked site: the job writes nothing and pages show what they have; verifies **AC-6**

## Build plan

Tracer Bullet: one item goes from its photo to a light card on a real phone profile before anything is widened.

1. **Thin thread**: write down today's numbers on staging first (AC-1's pages, server time, headers). Then the migration with all nine fields, `pictures.py` with the two item copies, the item set in the job, the controller guard, the catalogue and its new cache key, and the card and item page. Measure again. Satisfies **AC-2**, **AC-5**, **AC-6**, **AC-9**, **AC-10**, **AC-13**, **AC-19**
2. **Every page**: cart lines, the logo and banner sets, `public_settings()`, the closed page and tab icon, the banner's `<picture>`, and what loads first. Satisfies **AC-5**, **AC-6**, **AC-10** to **AC-14**
3. **Upkeep**: old items, lost files, deleting and the patch. Satisfies **AC-7**, **AC-8**
4. **Clean photos**: `pictures.clean`, `public_url` and `is_usable`. Satisfies **AC-15**, **AC-16**, **AC-17**
5. **Guard**: the helper with detailed photos and the browser test. Satisfies **AC-4**, **AC-18**
6. **Proof**: the Lighthouse runs on staging, with pixels off and on. Satisfies **AC-1**, **AC-2**, **AC-3**

## Consequences

**Positive**:
- In a mock of the pages, home went from over 11 MB to 262 KB, and its banner from 62 seconds to 2.
- Shop owners do nothing: any phone photo works.
- A test stops heavy pictures from coming back.

**Negative / tradeoffs**:
- A very detailed photo looks soft on a card, and on computers with sharp screens all small copies are a little soft.
- Up to three more public files for each item with a photo, and more work for the background job.
- For a few seconds after a save, buyers get the full picture. If the queue is stuck, until the daily job runs.
- A picture that can't be made small stays heavy, with only an Error Log entry to say so.
- Our own code now reads JPEG, PNG and WebP blocks. It is small, but it must be tested with odd files.
- A public GIF or SVG logo that was accepted before is now refused.

**Neutral**:
- One migration, one patch, no new service or setting.
- `sharing.py` now also keeps the store's small copies. Its job names stay, so jobs queued before an update still run.

## Follow-up

- [x] Amend on build (done 2026-12-26): 0040 AC-5 (two keys) and AC-9 (cleaning, public sources); 0041 AC-7 (card picture, `fetchpriority`) and AC-19 (the cache key); 0042 AC-3 and AC-16 (`store_image_medium` in the item read); 0043 AC-4 (three fields in the live read) and AC-11; 0047 AC-11 to AC-15 (sets), and close its follow-up on hidden photo data. Then `frappe_books/store/AGENTS.md`.
- [ ] From AC-2: if the server is over 800 ms, decide on hosting region or a CDN.
- [ ] From AC-19: if Frappe Cloud sends no cache time for `/files/`, ask whether it can be set for the store's copies.
- [ ] Pictures already in a test or staging store keep their hidden data. Republishing doesn't clean them, since the stored copy is kept: remove the picture, save, and choose it again. No released shop has any.
- [ ] Deferred: tell the owner in Books when a picture couldn't be made small.
