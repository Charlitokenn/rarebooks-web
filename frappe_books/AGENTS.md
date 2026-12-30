# frappe_books (Frappe app)

## Overview

The server side of Books: 78 `books_*` DocTypes with their controllers, plus plain Python modules for accounting, inventory, commerce (POS, pricing, loyalty) and reports. It owns every business rule; the Vue app in `frontend/` only renders and calls into it.

## Key files

| File | Owns |
|---|---|
| `hooks.py` | Routes for `/books`, app permission, install and test hooks, scheduler, `sqlite_search`, API flags, the subscription lock hooks (`before_request`, `before_job`, `on_session_creation`, wildcard `doc_events`), and the location `permission_query_conditions` and `has_permission` hooks (spec 0029) |
| `subscription/` | Trial clock, subscription state and the read only lock ([subscription/AGENTS.md](subscription/AGENTS.md)) |
| `support_chat.py` | The tawk.to chat block in the boot (`books.support_chat`): the Secure Mode visitor hash and the support attributes; never raises, off unless all three `books_tawk_*` keys are set (spec 0009) |
| `notifications/` | Push notifications through Firebase Cloud Messaging: devices, the four event hooks, the online order pushes, the hourly subscription push and daily low stock summary, and `fcm.py`, the only module that talks to Google; off unless all three `books_fcm_*` keys are set (spec 0026, [notifications/AGENTS.md](notifications/AGENTS.md)) |
| `store/` | The online store's server side: the open check, the settings a guest may read, store prices, public image copies, bulk publish (spec 0040) and the public pages at the root address, drawn from `templates/store/`, item pages, the cart, checkout and online orders included (specs 0041 to 0044), the actions staff work online orders with (spec 0045), the TikTok and Meta pixels (spec 0046), and what search engines and shared links show (spec 0047) ([store/AGENTS.md](store/AGENTS.md)) |
| `request_path.py` | The request's still encoded path (`raw_path`, `raw_segments`, `decoded`), for a name in a path that may hold a `/` or `?`; used by the store pages and the temporary address redirect |
| `analytics.py` | The PostHog block in the boot (`books.analytics`): the public key and a keyed hash person id (HMAC of site and user with `books_posthog_salt`), never an email; never raises; off unless the site is hosted (`books_control_url`), both `books_posthog_*` keys are set and Books System Settings `share_usage_analytics` is on (spec 0027) |
| `frappe_books/doctype/books_*/` | One DocType each: `.json`, `.py` controller, optional `.js`, `test_*.py` |
| `frappe_books/report/`, `print_format/`, `workspace/` | "Books " script reports, print formats, the workspace |
| `accounting/`, `inventory/`, `commerce/` | Shared domain logic the controllers call (ledger, settlement, stock posting, FIFO valuation, POS, pricing, loyalty) |
| `reports/` | Dashboard, financial statements, General Ledger, GST and stock queries; `filters.py` and `periods.py` helpers |
| `accounting/money.py` | Decimal helpers (`as_decimal`, `rounded`) for every amount |
| `accounting/locations.py` | Location tracking (spec 0029): the `enable_location_tracking` switch, the default location chain, the Books Location Users table synced to User Permissions, the permission hooks for limited users, the combined reports guard, the `books.locations` boot block and the backfill job queued when tracking is turned on |
| `permissions.py` | App tile permission and the preview permission check |
| `meta.py` | `get_books_meta`: all model meta in one request for the frontend |
| `search.py` | Frappe's SQLite search index (`BooksSearch`) behind the search palette |
| `setup.py`, `setup_service.py`, `coa.py`, `data/` | Install, setup wizard, charts of accounts, country info |
| `www/books.py`, `pwa/` | Serves `/books`, its service worker and the web app manifest. The manifest is served uncached at `/books/manifest.webmanifest` (`ManifestPage`), since `/assets` is cached immutable for a year and an installed phone would never see a new name or scope |
| `demo/shop.py` | `seed(currency)`: the made up Kilima Hardware shop the marketing homepage screenshots come from (spec 0019 AC-15). Refuses any site that is not local, in developer mode and without `books_control_url` |
| `tests/accounting.py` | `before_tests` helpers plus `make_account`, `make_party`, `make_item`, `make_invoice`, and `insert_sales_invoice` (writes a submitted invoice and its rows straight to the database) |

