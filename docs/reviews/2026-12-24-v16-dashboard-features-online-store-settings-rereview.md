# Review, v16-dashboard-features, 2026-12-24

**Reviewed by**: Sonnet (author on Opus)
**Scope**: 14 files, commit range `9a0bc19b..94afe5a1` (fixes for the first review of spec 0040)
**Verdict**: Changes requested

## Summary
The commit fixes most of the first review, including the major one: a running store can now be turned off after linked records change. I found no major code bug. The one major is a test gap: nothing tests that a File delete keeps bytes another row still uses. The code gaps are smaller: takedown of a logo or banner, the new publish batches and the turn off save. I ran no tests and no code; everything here is traced from the source, Frappe included.

## Major
### 🟠 The guard that keeps bytes still in use has no test, `frappe_books/store/images.py:163`
**Problem**: `on_file_trash` is new code that deletes files from disk. Its only test (`test_store_look.py:261`) deletes the single row of an item's copy. No test covers the case where another File row uses the same URL, which is common since Frappe reuses the URL for equal content. No test covers the private file or other doctype guard either.
**Why it matters**: A later change to this check could delete a picture that another published record shows, and every test would still pass. The code is correct as I read it. It is rated major because the review guide rates untested branching logic that way.
**Suggested fix**: Publish two items with the same picture, delete one public File, run the commit callbacks and check the bytes stay. Add a case for a File on another doctype.

## Minor
### 🟡 Deleting one File of a logo or banner copy leaves it online, `frappe_books/store/images.py:157`
**Problem**: A settings copy gets two File rows. `_copy` inserts one with `attached_to_field` empty. The field (Attach Image) then holds the public URL, so Frappe's `on_update` hook `attach_files_to_document` (`frappe/core/doctype/file/utils.py:339`) finds no row for that field and inserts a second. `on_file_trash` keeps the bytes while either exists. `Books Item.store_image` is a Data field, so items get one row. Traced, not run. I did not check a JPEG with metadata stripping.
**Why it matters**: Deleting one row from the File list or the API leaves the URL loading, against AC-9. The Desk attachment sidebar removes every row with the same `file_name` (`form/sidebar/attachments.js:146`), private original included, so it works there when the names match.
**Suggested fix**: Give settings copies an `attached_to_field` so there is one row, or remove the sibling rows on takedown. Add a logo takedown test.

### 🟡 A failed batch can lose its error message, `frontend/src/pages/ListView/ListView.vue:372`
**Problem**: The `catch` awaits `this.list?.updateData()` before `handleErrorWithDialog`. `updateData` rethrows load errors (`List.vue:288`). If the batch failed because the connection or server is down, the reload fails too and the dialog is never reached. The counts and skip reasons of the batches that did finish are also dropped, and nothing says part of the selection was saved.
**Why it matters**: This is the most likely way a batch fails. The button stops spinning and no publish message appears. Mobile has an offline screen; the desktop layout does not show one. The new test cannot see it: its `updateData` stub never fails, and `.catch(() => undefined)` hides anything thrown.
**Suggested fix**: Show the error first, or let the reload fail quietly. Say how many were changed before the failure. Test with a reload that also fails.

### 🟡 A taken down picture leaves a dead URL on the record, `frappe_books/frappe_books/doctype/books_item/books_item.py:163`
**Problem**: Nothing clears `store_image`, `logo` or `banner` when the public File is deleted. `set_store_image` keeps the old `store_image` while `image` is unchanged, so unpublishing and publishing again does not make a new copy. `set_public_images` also skips an unchanged value.
**Why it matters**: A published item keeps a broken image, not the placeholder, which AC-9 gives only for an empty field. Before this commit the bytes stayed, so this is new. Only a change of image repairs it.
**Suggested fix**: Clear the fields that point at the URL when its bytes are removed, or copy again when the stored URL has no File row.

