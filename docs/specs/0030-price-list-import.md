# 0030. Price List import in the Import Wizard and the control site

**Date**: 2026-12-01
**Status**: In Progress

## Summary

This adds Price List to the types you can import: in the site's Import Wizard, and through the control site's bulk import grid (spec 0025), which picks the type up from the site's own list. Each spreadsheet row is one item rate, with the price list name on every row. Imports only add new price lists, as every import does today. A name that already exists fails that list. Only Books Manager (and System Manager) may import, and only while price lists are turned on in Accounting Settings. It also fixes a gap that affects the stock types too: when a type stops being offered between Check and Import, the control site now refuses the import with a clear reason instead of raising a false bug alert.

## Context

Spec 0025 built one import path for two front doors. The site's Import Wizard (`frontend/src/importer.ts`) and the control site's bulk import grid both end in Frappe's Data Import on the site, and the site's list of importable types (`IMPORTABLE` in `frappe_books/subscription/bulk_import.py`) is pinned to the wizard's `getImportableSchemaNames` by a drift test (spec 0025 AC-15). The control site holds no list of its own. It reads the types and columns from the site's signed `import_columns` call, and only reads `submittable` per type. So whatever the site offers, the grid offers.

Books Price List is not in either list today. Its DocType has no `allow_import` and no role holds the `import` right on it. It is a parent (`is_enabled`, `is_sales`, `is_purchase`, named by prompt) with a child table of rates (Books Price List Item: `item`, `unit`, `rate`). The controller's `validate` refuses two rates for the same item and unit. A blank `unit` is filled from the item by `fetch_from`, which Frappe runs in `_validate_links` before `validate`. A price list has no currency field, so its rates are in the company currency. The sidebar hides Price List while `enable_price_list` is off in Books Accounting Settings, the same way the stock types depend on `enable_inventory`.

Two existing rules bound the design. `test_only_managers_import` in `frappe_books/tests/test_permissions.py` requires every Frappe Books DocType with `allow_import` to grant `import` to exactly Books Manager and System Manager. And spec 0025 AC-13 makes every import insert only; Update existing is deferred. Frappe's preview (the dry run) parses cells and checks links but never runs the controller's `validate`, so a duplicate item and unit is only caught when the import saves.

There is also a gap in spec 0025 that this feature widens. When the site stops offering a type between a passing Check and the send (inventory, or now price lists, turned off), `preview_import` and `start_import` answer a 400 `bad_request`. The control site treats a 400 as a bug: it keeps the import Checked with "Reload the columns and check again" and alerts ops. With a second gated type, this stops being rare enough to ignore.

## Requirements

**User stories**:
- As a Books Manager, I want to load many price lists with their item rates from a spreadsheet in the Import Wizard, so I don't type hundreds of rates by hand.
- As a Billing Manager, I want to pick Price List in the control site's grid for a customer's site, so I can set up their pricing the same way I set up their items.
- As a Billing Manager, I want a clear refusal when a site no longer offers a type I checked, so I know to ask the customer to turn the setting on instead of chasing a bug.

