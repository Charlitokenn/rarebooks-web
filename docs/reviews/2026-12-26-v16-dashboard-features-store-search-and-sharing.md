# Review, v16-dashboard-features, 2026-12-26

**Reviewed by**: Claude Sonnet (author on Claude Opus)
**Scope**: 36 files, store search engines and link sharing (spec 0047), `969621df..HEAD`
**Verdict**: Approve with nits

## Summary
The change adds preview tags, canonical addresses, a sitemap, robots rules, facts for search engines and a background job that makes a small share copy of each picture. It is careful work: I found no path that puts private or unpublished item data on a public page, sitemap or tag, no way to break out of the facts block or a meta tag, and no way for a user to set the `share_*` fields. The points to fix are narrower: one transparency case in AC-10, a few job and file edge cases, and context docs that were not updated. AC-19 (the real apps and Google's tool on public staging) is still unproven.

## Minor
### 🟡 Some see through PNGs are not put on white, `frappe_books/store/sharing.py:494`
**Problem**: `_on_white` converts to RGBA only when the mode is not `RGB` or `L`. A PNG in mode `RGB` or `L` can still mark one colour as see through (a `tRNS` chunk). Those skip the white background. I reproduced it with `make_picture`: an `L` picture came out black where it should be white, and an `RGB` one kept its key colour. A 16 bit grey PNG (`I;16`) also came out all white.
**Why it matters**: AC-10 says transparent parts go on white. Image optimisers can write a logo in this form, and a dark logo on black gives a blank preview. The test covers only `RGBA`, `LA` and palette pictures.
**Suggested fix**: Decide on `has_transparency_data` rather than the mode, and scale 16 bit grey down before converting. Add both forms to the test.

### 🟡 Two items with the same photo can lose the copy's bytes under two workers, `frappe_books/store/images.py:178`, `frappe_books/store/sharing.py:440`
**Problem**: Frappe gives equal bytes one address across records. Job A replaces item 1's copy while job B makes item 2's copy of the same old picture. B finds item 1's File row still committed, takes its address and inserts its own row, not yet committed. A commits, `delete_unused` sees no other row and removes the bytes. B then commits a row for a missing file. Traced, not reproduced. It needs more than one long queue worker and very close timing.
**Why it matters**: `share_source` already matches, so neither a save nor the daily check remakes it. The item keeps a dead `og:image` until its photo changes. Spec 0040 copies have the same pattern.
**Suggested fix**: Let the job check that the file is on disk after its commit and write it again if not, or let the daily check treat a `share_image` with no file as missing.

### 🟡 A save flow that commits per row queues one job per row, `frappe_books/store/sharing.py:275`
**Problem**: Names are collected until the next commit. Data Import commits after each row (`data_import/importer.py:351`), so an import that publishes items with pictures queues a job for each. Traced, not run.
**Why it matters**: AC-11 expects one job. While the import holds the long worker, these jobs pile up, and after about 500 queued Frappe refuses every new job on that queue, not only the store's. The bulk publish action itself (at most 500 items, one commit) is fine.
**Suggested fix**: Queue with a fixed `job_id` and `deduplicate`, with the job finding its own work, or skip queueing during an import and let the catch up job run once.

### 🟡 A lock that arrives while a job runs is not seen, `frappe_books/store/sharing.py:310`, `:331`
**Problem**: `clock.is_locked()` reads the subscription through `frappe.get_cached_doc`, which keeps the record in `frappe.local.cache` for the whole job. A state pushed by the control site mid run is not read again. A lock that comes from the date passing is still seen. Traced from `redis_wrapper.py`.
**Why it matters**: AC-12 says the jobs check before each record and stop. The catch up job can go on writing for up to 20 minutes. The lock test locks before the job starts.
**Suggested fix**: Clear the cached subscription record, or read the facts fresh, before each record.

### 🟡 The store's context file was not updated, `frappe_books/store/AGENTS.md:47`
**Problem**: Line 47 still says the item page adds only live stock and `store_description`; it now also reads `store_image` and the four `share_*` fields. The file does not list `sharing.py`, the two new files `StorePage` serves (line 12) or the new `File` hook (line 25). The amendments to specs 0040, 0041, 0042 and 0046 that spec 0047 lists under Follow up are not made either.
**Why it matters**: The next change to the store will be made from rules that leave out the hook order and the rule that only the job writes the share fields.
**Suggested fix**: Run `/sync` and make the listed amendments before merge.

### 🟡 The settings half of the race handling has no test, `frappe_books/tests/test_store_sharing.py:765`
**Problem**: "Photo changed while the job runs" and "two jobs at once" are tested for items only. The settings path locks in another way (every `Singles` row) and compares a source taken from two fields. Nothing tests a banner or logo changed while the shop's job runs.
**Why it matters**: This is new branching logic in the part most likely to break quietly.
**Suggested fix**: Repeat the two race tests with `settings=True`.

## Nits
- ⚪ `frappe_books/store/sharing.py:501`, the ICC profile is dropped without converting to sRGB, so wide colour phone photos can look dull in the copy.
- ⚪ `frappe_books/store/sharing.py:377`, if "only System Managers may upload public files" is on, a job queued by another user fails to save the copy until the daily run makes it.
- ⚪ `frappe_books/store/sharing.py:520`, a photo File deleted while its first copy is being made can leave the copy online, unshown, until the next daily check.
- ⚪ `frappe_books/store/sharing.py:555`, every public File delete on the site searches `Books Item` on two columns with no index.
- ⚪ `frappe_books/store/sharing.py:440`, merging two items moves the old item's share copy onto the target, where nothing points to it (traced).
- ⚪ `frappe_books/store/sharing.py:87`, `:110`, the sitemap and robots.txt build the whole page shell (pickup points, payment options, staff check) only to read the address and policies.
- ⚪ `frappe_books/store/pages.py:326`, `/group/%5Fmore` and `/group/_more` are the same address to a client that normalises it, so a group literally named `_more` can be read as "More items". This comes from spec 0041.
- ⚪ `frappe_books/tests/test_store_sharing.py:358`, `/nothing` is listed, then silently left out by `paths[:5] + paths[6:]`.
- ⚪ `frontend/tests/store-items.test.mjs`, the omitted `share_*` fields are checked for Item but not for Store Settings.

## Open points from the runtime check
- **Old share copy answered 500**: the author's explanation is right. `StaticDataMiddleware`'s loader raises `NotFound` outside the application, so it escapes (I reproduced this with a throwaway WSGI app). Only `bench serve` adds that middleware. Production runs gunicorn on `frappe.app:application`, and nginx `try_files` passes a missing `/files/` address to it, which answers 404. I read this from Frappe and the bench templates; I did not check Frappe Cloud.
- **`/group/%5Fmore`**: the sitemap, canonical tag and facts all use `group_path`, and routing compares the raw segment, so they agree for a client that sends the address as listed. Python `requests` turns `%5F` into `_` before sending (checked), which likely explains the first failure. See the nit above.
- **Full Python suite**: not run by the author or by me, because it writes to a site. Run it before merge.

## Strengths
- The job makes the picture before it locks, then locks and compares again, and drops the old copy only after the commit, so a failed save keeps the old copy and removes the new bytes.
- One function makes the facts block and escapes every character that could end the script; tags are autoescaped.
- The `share_*` fields are restored in both controllers, so a form, the API and a duplicate can't set them.
- Draft, batch and purchase only items stay out because the sitemap uses the same catalogue as the pages.
- Tests are broad and use real pictures, real requests and both sides of the AC-4 table.

## Test coverage
`test_store_sharing.py` covers AC-1 to AC-17 well. Gaps are the settings race, the lock arriving mid run, RGB and L transparency, and a flow that commits per row. AC-19 is manual and not done.

On cost: a findable page does about one extra uncached settings read for `is_findable()`, with no per item queries. Search, cart, checkout and order pages skip it.

I ran `ruff` 0.14.10 check and format (clean), `node --test tests/store-items.test.mjs` (8 pass) and two throwaway scripts (pictures and the static file middleware). I did not run the Python or Playwright suites, typecheck or lint of the frontend, or any live site.