## Commands

```bash
bench --site <site> run-tests --app frappe_books
bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_dashboard
```

## Conventions

- DocType folders are `books_<snake_name>`, DocType names are `Books <Title>`.
- Controllers keep Frappe's auto generated typing block; let Frappe regenerate it rather than editing by hand.
- Whitelisted methods must have type annotations (`require_type_annotated_api_methods = True`), or Frappe refuses them. Requests send a JSON body (`use_json_request_body = True`).
- Server filled values come from a whitelisted `preview` method that fills and does not save. Mapped documents come from a whitelisted mapper in the source DocType's controller.
- Labels, placeholders (use `placeholder`, not `description`), options, defaults and required live in the DocType JSON.
- A message that warns without blocking the save is `frappe.msgprint(..., indicator="orange")` (red for something worse), so /books shows a toast that stays until closed. With no indicator it fades. When the user must act, throw instead (spec 0006).
- Shared logic goes in the domain modules (`accounting/`, `inventory/`, `reports/`), not copied between controllers.
- Reports read through `frappe.get_list` with dict aggregate fields (`{"SUM": "debit"}`, `{"SUB": [...], "as": "balance"}`) and link filters like `"account.root_type"`, so the caller's read rights apply. See `reports/dashboard.py`. No raw SQL, and no `ignore_permissions` in reports.
- Tests use `frappe.tests.IntegrationTestCase` (or `UnitTestCase` when no database is needed).
- Patches are listed in `patches.txt` by section and named for what they do, for example `patches/grant_cashier_core_permissions.py`.
- A numbered DocType adds its entry to `NUMBER_SERIES` in `series.py` (prefix, reference type, Books Defaults field), the reference type to Books Number Series, the field to Books Defaults, and a patch that gives existing sites the series, under another prefix when a shop already uses that one for something else (see `patches/add_online_order_number_series.py`).
- A POS value (stock location, POS customer, pricing switches, counter cash account, print template) comes from the sale's or shift's POS profile through `commerce/pos_profiles.py` (`profile_value`, `counter_cash_account`, `invoice_counter_account`), never a direct read of Books Pos Settings; a missing profile falls back to POS Settings there. Shift open, close, reopen and POS invoice submit take `lock_counter(profile)` and check the caller with `check_profile` (spec 0028 AC-4, AC-5, AC-8).
- A discount on a whole POS sale lives in `sale_discount_*` on the invoice. `commerce/sale_discount.py` splits it into `sale_discount_share` on each row and takes it off `item_discounted_total`, so tax, ledger, returns and reports need no rule of their own; never read a share from the client. What a row's discount comes off is `undiscounted_amount(invoice, row)` in `accounting/invoice.py`, never `row.amount`, because of Apply Discount After Tax. The cashier limits are decided only by `refusal` in `commerce/discount_limits.py`, for the save and the open cart alike (spec 0050).
- A document that posts income or expense carries a `location` (spec 0029). Fill it with `locations.fill_location` and check it with `require_location`; `LedgerPosting` puts the header location on every row, and a row takes its own with `location=`. A report or dashboard method filters with `location_conditions(location)`, and one that shows combined balances calls `check_sees_every_location()` before it reads anything.
- A stock document posting dated before an opening stock receipt is refused by `opening_stock.validate_not_before_opening`, called after the item lock in `inventory/transaction.py`; its checks are locking reads, so keep any new stock read that guards opening stock a locking read too (spec 0031 AC-7, AC-8).

## Gotchas

