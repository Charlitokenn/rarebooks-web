# Browser regression tests

Run the link control tests against a configured local Books test site after `yarn build`.
Tests that open stored records save them first through `/api/v2` (`helpers/records.ts`), or answer their requests in the browser.

```sh
yarn playwright install chromium
yarn test:ui
```

The default site is `http://books-test.localhost:8000` with the local `Administrator` / `admin` login.
Set `BOOKS_TEST_URL`, `BOOKS_TEST_USER`, and `BOOKS_TEST_PASSWORD` to use another test site.
Set `BOOKS_BROWSER_CHANNEL=chrome` to use an installed Chrome browser.

`list-filter-database.spec.ts` seeds records on the site with `bench execute` and checks the rows its list filters return. `mobile-search.spec.ts` indexes its record for search the same way, as Frappe indexes saved records only every five minutes. `subscription-lock.spec.ts` puts the site in each subscription phase with `bench execute` (`set_hosted_phase`, and `make_user` for a Books User signed in as `books-user@example.com`), runs every phase on desktop and at phone width, and makes the site self hosted again at the end. Switching between hosted and self hosted waits up to a minute for the web workers' cached `site_config.json`. All three need `BOOKS_FILTER_TEST_BENCH` (the bench folder) and `BOOKS_FILTER_TEST_SITE` (a site with `allow_tests`); without them, these tests are skipped.

The `online-store*.spec.ts` tests need the store preview on: `bench --site <site> set-config books_store_preview 1 --parse`, then `bench --site <site> clear-cache`, since Frappe caches each user's boot.

`translation-walk.spec.ts` is the Swahili walk (spec 0033 AC-14). It signs in as a Books Manager, a Books User and a Books Cashier in Kiswahili, on desktop and on a phone, opens every screen each one's sidebar offers (plus a record, its print, a new form, the app menu, two refused saves and the setup wizard), and fails on any English chrome text or any `t` or `__` string with no translation. It seeds its `ZZT ` records with `bench execute`, so it needs `BOOKS_FILTER_TEST_BENCH` and `BOOKS_FILTER_TEST_SITE`, and a site built with `bench build` so the Swahili `.mo` is compiled. English that is truly data or a brand name goes in `fixtures/translation-allowlist.json`; anything else is a missing translation (`sw.csv` for Frappe core strings, `main.pot` and `sw.po` for Books strings) or a data area to mark `data-books-data`. A full run rewrites `fixtures/translation-where.json`, the routes each string shows on, which the review sheet reads; commit it.

The report table tests build and serve an isolated fixture with in-memory rows.
They do not need a Books site or a separate build:

```sh
yarn test:ui tests/ui/report-table.spec.ts
```

The POS layout tests use the real components and models with in-memory records.
They cover both layouts, every POS dialog, small windows, invoice selection, and keypad validation.
They do not need a running Books site:

```sh
yarn test:ui tests/ui/pos-layout.spec.ts
```