### 🟡 The turn off save accepts newly picked bad values, `frappe_books/frappe_books/doctype/books_store_settings/books_store_settings.py:92`
**Problem**: The skip covers every value, not only records that changed since the last save. A save that turns the store off and also picks a disabled price list stores it. On the next save `newly_picked` is false, so it only warns, and the store can open with it.
**Why it matters**: AC-16 says the list must be enabled when saved, and AC-3 says the next save makes the checks again. The harm is low, since `store_price` falls back to the item rate. A bad fee item, a list not for sales and a missing pickup location are caught by the next save.
**Suggested fix**: On the turn off save, skip a check only when the linked value is unchanged from `get_doc_before_save()`.

## Nits
- ⚪ `books_store_settings.py:108`, junk text is now accepted quietly: a fee of `"abc"` saves as 0 and `hold_hours` of `"24.5"` as 24. Only API callers can send these.
- ⚪ `frappe_books/store/images.py:68`, the `finally` also runs for `ABORT_ERRORS`, so a lock refusal raised while copying loses its message. /books words lock errors by type, so this likely affects only other callers. Not confirmed.
- ⚪ `docs/specs/0040-online-store-settings/index.md:106`, the data model still says a pickup `location` is required "when inventory is on". AC-23 is now narrower.
- ⚪ `docs/specs/0040-online-store-settings/index.md:33`, AC-12 reads as if the turn off save also skips the AC-13 checks. The code still runs them.
- ⚪ `docs/specs/0040-online-store-settings/index.md:29`, the new batch sentence sits before "It returns", so "It" now reads as the screen, not `set_published`.
- ⚪ `frappe_books/tests/test_store_settings.py:247`, the last assert passes if any one check fires, and the comment says turning on again is checked, which it is not.

## Earlier findings
| First review finding | State | Note from the code |
|---|---|---|
| Major: turning the store off can be refused | Fixed | Linked record checks are skipped on that save; disabled pickup rows and pickup off need no location. See the minor above on new values. |
| Minor: a prefilled logo can block the first save | Fixed | `is_usable` filters the prefill, and refusals name Logo or Banner. |
| Minor: numbers and checks sent as text | Fixed | `cast_values` runs before the checks. See the nit on junk text. |
| Minor: duplicating a published item publishes the copy | Fixed | `no_copy` is set, and the /books duplicate honours it (`frontend/src/frappe/document.ts:997`). |
| Minor: a public image cannot be taken back | Partly fixed | Works for items. For logo and banner only when every row is deleted (first minor above), and the field keeps the dead URL. |
| Minor: a private URL set by one user can be published by another | Fixed | `validate_image` checks every new value. A value stored before this commit is not checked again. |
| Minor: bulk publish can be slow | Fixed | The screen sends 50 at a time and `discard_orphans` uses one query. An API call may still send 500. |
| Nit: pay on delivery refusal speaks of turning the store on | Fixed | New message, translated in `sw.po`. |
| Nit: an already public file skips type and size checks | Open | Unchanged. AC-9 allows it. |
| Nit: no length limit on address and social links; paths unencoded | Partly fixed | Limits of 500 added. Link paths are still stored unencoded, so spec 0041 must escape them. |
| Nit: a failed `File.insert` can leave bytes | Fixed | The URL is remembered in a `finally`. |
| Nit: the image copy drops earlier messages | Fixed | The message log is restored. |

## Strengths
- Turning off is decided from the locked stored row, so a client cannot fake it.
- `validate_image` reuses Frappe's own private file rule. I traced odd URL spellings: they may be stored, but publishing needs an exact readable File row, so they make nothing public.
- A file delete that is rolled back keeps its bytes: the hook waits for the commit and checks the rows again. This also holds on a locked site.
- The new server tests target the old failures well, such as text values, the refused private image and the failed insert. Judged by reading, they would fail without their fix.

## Test coverage
Good for the server rules. Missing: takedown while another File row shares the URL (major above), takedown of a logo or banner, a batch failure where the reload fails too, a turn off save that also picks a bad value, and the item field after a takedown. I did not run any tests. Outside the fix commit I found no new serious problem, though I did not repeat the full review of the wider feature.
