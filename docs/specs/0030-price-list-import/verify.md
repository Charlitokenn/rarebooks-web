# Verify: Bulk upload of Price Lists · spec 0030 · updated 2026-12-01
_Steps derived from spec 0030 acceptance criteria. `/check verify` runs these; `/test` locks the durable ones._

Built by `/develop` in one run. Ticked steps were run during the build; the rest are owed to `/check verify` on a real v16 site.

## UI / manual
- [x] As a Books Manager with **Enable Price List** on, open the Import Wizard → **Price List** is listed right after **Item** → AC-2
- [x] Turn **Enable Price List** off and open the Import Wizard again → **Price List** is gone; with inventory on, the stock types still come last, after **Number Series** → AC-2
- [x] As a Books User or Books Cashier with price lists on → the Import Wizard offers no **Price List**; the Price List list still opens read only → AC-1
- [x] In the wizard, pick **Price List** and **Save template** → columns in this order: name, **Is Price List Enabled**, **For Sales**, **For Purchase**, **Item (Item Prices)**, **Unit Type (Item Prices)**, **Rate (Item Prices)** → AC-3
- [x] Import a file with two lists whose rows are mixed together, one row with a blank unit and blank Check cells → both lists save; the blank unit shows the item's unit; the blank Checks show enabled on, for sales on, for purchase off → AC-3, AC-4
- [x] Import a list whose name already exists → that list fails on each of its rows; the stored list's rates are unchanged → AC-5
- [x] Import a list with the same item and unit twice → the dry run passes; the import fails the whole list with "Row 3: <item> already has a price in <unit>."; **Fix failed**, fix the row, import again → the list saves once → AC-6
- [x] On the control site, as a Billing Manager, pick a site with price lists on → **Price List** is offered; fill the grid with a wrong item → Check marks the cell; fix it, Check, Import → the rows land on that one site and the report maps them back to grid rows → AC-7
- [x] On the control site, Check a Price List import, then turn **Enable Price List** off on the site and press Import → the import is Refused with "Site <site> no longer imports Books Price List.", the rows stay, no ops email → AC-8
- [x] Turn **Enable Price List** on again and Check → the import goes back to Checked and sends → AC-8
- [x] Read `masters/price-list.mdx` on the docs site → an **Import Price Lists** section with the row rule, the blank unit, existing names, Managers only and the setting → AC-10

## Commands
- [x] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_subscription_bulk_import` → 35 tests OK → AC-2, AC-3, AC-4, AC-5, AC-6, AC-7, AC-8, AC-9
- [x] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_permissions` → 22 tests OK (`test_books_user_cannot_import_price_lists`, `test_only_managers_import`) → AC-1
- [x] `bench --site <control site> run-tests --app rarebooks_control --module rarebooks_control.tests.test_bulk_import` → 36 tests OK → AC-8
- [x] `cd frontend && yarn test` → the import templates, the gate table and the shared CSV case pass (the one failure, `docs_pages.json` against the sibling checkout, was there before this build) → AC-1, AC-2, AC-3, AC-9
- [x] After `bench migrate`: `tabDocType.allow_import` is 1 for Books Price List, and `tabDocPerm` has `import` 1 only for Books Manager and System Manager → AC-1
- [x] `grep -rn "Price List\|PriceList" rarebooks_control/` (outside tests) → nothing; the grid gets the type from the site → AC-7
- [x] Signed `preview_import` and `start_import` for Books Price List with `enable_price_list` off → 409 `{"status": "type_not_offered"}`, no new Data Import or File row; the same for Books Stock Movement with inventory off; `User` → 400 → AC-8
- [x] A Books User creates a Data Import with `reference_doctype` Books Price List in desk → refused by the permission check → AC-1

## Value sourcing checks
- [x] Wizard offers Price List = `enable_price_list` and `fyo.can('PriceList', 'import')`: vary each one alone, Price List shows only with both → AC-1, AC-2
- [x] Its position = the literal order in `getImportableSchemaNames`: right after Item, before Journal Entry, with the gates on or off → AC-2
- [x] `import_columns` lists Price List = `importable_doctypes()` with `enable_price_list` set: flip the setting, the type comes and goes → AC-2
- [x] Price List columns and labels = `import_templates.json` plus live meta: the answer matches the wizard's template keys and labels → AC-3
- [x] Blank `unit` = the item's `unit` by `fetch_from`: an item with `Kg` gives `Kg`, an item with no unit stays blank, a typed unit wins → AC-4
- [x] Blank `is_enabled`, `is_sales`, `is_purchase` = the DocType defaults (1, 1, 0); set ones (0, 1) are kept → AC-4
- [x] `rate` currency = the company currency: on a site whose company currency is not USD, the saved rate shows in that currency → AC-4
- [x] Price list name = the name column (autoname Prompt): the saved list has the name from the file → AC-3
- [x] Duplicate message = `BooksPriceList.validate`, carried in the Data Import Log and mapped to every row id of that list → AC-6
- [x] 409 `type_not_offered` = known but not offered: a known type with its gate off gets 409; an unknown type gets 400; known, offered and bad rows get 400 → AC-8
- [x] Control site Refused `last_error` = "Site {0} no longer imports {1}." with the import's `hosted_site` and `import_type` → AC-8

## Acceptance-criteria coverage
- AC-1: permission test, node test, migrate check, desk Data Import step
- AC-2: node test, `import_columns` test, gate helper test, wizard steps
- AC-3: template fixture, shared CSV case, `import_columns` columns test, wizard template step
- AC-4: end to end price list import test, wizard import step, currency step
- AC-5: existing name test, wizard step
- AC-6: duplicate test with resend, wizard step
- AC-7: end to end site test, grep of the control site, control grid step (owed)
- AC-8: site 409 test, two control site tests, control Refused steps (owed)
- AC-9: drift test, regenerated fixture
- AC-10: docs step