**Acceptance criteria**:
- **AC-1**: Books Price List has `allow_import` set, and the `import` right is held by Books Manager and System Manager only. Books User and Books Cashier keep read only access and cannot import it: the wizard does not offer them Price List, and a Data Import for Books Price List started by a Books User is refused by Frappe's permission check. `test_only_managers_import` covers the role rule with no change.
- **AC-2**: The Import Wizard offers Price List right after Item, only while `enable_price_list` is on in Books Accounting Settings and the user may import Price List. The site's `importable_doctypes()` gives Books Price List in the same place under the same condition, so the wizard and the site list stay in the same order. The stock types still come last, after Number Series, under `enable_inventory`.
- **AC-3**: The Price List template has the wizard's columns in its order: the price list name first (required, since the DocType is named by prompt), then `is_enabled`, `is_sales`, `is_purchase`, then `Item (Item Prices)`, `Unit Type (Item Prices)` and `Rate (Item Prices)`. Each rate is one row. The price list name is on every row of its list, and the parent fields are read from the list's rows by spec 0025 AC-17 (the last non empty value wins). Rows of one list need not be next to each other; the builder brings them together in grid order. A list with no rate rows is allowed, as the controller allows it.
- **AC-4**: Each price list is inserted through the controller. A blank `unit` takes the item's unit before `validate` runs. When the item has no unit either, the unit stays blank, the same as on the form, since `unit` is not required. A blank Check cell takes the DocType default (enabled on, for sales on, for purchase off). Rates are stored as given, in the company currency. The site's custom fields on Books Price List or Books Price List Item appear as columns by spec 0025's existing rule.
- **AC-5**: Imports only insert. A list whose name already exists on the site fails with the site's reason, and the existing list is not changed. Frappe's preview doesn't look for existing names, so this passes the dry run too and shows only at import, on every row of that list. On the control site the 2,000 row cap (spec 0025 AC-12) therefore caps one list at 2,000 rates, since a second import under the same name fails.
- **AC-6**: Two rates for the same item and unit in one list pass the dry run (Frappe's preview doesn't run `validate`). The whole list then fails at import with the controller's message ("Row {0}: {1} already has a price in {2}."), and every grid row of that list shows the failure. After a fix, sending again sends only the rows without a success (spec 0025 AC-10), so no list is imported twice.
- **AC-7**: On the control site a Billing Manager can pick Price List for an eligible site where price lists are on, fill the grid, see wrong cells marked by Check, and import into that one site, with no control site code that names Price List. Every spec 0025 rule holds unchanged: Billing Manager only, signed calls, a call with a bad or missing signature imports nothing, caps, attempts, and the dry run that saves nothing.
- **AC-8**: When a call names a type the site knows but does not offer right now (Price List with `enable_price_list` off, or a stock type with `enable_inventory` off), `preview_import` and `start_import` answer a signed 409 `type_not_offered` before any write. A type the site never imports, or rows that aren't the type's shape, still answer 400 `bad_request`. On the control site a 409 `type_not_offered` sets the import to Refused at Check or at send, with "Site {0} no longer imports {1}." in `last_error` (the same `_()` string `reload_columns` already throws, so one translation serves both; the 409 body carries only the status, so the control site writes the text), keeps the rows, and sends no ops alert. A send that is refused spends its attempt number, as a `site_locked` refusal does. `reload_columns` and the save check keep their plain error messages when the type is gone. The control site's column cache may still list Price List for up to `COLUMNS_CACHE_SECONDS` after the setting is turned off, which is accepted, since Check then gets the 409. This amends spec 0025 AC-11. Refused goes back to Draft by an edit, or to Checked by Check once the setting is on again, as for any Refused import.
- **AC-9**: The wizard's type list, the site's list and the committed `import_templates.json` stay pinned: the drift test's "everything" user has `enable_price_list` on as well as `enable_inventory`, the fixture is generated again with the Price List template, and spec 0025 AC-15's tests pass with Price List included.
- **AC-10**: The user docs page `masters/price-list.mdx` in rarebooks-site gains a short import section: one row per rate with the list name on each row, a blank unit takes the item's unit, existing names fail, Managers only, and price lists must be turned on. Every new message is translated (`_()` in Python, `t` in the frontend, `__()` in desk JS).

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

## Decision

**Chosen option**: Option 1: add Books Price List to the shared importable list right after Item, gated on `enable_price_list`, insert only, Managers only, with a signed 409 `type_not_offered` for any gated type that is turned off.

**Implementation skills**: `frappe-code-review` (`frappe/skills`, `.agents/skills/frappe-code-review/`) · `code-style` (`frappe/skills`, `.agents/skills/code-style/`)

## Rationale

The forces in Context point one way. Spec 0025 already built a generic import path whose whole value is that a new type costs a list entry, not new machinery. Price List fits that path exactly: it is a parent with one child table, the same shape as Items and invoices. Option 1 spends almost nothing and keeps the drift test as the guard. The engineer chose insert only knowing the cost (no revision upload, a 2,000 rate ceiling per list through the control site). That is the right call for now, because Option 2's replace semantics would let one careless file wipe the rates that invoices draw on. Update existing deserves its own design across all types, and it stays deferred in the scope.

The gate on `enable_price_list` follows the app's own rule. The sidebar hides Price List when it's off, and the stock types already follow `enable_inventory`. A type the rest of the app hides should not appear in the wizard. The runner up, always offering it, would let a customer load lists before turning the setting on, but it puts the wizard out of step with the sidebar and with the drift test's model.

The 409 `type_not_offered` is part of this spec, not a separate fix, because gating a second type is what makes the gap matter. A Billing Manager who checks an import, and then finds the customer turned the setting off, should see a Refused import with a reason, not an ops alert that calls it a bug. It reuses the existing Refused path that `site_locked` already takes, so the state machine gains no new state. Catching duplicates in the dry run was weighed and declined. It would be the first per type rule in the generic preview and would have to track the controller. The failure at import is clear, scoped to one list, and safe to retry.

## Feature design

**Data model sketch**:

No new DocType or field. One permission change, applied by `bench migrate`:

| DocType | Change |
|---|---|
| Books Price List | `allow_import` 1. `import` 1 on the System Manager and Books Manager permission rows. Books User and Books Cashier rows unchanged (read, report, print, email, export) |
| Books Price List Item | Unchanged: `item` Link → Books Item (required), `unit` Link → Books Uom (`fetch_from` item.unit, if empty), `rate` Currency (required) |