- Ledger reports filter `reverted: 0`. A reversal marks the old `Books Ledger Entry` reverted and adds a mirror row that is also reverted (`accounting/ledger.py`).
- The invoice `date` is a Datetime, the ledger `posting_date` is a Date. Bound an invoice period with `reports/filters.py` `datetime_conditions`, so a sale late on the last day still counts.
- A return or an amendment keeps the currency and exchange rate of the invoice it comes from while its party is the same; only an amendment may have another rate typed (`accounting/invoice.py` `_populate_currency`, spec 0045 AC-22).
- Invoice totals in base currency use `base_grand_total`; a row converts with the invoice's `exchange_rate`.
- `Sum` comes back as a Decimal on MariaDB: wrap it with `as_decimal` and `rounded` before comparing or returning.
- To read child table fields through a parent's `frappe.get_list`, qualify them with the table name, for example `` `tabBooks Sales Invoice Item`.amount `` (see `SALES_ITEM` in `reports/dashboard.py`).
- Rows a test writes stay visible to the later tests in its `IntegrationTestCase` class, so each dashboard test keeps its invoices in its own months of 2031.
- The `doc_events` are the wildcard (`"*"`) lock guard from `subscription/` and one each on `Data Import`, `File` (store image takedown, `store/sharing.py` then `store/images.py`) and `Language`; the search index updates through Frappe's `sqlite_search` hook.
- The test site must have the setup wizard completed (`books_setup_wizard.complete_setup`) before the Playwright tests run.
- No ERPNext doctypes exist. Do not add links, checks or fallbacks for them.
- MariaDB 11.8 turns on `innodb_snapshot_isolation`, so a locking read made after waiting on a lock fails with error 1020 (Frappe's `QueryDeadlockError`) when another request committed that row meanwhile. Nothing was written; the POS counter wraps these reads in `pos_profiles.fresh_counter_read`, which asks the cashier to try again (spec 0028). The error also rolls back everything the request wrote, so never retry inside the same transaction. The client sends such a request again (`retryRolledBack` in `frontend/src/web/api.ts`), so let `QueryDeadlockError` reach it, and never commit partway in a method it calls. Take an invoice, payment, batch or serial number with `series.next_name`, never `make_autoname`: it reads the counter with the check off, so requests that save at once each get a number. Do that for no other read: a total summed from an old snapshot would be saved wrong.
- Location tracking (Books Accounting Settings `enable_location_tracking`) changes invoice, expense, journal and payment saves. Tests that don't set it assume it is off, so a test site left with it on fails them with "Pick a location." The location tests turn it on with `set_tracking(True)` and off again in `tearDown`.
- Frappe names a field's index `<field>` when it creates the table (a new site) and `<field>_index` when `bench migrate` adds the field later. Never force an index by a fixed name: look it up by column with `frappe.db.get_column_index`, as `commerce/pos.py` `profile_index_name` does, or the query fails with MariaDB error 1176.
- Support chat rollout (spec 0009): set `books_tawk_property_id`, `books_tawk_widget_id`, `books_tawk_api_key` and optionally `books_support_email` with `bench set-config -g` on the hosting bench, and turn on Secure Mode for the tawk.to property, or the hash is ignored and identities are unverified. The API key is a secret: it lives only in the bench config and is read only in `support_chat.py`, but `bench get-config` and `bench show-config` print it, so don't paste their output anywhere. The browser tests put test keys in the site's own config (`tests/support_chat.py`), so they assume no real keys in `common_site_config.json` on a test bench.
- Analytics rollout (spec 0027): set `books_posthog_key` (the public PostHog EU project key) and `books_posthog_salt` (32 or more random characters) with `bench set-config -g` on the hosting bench. The salt is a secret read only in `analytics.py`; never change it, or every person id changes. The analytics logger is raised to WARNING because Frappe sets loggers to ERROR in production.
- Push rollout (spec 0026): set `books_fcm_service_account` (the Firebase service account JSON, one line), `books_fcm_web_config` and `books_fcm_vapid_key` with `bench set-config -g` on the hosting bench, all from the same Firebase project (a mismatch fails every send with `SENDER_ID_MISMATCH`). The service account key is a secret read only in `notifications/fcm.py`; `bench get-config` and `bench show-config` print it, so don't paste their output anywhere. A failed send shows in the Error Log as "Books push" with only the HTTP status and FCM error code.

## Agent skills

- [frappe-app-dev](../.agents/skills/frappe-app-dev/): `frappe/skills`, building Frappe apps: doctypes, controllers, hooks (it may describe a newer Frappe; v16 behavior wins)
- [mariadb-query-optimization](../.agents/skills/mariadb-query-optimization/): `mariadb/skills`, MariaDB query tuning for the reports

_Drafted by /audit from the repo, worth a quick human pass. Edit freely: once a line stops matching this draft, later runs treat it as curated and will flag rather than overwrite it._
