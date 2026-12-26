# Review, v16-dashboard-features, 2026-12-26

**Reviewed by**: Claude Sonnet (author on Claude Opus)
**Scope**: 33 files, store load speed on cheap phones (spec 0048), `3c65cd35..HEAD`
**Verdict**: Blocked

## Summary
The change makes small WebP copies of item photos, the logo and the banner in the background, shows them on the store pages, and cuts hidden data out of every store picture. The job, the stale copy checks, the banner markup and the cleaning code are careful and well tested. One serious fault remains: when a shop's photo is already public and its name holds a character such as `#` or `%`, making the clean copy writes over the shop's own file, and a refused save then deletes it.

## Blockers
### 🔴 The clean copy of a public photo can overwrite, and then delete, the shop's own file, `frappe_books/store/images.py:56`
**Problem**: `public_url` names the clean copy after the source (`stem` plus the extension). For a public source that is the source's own `file_name`. Frappe keeps a name such as `IMG #2.jpg` in `file_name` (`upload_file` does not clean it) but stores the bytes at `/files/IMG _2.jpg`. When the copy is inserted, `generate_file_name` looks for `IMG #2.jpg` on disk, finds nothing, keeps the name, and `get_safe_file_name` turns it into `IMG _2.jpg` again. The bytes of the copy are written over the original.

It happens when all of these hold: the source is already public, `clean()` changes something in it (any normal phone photo), the name holds `#`, `%`, `?` or `\`, and the extension is already exactly `jpg`, `png` or `webp`.

**Reproduced** with Frappe's own `File.save_file` and `on_rollback` on a throwaway folder, with the database calls stubbed. `IMG #2.jpg` and `50% off.jpg` were overwritten; `plain.jpg` was left alone. After a rollback of the insert, the shop's file was gone from disk.

**Why it matters**: AC-15 says the shop's own file is left alone. Three things follow.
1. The original is replaced by the cleaned bytes (reproduced).
2. If the save is then refused, for example a public logo saved together with a bad banner, or any later error in the request, Frappe's rollback of the new File deletes that address, because no File row has the copy's content hash. The shop's picture is lost completely (reproduced at the File level).
3. The two rows now share one address with different hashes. Deleting the shop's File should then remove the bytes the store shows, or take the clean copy's row with it (traced, not reproduced).

**Checked after the review** (by the main session, on Claude Opus): the naming path and the rollback delete hold in Frappe's code. The reach is narrower than "any normal phone photo". Frappe has a site setting, "Strip EXIF tags from uploaded images", on by default. With it on, a JPEG that held only EXIF is already clean when it is stored, so `clean()` changes nothing and no copy is made (tested). PNG and WebP photos with EXIF are not covered by that setting and still trigger the fault (tested), and so does a JPEG stored while the setting was off. The verdict stays, because the result is a lost original.

**Suggested fix**: Never give `File` a name taken from the source. Use a fixed prefix and random characters, as the job does for its copies, or clean the stem with `get_safe_file_name` and add a random part. Add a test with a public source named with `#` that checks the original bytes after a good save and after a refused one.

The same naming was already used for private sources before this change (spec 0040): two different photos with the same `#` name can write over one public copy. The same fix closes it.

## Minor
### 🟡 A passing error is stored as "this picture can never be made", `frappe_books/store/pictures.py:52`
**Problem**: `_opened` wraps the whole body of `make_picture` and `make_copies`, so any error other than `MemoryError` or a job timeout, such as an encoder or colour library fault, becomes `BadPicture`. `_update` then stores the marker with empty copies. Traced, not reproduced.
**Why it matters**: A logo or banner that hit a passing fault, or a bug fixed by a later release, stays heavy until the owner picks another picture. Only an Error Log entry says so.
**Suggested fix**: Turn only errors from opening and decoding the photo into `BadPicture`. Let later errors reach `_update_or_log`, which leaves the marker so the daily job tries again.

