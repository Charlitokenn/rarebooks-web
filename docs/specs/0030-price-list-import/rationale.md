# 0030. Price List import in the Import Wizard and the control site: rationale

The decision record behind [index.md](index.md). `/develop` builds from index.md and can skip this file.

## Context

Spec 0025 built one import path for two front doors. The site's Import Wizard (`frontend/src/importer.ts`) and the control site's bulk import grid both end in Frappe's Data Import on the site, and the site's list of importable types (`IMPORTABLE` in `frappe_books/subscription/bulk_import.py`) is pinned to the wizard's `getImportableSchemaNames` by a drift test (spec 0025 AC-15). The control site holds no list of its own. It reads the types and columns from the site's signed `import_columns` call, and only reads `submittable` per type. So whatever the site offers, the grid offers.

Books Price List is not in either list today. Its DocType has no `allow_import` and no role holds the `import` right on it. It is a parent (`is_enabled`, `is_sales`, `is_purchase`, named by prompt) with a child table of rates (Books Price List Item: `item`, `unit`, `rate`). The controller's `validate` refuses two rates for the same item and unit. A blank `unit` is filled from the item by `fetch_from`, which Frappe runs in `_validate_links` before `validate`. A price list has no currency field, so its rates are in the company currency. The sidebar hides Price List while `enable_price_list` is off in Books Accounting Settings, the same way the stock types depend on `enable_inventory`.

Two existing rules bound the design. `test_only_managers_import` in `frappe_books/tests/test_permissions.py` requires every Frappe Books DocType with `allow_import` to grant `import` to exactly Books Manager and System Manager. And spec 0025 AC-13 makes every import insert only; Update existing is deferred. Frappe's preview (the dry run) parses cells and checks links but never runs the controller's `validate`, so a duplicate item and unit is only caught when the import saves.

There is also a gap in spec 0025 that this feature widens. When the site stops offering a type between a passing Check and the send (inventory, or now price lists, turned off), `preview_import` and `start_import` answer a 400 `bad_request`. The control site treats a 400 as a bug: it keeps the import Checked with "Reload the columns and check again" and alerts ops. With a second gated type, this stops being rare enough to ignore.

## Options considered

### Option 1: Add Price List to the shared importable list, insert only (own spec)

Grant the import right, add Books Price List to the wizard's list and the site's list right after Item under `enable_price_list`, generate the template fixture again, and let the control site pick it up from `import_columns`. Keep insert only. Fix the 409 refusal for gated types on the way.

**Pros**:
- Almost no new code: one DocType JSON change, two list edits kept in step by the drift test, and one new 409 status code on each side.
- The control site needs no change for the type itself, which is the reason spec 0025 read the types from the site.
- The engine's row shape (one row per child row) already works for Sales Invoices and Items, so there is nothing new to learn.

**Cons**:
- A revised price list can't be loaded over the old one; revisions are by hand or under a new name.
- A duplicate item and unit is caught only at import, not at Check.
- One list holds at most 2,000 rates through the control site.

### Option 2: Option 1 plus an Update existing mode that replaces the rate table

Add Update Existing Records for Price List in both front doors. Frappe's `update_record` calls `Document.update`, which replaces a child table with the rows given, so the file's rates would become the list's whole rate table.

**Pros**:
- Matches the most common real job (a supplier sends a new price sheet).
- Lifts the 2,000 rate ceiling for one list, since later imports could add to it if the mode merged instead of replacing.

**Cons**:
- A new import mode in the wizard and on the control site, with its own checks, fingerprint rules and ACs. Spec 0025 deferred this on purpose.
- Replace semantics silently drop every rate the file leaves out. That is a dangerous default for a list that invoices use.
- A per type exception in a generic path that every other type would then ask for.

### Option 3: A wide sheet, one row per price list

A custom layout where each row is one list and the rates sit in repeated column groups, transformed into Frappe's shape on the site.

**Pros**:
- Reads naturally for a short list.

**Cons**:
- Breaks the generic path: a per type transform in the CSV builder, the wizard and the golden fixture.
- Doesn't scale past a few rates per list, and the column count depends on the data.

## Rationale

The forces in Context point one way. Spec 0025 already built a generic import path whose whole value is that a new type costs a list entry, not new machinery. Price List fits that path exactly: it is a parent with one child table, the same shape as Items and invoices. Option 1 spends almost nothing and keeps the drift test as the guard. The engineer chose insert only knowing the cost (no revision upload, a 2,000 rate ceiling per list through the control site). That is the right call for now, because Option 2's replace semantics would let one careless file wipe the rates that invoices draw on. Update existing deserves its own design across all types, and it stays deferred in the scope.

The gate on `enable_price_list` follows the app's own rule. The sidebar hides Price List when it's off, and the stock types already follow `enable_inventory`. A type the rest of the app hides should not appear in the wizard. The runner up, always offering it, would let a customer load lists before turning the setting on, but it puts the wizard out of step with the sidebar and with the drift test's model.

The 409 `type_not_offered` is part of this spec, not a separate fix, because gating a second type is what makes the gap matter. A Billing Manager who checks an import, and then finds the customer turned the setting off, should see a Refused import with a reason, not an ops alert that calls it a bug. It reuses the existing Refused path that `site_locked` already takes, so the state machine gains no new state. Catching duplicates in the dry run was weighed and declined. It would be the first per type rule in the generic preview and would have to track the controller. The failure at import is clear, scoped to one list, and safe to retry.
