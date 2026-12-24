# Review, v16-dashboard-features, 2026-12-24

**Reviewed by**: Sonnet (author on Opus)
**Scope**: 48 files, commit range `b8b92c2c~1..HEAD` (spec 0040, online store settings)
**Verdict**: Changes requested

## Summary
The change adds the Books Store Settings single, the publish flag on Books Item, bulk publish, public copies of store images, and the Online Store screen. The quality is high: rights are checked on the server, the guest output is a fixed list, and the tests are broad. One major issue: a running store cannot always be turned off, although AC-3 says it can. The rest are edge cases around input, images and bulk work.

## Major
### 🟠 Turning the store off can be refused, `frappe_books/frappe_books/doctype/books_store_settings/books_store_settings.py:73`
**Problem**: `validate()` runs these refusals before it looks at `store_enabled`, so each one also blocks a save that only turns the store off:
- `validate_pickup_points` (line 196) refuses any labelled row with no location once inventory is on. This includes disabled rows, and rows hidden because `offer_pickup` is off. A shop that turns inventory on after setup hits this.
- `validate_delivery_fee` refuses once the fee item is changed to Purchases or starts tracking stock.
- `validate_price_list` refuses once the saved list is no longer for sales, even though it was not newly picked.

**Why it matters**: AC-3 says "Turning the store off is always allowed and keeps every other value." The Manager who needs to close the store fast must first fix an unrelated setting. They can fix it in the same save, but only after reading the refusal. AC-12 asks for the fee item check on every save, store on or off, so the spec contradicts itself on that one case. `test_turning_off_is_always_allowed_and_keeps_the_values` covers only a store with valid links.
**Suggested fix**: Decide which rule wins and record it in the spec. The simplest option: when a save turns the store from on to off, skip or only warn on the linked record checks. Skip the location check for disabled rows too. Add a test that turns off a store whose links have since changed.

## Minor
### 🟡 A prefilled logo can block the first save, `books_store_settings.py:69`
**Problem**: `preview` copies the Print Settings logo without checking it. If that logo is an SVG, a GIF, over 5 MB, or has no readable File, the first save is refused with "The image could not be prepared for the online store." The message names no field, and the Manager never picked the image.
**Why it matters**: A shop with an SVG print logo cannot save its store for the first time without guessing that the logo is the cause. SVG logos are common.
**Suggested fix**: Prefill the logo only when it passes the store image checks, and name the field (Logo or Banner) in the refusal.

### 🟡 Numbers and checks sent as text are not handled, `books_store_settings.py:183`
**Problem**: Frappe's `doc.update` stores request values as sent, and no cast runs before `validate`. `hold_hours` sent as `"48"` raises `TypeError` at `low <= (self.hold_hours or 0)`. A Check sent as `"0"` (`offer_delivery`, `pay_on_delivery`, `store_enabled`) reads as on. A numeric `whatsapp_number` would fail in `re.sub`.
**Why it matters**: An API caller, for example `frappe.client.set_value`, gets a server error or a wrong rule applied. The /books screen is expected to send proper types. Confirmed from Frappe source, not run.
**Suggested fix**: Cast with `cint` and `cstr` at the top of `validate`.

### 🟡 Duplicating a published item publishes the copy, `frappe_books/frappe_books/doctype/books_item/books_item.json:86`
**Problem**: `show_in_store` has no `no_copy`, while `store_image` does. When a Manager duplicates a published item, the new item is published on save, with a fresh public copy of its image.
**Why it matters**: A draft variant (wrong name or price) goes on the store without anyone choosing to publish it.
**Suggested fix**: Set `no_copy` on `show_in_store`.

### 🟡 A public image cannot be taken back, `frappe_books/store/images.py:101`
**Problem**: Replacing, unpublishing or turning the store off leaves the public copy online. The spec accepts this as a follow up. It does not cover this: deleting the public File from the attachments list also leaves the bytes on disk. Frappe keeps them while any File has the same `content_hash`, public or private (`File._delete_file_on_disk`), and the private original has it.
**Why it matters**: A Manager who publishes the wrong picture (a receipt, an ID) has no way in /books to remove it from the public URL while the original exists.
**Suggested fix**: Add this case to the planned cleanup job: delete the public bytes when no public File row uses the URL.

### 🟡 A private URL set by one user can be published by another, `frappe_books/store/images.py:70`
**Problem**: `_readable_file` checks the rights of whoever saves. A Books User can put the URL of a private image they cannot read into `image` on an unpublished item. Frappe refuses to attach it but keeps the value. When a Manager later publishes the item, the Manager's rights allow the public copy.
**Why it matters**: It needs a known or guessed URL and works for images only, so the risk is low. It still lets a Books User get a picture made public that they cannot see. Not reproduced, traced from the code.
**Suggested fix**: Copy only a File that is attached to this record or that the person who set the value could read, or accept the risk in the spec.

### 🟡 Bulk publish can be slow, `frappe_books/store/items.py:32`
**Problem**: Up to 500 full saves, each reading and writing an image of up to 5 MB, run in one request. After every failed item, `discard_orphans` runs one query for each copy made so far.
**Why it matters**: A large selection can pass the web request timeout. The whole call then rolls back and the Manager sees only a generic error. Not measured.
**Suggested fix**: Have the screen send smaller batches, and let `discard_orphans` check only the URLs written since the savepoint.

## Nits
- ⚪ `books_store_settings.py:194`, the pay on delivery refusal says "is needed to turn the store on" even when the store is off.
- ⚪ `frappe_books/store/images.py:58`, an already public file skips the type and size checks, so a public SVG or remote URL can become `logo` or `store_image`. This follows AC-9. Spec 0041 should render these only as image sources.
- ⚪ `books_store_settings.py:21`, `contact_address` and the three social links have no length limit, and all are public. Link paths are stored unencoded, so spec 0041 must escape them.
- ⚪ `frappe_books/store/images.py:101`, if `File.insert` fails after writing the bytes inside a bulk savepoint, the URL is never remembered and the file can stay on disk. Unconfirmed.
- ⚪ `frappe_books/store/images.py:101`, on a new item Frappe's attachment comment cannot load the item yet and calls `clear_messages()`, which drops earlier messages from the same save.

## Strengths
- `public_settings()` is an explicit allow list with its key set pinned by a test, and private links never leave the server.
- `set_published` checks the role first, saves through the controller, and isolates each item with a savepoint. It stops the whole call on lock and database errors.
- The image copy handles a real Frappe trap (rollback keeps bytes that share a hash), and tests prove a failed item never deletes another item's picture.
- Social links compare the whole host part, so user name and port tricks are refused.
- The `pricing.py` split keeps behaviour for existing invoice callers.
- Blank labels, locations and instructions no longer crash any validation path I traced.
- Existing sites should migrate cleanly: a new single with defaults and new item columns that start off. Traced, not run.

## Test coverage
Good. Python tests cover the turn on rules, permissions (including guest and Books User), the lock, images, rollback, bulk publish, price and contact checks. Node and Playwright tests cover the model and the screen. I did not run any tests.

Not covered: turning off with a linked record that has since changed, an unusable Print Settings logo at first save, text values for number and check fields, and duplicating a published item.

`verify.md` notes that the regenerated `translation-where.json` for AC-21 is still owed. The Swahili catalog has no empty entries among the new strings.