### 🟡 The store's context file does not describe this change, `frappe_books/store/AGENTS.md:25`
**Problem**: `pictures.py`, the nine new fields, the four picture sets and the cleaning rule are missing. The file still says only the `share_*` fields belong to the job and that `images.py` copies private images only. The spec's Follow up amendments are also open. The last review raised the same kind of gap. Traced.
**Why it matters**: The next store change will be made from rules that no longer hold, for example that a public file is kept as it is.
**Suggested fix**: Run `/sync` and make the amendments the spec lists before merge.

### 🟡 No test holds the new fields out of the Books forms, `frontend/tests/store-items.test.mjs:183`, `frontend/tests/store-settings.test.mjs:90`
**Problem**: Both tests check only names that start with `share_`. The nine new `omitFields` entries in `Item.ts` and `StoreSettings.ts` are untested. Traced.
**Why it matters**: One dropped entry would put a server owned field back in the client model with nothing to say so.
**Suggested fix**: Assert the new names in both tests.

## Nits
- ⚪ `frappe_books/store/sharing.py:439`, an upgrade on a big shop drains slowly: at about 1.1 s for a 12 megapixel photo (measured here) one 20 minute run covers roughly 1,000 items and the rest wait for the next day.
- ⚪ `frappe_books/store/sharing.py:530`, the check under the lock does not compare `shown`, so an item taken off the store while its copies are being made still gets them (traced).
- ⚪ `frappe_books/store/sharing.py:691`, every public File delete now searches four item columns with no index, up from two (traced).
- ⚪ `frappe_books/tests/test_store_pictures.py:823`, the publish time test uses three small PNGs, though only a JPEG can be decoded during publish (Frappe's own EXIF strip). I timed one 6.8 MB sideways JPEG at about 0.22 s, so 50 would take about 11 s: the behaviour is fine, the test just does not show it.

## Strengths
* The work is split into four picture sets that are made before the lock, compared again under it, and committed one at a time, so one bad picture never holds back the others.
* A copy is shown only while its marker equals the current picture, on cards, the item page, the cart, the logo and the banner alike, and the catalogue cache key changed with the row shape.
* Cleaning keeps a list of allowed blocks rather than a list of forbidden ones, keeps pixels byte for byte, and is tested with hidden data in every place, truncated files and random damage.
* The `<picture>` banner carries width and height and keeps the large copy off phones; lazy loading and `fetchpriority` never meet on one picture.
* Deleting leaves out every address any set of the record still uses, with tests for tiny and equal pictures.

## Test coverage
`test_store_pictures.py`, the changed sharing tests and `online-store-speed.spec.ts` cover AC-4 to AC-18 well, with real pictures and real pages. The gaps are: a public source whose name Frappe changes on disk (the blocker), a logo or banner changed while its own set is being made (the shared code path is tested through the item and share sets), and the frontend omitted fields. AC-1, AC-2, AC-3 and AC-19 still wait for staging measurements, as already known.

I did not run the Python, Node or Playwright suites, since the Python and browser ones write to a site. `ruff` 0.14.10 check and format are clean. I ran throwaway scripts for the file overwrite, picture timing and EXIF strip timing.

## Leads from the runtime check
* **A cut off JPEG logs an error**: intended. It saves (AC-17), the job cannot make copies of a half picture, stores the marker with empty copies and logs once (AC-7). Traced.
* **Missing columns raise `OperationalError` in a waiting job**: only possible between new code and `bench migrate`, when the store pages cannot read the columns either. The patch queues the job again after the schema change and the daily run repeats it. Not a defect. Traced.
* **A missing store file answered 500**: not from this code. The last review traced it to the static file middleware of `bench serve`.

## Earlier findings (fixed in 0811e92d)
None came back, as far as reading the code shows: see through and 16 bit grey pictures still go on white (`_on_white`, and the small copies keep transparency), a copy with no file is still made again (`is_on_disk` in `_needs_work`, now for every copy), a flow that commits each row still queues at most two jobs, the lock is still read fresh, and both settings race tests are still there. The one repeat is the stale context file above.