On the control site (`rarebooks_control`) nothing changes in the Books Bulk Import DocType. `import_type` holds `Books Price List` like any other site DocType name.

**State transitions**: unchanged from spec 0025. The new 409 `type_not_offered` takes the same edges as `site_locked`: Draft → Refused at Check, Checked → Refused at send. Refused → Draft by an edit, Refused → Checked by Check.

**API surface** (site, signed guest endpoints from spec 0025; only the changes):

| Endpoint | Method | Key inputs | Key outputs | Auth | Key errors |
|---|---|---|---|---|---|
| `import_columns` | POST | none | `types` now includes Books Price List after Books Item while `enable_price_list` is on | control site signature | unchanged |
| `preview_import` | POST | `import_type`, `rows` | warnings | control site signature | new 409 `type_not_offered` (known type, not offered now) · 400 `bad_request` (unknown type or bad rows) · 409 `site_locked` · 413 |
| `start_import` | POST | `import_type`, `rows`, `import_ref`, `submit_after_import` | `data_import`, `status` | control site signature | new 409 `type_not_offered` · 400 · 409 `site_locked` · 409 `ref_conflict` · 413 · 503 |

**One gate table.** `IMPORTABLE` and `STOCK_IMPORTABLE` become one ordered tuple of `(schema name, gate setting or None)` pairs in the wizard's order: the base types with `PriceList` right after `Item` gated on `enable_price_list`, then the four stock types gated on `enable_inventory`. Two helpers derive from it: `known_doctypes()` (every type, gates ignored, mapped through the template fixture) and `importable_doctypes()` (only the types whose gate is on). Neither list can drift from the other.

The site checks in this order: locked, body size, `import_type` in `known_doctypes()` else 400, in `importable_doctypes()` else 409 `type_not_offered`, rows valid else 400. The known and offered checks run before `valid_rows`, so `type_columns` and `_template` are never called for a type that isn't offered. `import_report` is unchanged: it only reads, so it still answers for a Data Import started before the setting went off.

**Value sourcing**:

| Action | Value produced / displayed | Source |
|---|---|---|
| Wizard type list | whether Price List is offered | `fyo.singles.AccountingSettings.enable_price_list` and `fyo.can('PriceList', 'import')` |
| Wizard type list | its position | the literal order in `getImportableSchemaNames`, right after `Item` |
| `import_columns` | Price List in `types` | `importable_doctypes()`: `IMPORTABLE` with `PriceList` after `Item` when `Books Accounting Settings.enable_price_list` is set |
| `import_columns` | Price List columns and labels | `import_templates.json` (the wizard's template, generated by `frontend/tests/import-templates.test.mjs`) plus live meta and custom fields (spec 0025 `type_columns`) |
| Insert | `unit` when blank | Books Item `unit`, by `fetch_from` in `_validate_links` before `validate` |
| Insert | `is_enabled`, `is_sales`, `is_purchase` when blank | the DocType defaults (1, 1, 0) |
| Insert | `rate` currency | the company currency (a price list has no currency field) |
| Insert | price list name | the name column (autoname Prompt) |
| Row failure | duplicate message | `BooksPriceList.validate`, carried in the Data Import Log and mapped to row ids (spec 0025) |
| 409 `type_not_offered` | the decision | `import_type` in the full known list but not in `importable_doctypes()` |
| Control site Refused | `last_error` text | "Site {0} no longer imports {1}." with `hosted_site` and `import_type` |

**Key invariants**:
- The wizard's list and the site's list name the same types in the same order under the same conditions (AC-15 drift test).
- Only Books Manager and System Manager hold `import` on any importable Frappe Books DocType.
- No import updates or deletes an existing price list.
- A known but turned off type never reaches Frappe's Data Import, and never raises an ops alert.

**Security model**: Site side, Frappe's `import` right decides who may import in the wizard and desk Data Import: Books Manager and System Manager. The control site imports as Administrator through signed calls only, by spec 0025, and only a Billing Manager can start one. The `enable_price_list` gate applies to the wizard and to the control site's calls only. A Books Manager can still import price lists through desk Data Import while price lists are off, as stock types work today with inventory off. That's accepted, since the right to import is the real limit. Price lists carry no personal data. The new 409 body holds only the status code, no row values.

**Configuration required**: none. No new site config, secret or setting. The gate reads the existing `enable_price_list`.

**Critical test scenarios**:
- Happy path, wizard: a Books Manager imports two price lists, one with three rates, one with a blank unit and blank Check cells. Both save with the item's unit and the defaults. Verifies **AC-2**, **AC-3**, **AC-4**.
- Happy path, site endpoints: `preview_import` then `start_import` for Books Price List with signed calls. The rows save and `import_report` maps them back to row ids. Verifies **AC-7**.
- Permission: a Books User sees no Price List in the wizard and a Data Import for Books Price List is refused. Verifies **AC-1**.
- Gate: with `enable_price_list` off, neither list offers Price List, and `preview_import` and `start_import` answer a signed 409 `type_not_offered` with no Data Import or File row written. The same holds for Books Stock Movement with inventory off. An unknown type still answers 400. Verifies **AC-2**, **AC-8**.
- Control site: a Checked Price List import whose send gets 409 `type_not_offered` ends Refused with the reason, rows kept, no `alerts.send_ops` call. Same at Check. Verifies **AC-8**.
- Existing name: importing a list whose name exists fails that list's rows and leaves the stored list unchanged. Verifies **AC-5**.
- Duplicate: a list with the same item and unit twice passes preview, fails at import with the controller's message on each of its rows, and a fixed resend imports only those rows. Verifies **AC-6**.
- Drift: the AC-15 tests pass with Price List in both lists and in the fixture. Verifies **AC-9**.

## Build plan

Tracer Bullet: the first task is a thin thread that lands one price list end to end through the site's path. Then the gate and its refusal, then the control site and docs.

1. The thread: in `books_price_list.json`, set `allow_import` and add `import` to System Manager and Books Manager. Add `PriceList` after `Item` in `getImportableSchemaNames` and in `IMPORTABLE` (no gate yet). Generate `import_templates.json` again with `UPDATE_IMPORT_TEMPLATES=1 yarn test` in `frontend/`. Add a site test that imports one price list with a blank unit and blank Check cells through `start_import`, a case for an item with no unit, and `test_books_user_cannot_import_price_lists` in `test_permissions.py` (Frappe checks `import` on the Data Import's `reference_doctype`). Satisfies **AC-1**, **AC-3**, **AC-4**.
2. The gate: build the one gate table and its two helpers on the site, and read `enable_price_list` in `getImportableSchemaNames` with `PriceList` written right after `Item`. Set `enable_price_list: true` in the "everything" user of `frontend/tests/import-templates.test.mjs` and in any other wizard test that builds that user. Run the AC-15 tests. Satisfies **AC-2**, **AC-9**.
3. The refusal on the site: split the type check in `_refused_write` into `known_doctypes()` (400) and `importable_doctypes()` (409 `type_not_offered`), both checked before `valid_rows`. Test it for Price List and a stock type, and test that an unknown type still gets 400. Satisfies **AC-8**.
4. The refusal on the control site (`rarebooks_control/bulk_import.py`): handle 409 `type_not_offered` in `check` and `send` the way `site_locked` is handled, with `_refuse` and "Site {0} no longer imports {1}.", and no `alerts.send_ops`. Add tests for both paths. Satisfies **AC-8**.
5. Edge tests on the site: an existing name fails and leaves the list unchanged, a duplicate item and unit passes preview and fails at import on every row of the list, and the resend after a fix sends only those rows. Satisfies **AC-5**, **AC-6**.
6. Control site end to end: one Books Price List import through the grid against a test site (Check, Import, report), with no control site code naming the type. Satisfies **AC-7**.
7. Docs and translations: the import section in rarebooks-site `src/content/docs/masters/price-list.mdx`, and the new messages added to the translation files. Satisfies **AC-10**.

## Consequences

**Positive**:
- Managers can load a full catalog's prices in one go, from the wizard or from the control site.
- Spec 0025's design holds up: a new type costs a list entry, a permission change and a regenerated fixture.
- A turned off type now gets a clear Refused with a reason for every gated type, including the stock types, instead of a false bug alert.

**Negative / tradeoffs**:
- No revision upload. Changing rates in bulk means editing by hand or loading a new list under a new name and switching invoices to it.
- A duplicate item and unit, or a list name that already exists, is found at import, not at Check. That breaks the promise that Check marks every wrong cell, for these two rules.
- The `enable_price_list` gate doesn't cover desk Data Import, the same as the inventory gate.
- One price list holds at most 2,000 rates through the control site.
- Spec 0025 AC-11 changes, so its tests and the control site code change for every gated type, not only Price List.

**Neutral**:
- `bench migrate` applies the permission change. Nothing to backfill and nothing to roll back beyond reverting the commit, so no migration plan is needed.
- Books Manager also gains desk Data Import for Books Price List, the same as every other importable type.

## Follow-up

- [ ] Amend spec 0025 AC-11 to name the 409 `type_not_offered` and point to this spec (`/sync` flags it).
- [ ] Add Price List to the importable types and the `type_not_offered` status to `frappe_books/subscription/AGENTS.md` once built (`/sync`).
- [ ] Deferred, already in the scope: an Update existing mode. When it is designed, decide between replacing and merging a child table, since replacing drops every rate the file leaves out.
