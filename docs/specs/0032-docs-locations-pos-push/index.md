# 0032. User docs for location tracking, per user POS profiles and push notifications

**Date**: 2026-12-02 (updated 2026-12-06: the Notifications shot user)
**Status**: In Progress

Decision history (context, options and reasoning) lives in [rationale.md](rationale.md).

## Summary

Three features shipped without matching pages in the RareBooks docs on rarebooks.cc: location tracking (spec 0029), per user POS profiles (spec 0028) and push notifications (spec 0026). This spec adds two new docs pages (Location Tracking and Notifications), rewrites the profile and shift parts of the Point of Sale page, and adds short links from the pages these features touch. Four new screenshots come from a capture script that runs only against a local demo site. The /books Documentation links then open the new pages, so a user on the Location form or the Notifications tab lands on the right help.

## Requirements

**User stories**:
- As a shop owner with two shops, I want one docs page that explains location tracking end to end (turning it on, where each document gets its location, who sees what, the reports and the dashboard), so I can set it up without guessing.
- As a manager with several counters, I want the Point of Sale page to say how profiles, users, cash accounts and shifts work now, so I give each cashier the right profile.
- As a Books Manager, I want a page that tells me how to turn pushes on for my phone and which events send them, so I know when money comes in.
- As a user in /books, I want Documentation on the Location form, a POS profile and the Notifications tab to open the matching page, never a fallback.

**Acceptance criteria** (the contract, each criterion is IDed and independently checkable):

Location tracking (spec 0029):
- **AC-1**: A new page `src/content/docs/settings/location-tracking.mdx` (title "Location Tracking") explains, in the docs' own voice (second person, bold UI labels, numbered steps):
  - turning on **Track income and expenses by location** in the **General** tab of Settings, that it needs at least two locations, and that turning it off hides every location field, filter and the dashboard picker but keeps the saved values (0029 AC-1, AC-20);
  - where each document gets its location: the default chain for sales invoices, purchase invoices, expenses and payments; POS sales from their profile's **Inventory**; returns from the original invoice (non POS) or the refunding profile (POS); a payment from the invoices it settles when they all agree; every journal entry row needing a location, bank and cash rows included; automatic shipments and purchase receipts moving stock at the invoice's location; and stock value split by location (0029 AC-3 to AC-9);
  - that a submitted document's location can't change, and the fix is cancel and Duplicate (0029 AC-10);
  - the **Location** filter on Profit and Loss and General Ledger (with "All locations" and "No location"), the Location column on General Ledger and on the Sales Invoice, Purchase Invoice and Expense lists (0029 AC-11 to AC-13);
  - the dashboard location picker, that the pick is remembered in this browser, and that the Account balances card always shows all locations (0029 AC-14);
  - limiting a user to some locations with the **Users** table on a Location (Books Manager or System Manager only), the **Default** tick, that a user in no table sees every location, that Administrator is never limited, and that a limited user can't open the Balance Sheet, Trial Balance or the Account balances card (0029 AC-15 to AC-17);
  - that turning tracking on fills the location on past documents in the background where it can be worked out, and the rest shows as "No location" (0029 AC-18).
- **AC-2**: One line links to the new page are added, each in the section where the feature shows: `financial-reports/profit-and-loss-statement.mdx`, `financial-reports/general-ledger.mdx`, `financial-reports/balance-sheet.mdx`, `financial-reports/trial-balance.mdx`, `basics/dashboard.mdx`, `transactions/journal-entries.mdx`, `transactions/payments.mdx`, `transactions/sales-invoice.mdx` (automatic shipments), `getting-started/roles-and-permissions.mdx` and `settings/settings.mdx` (the General tab row).

Per user POS profiles (spec 0028):
- **AC-3**: `src/content/docs/transactions/point-of-sale.mdx` has its POS Profile section rewritten: the **Users** table (who may use the profile), the optional **Counter Cash Account** per profile (else the one in POS Settings), that a manager may use every profile, that a site with no users listed on any profile works as before with one shared profile and shift, and that a profile's **Inventory** and **Counter Cash Account** can't change while it has an open shift (0028 AC-1, AC-2, AC-12, AC-13).
- **AC-4**: The shift steps and the shifts section are rewritten to match 0028: the picker shown to a user with several profiles (with each profile's location and whether a shift is open), the remembered pick in this browser, the profile name and **Switch profile** in the POS header; one open shift per profile, not per user; anyone allowed on a profile (or a manager) can close its shift; held sales stay with the profile they were saved under; a return uses the current profile and its shift; the shift lists show and filter by **POS Profile**; POS can't be turned off while any profile has an open shift (0028 AC-3, AC-5, AC-7, AC-10, AC-11, AC-15). Every sentence now wrong is removed or fixed, including "Each user has their own shift", "A user can have only one open shift" and "Each cashier selects a profile when they open a shift".
- **AC-5**: The POS page says a POS sale's location comes from its profile and links to the Location Tracking page (0029 AC-4).

Push notifications (spec 0026):
- **AC-6**: A new page `src/content/docs/settings/notifications.mdx` (title "Notifications") explains:
  - turning pushes on for this device with **Turn on notifications** in the app menu's Help group, the browser's permission prompt, turning them off with **Turn off notifications**, and that signing out stops pushes on that device (0026 AC-2, AC-4);
  - that only users with a real email see the menu item, and on an iPhone or iPad /books must be opened from the Home Screen first (linking to `getting-started/using-rarebooks-on-a-phone`);
  - who receives pushes (Books Managers and System Managers, not the person who made the payment) and the four events with their titles: Payment received, Low stock, the Daily low stock reminder (once a day, around 08:00 site time) and Subscription (0026 AC-5 to AC-7, AC-15);
  - the **Notifications** tab of Settings with its four switches, that only a Books Manager or System Manager can change it, and that a switch that is off stops that event for the whole shop and turning it on again resends nothing (0026 AC-8);
  - what tapping a push opens (0026 AC-11), and that a device not used for 90 days stops getting pushes (0026 AC-14);
  - one note: if **Turn on notifications** is missing from the menu, push is not set up on this site or the browser does not support it. No mention of Firebase or site config keys.
- **AC-7**: `masters/items.mdx` documents the **Reorder level** field (shown when the item is tracked, 0 means no alert) and links to the Notifications page; `getting-started/using-rarebooks-on-a-phone.mdx` links to it too.

Screenshots:
- **AC-8**: A new script `scripts/docs-screenshots.mjs` (run with `npm run screenshots:docs`) signs in to a local seeded demo site, `BOOKS_SHOTS_USD_URL` (default `http://shots-usd.localhost:8000`) as Administrator with `BOOKS_SHOTS_PASSWORD`, and refuses to run against any address that isn't `localhost` or a `*.localhost` host. Before capturing it makes, through the Frappe REST API and only when missing, a second Books Location "Branch", a second Books Pos Profile "Branch Counter" at that location, a demo user listed on Branch's Users table, and a second demo user `docs.manager@example.test` (first name Docs, last name Manager) with the Books Manager role whose password is set to `BOOKS_SHOTS_PASSWORD` when it is made; if that user already exists, the script only adds the Books Manager role and sets `enabled` 1 when they are missing, and never changes its password. It then turns location tracking on. Running it twice changes nothing more.
- **AC-9**: The script saves four PNGs to `public/images/docs/`, named in the existing `books-docs-<page>-<n>-<subject>-v4.png` pattern: the dashboard with the location picker open, the Branch Location form with its Users table, the POS profile picker with both profiles, and the Settings Notifications tab. Each is used on its page with alt text that says what it shows.
- **AC-10**: The Notifications tab shot needs push on, so the script's header comment tells you to set placeholder values for `books_fcm_service_account`, `books_fcm_web_config` and `books_fcm_vapid_key` on the local capture site only. Push is never on for Administrator (0026 AC-2), so the script takes that one shot last, signed in as `docs.manager@example.test` in a second browser context (same 1600 x 1000 viewport, the same tawk.to block, closed after the shot); the other three stay as Administrator. It signs in first and checks `books.push` after, so the causes stay apart. If that shot can't be taken, the script skips it with a message naming the real cause, instead of failing the other three: "the site's password policy refused BOOKS_SHOTS_PASSWORD" (417 when making the user), "could not sign in as docs.manager@example.test (it may have another password)" (401 at sign in), or "push is not set up on this site" (set the placeholders and restart). Any other error stays fatal, as for the other shots. No real Firebase key is used.

Links and guards:
- **AC-11**: In rarebooks-web `frontend/src/utils/docs.ts`, `docsPathMap` maps `ModelNameEnum.Location` to `/settings/location-tracking/`, `ModelNameEnum.NotificationSettings` (the Settings tab) to `/settings/notifications/`, and `ModelNameEnum.POSProfile` to `/transactions/point-of-sale/`. `frontend/tests/docs_pages.json` lists the two new pages with any anchors the map uses, and the existing docs link tests (`docs-links.test.mjs`, `mapped-docs.test.mjs`) pass against the sibling rarebooks-site checkout.
- **AC-12**: In rarebooks-site, `tests/docs/docs-head-snapshot.json` is written again with `scripts/docs-head-snapshot.mjs --write`, gaining only the two new pages; every existing URL, title and canonical stays the same. `npm run check` and `npm test` pass, including the contrast and no scripts docs tests. Both pages show in the Settings sidebar group with no `astro.config.mjs` change (the section already autogenerates).
- **AC-13**: Spec 0029's open item "Docs page for location tracking in `rarebooks-site`, and its entry in the documentation link map (spec 0015)" is ticked with a pointer to this spec.

## Decision

**Chosen option**: Option 1: one docs catch up spec with two new settings pages, a POS rewrite, and scripted screenshots.

The three features get their docs through this one spec, built on rarebooks-site `site-revamp` and rarebooks-web `v16-dashboard-features`, without reopening the three shipped specs.

**Implementation skills**: `playwright-best-practices` (for the capture script) · `code-style` (`frappe/skills`, `.agents/skills/code-style/`, for the `docs.ts` change)

## Feature design

**Data model sketch**: No schema change. The capture script creates demo data on a local demo site only:

| Record | Fields set by the script | Source |
|---|---|---|
| Books Location "Branch" | name | new |
| Books Pos Profile "Branch Counter" | `inventory` = Branch; other fields copied from "Kilima Counter" | the demo seed's profile (`frappe_books/demo/shop.py` `POS_PROFILE`) |
| Books Location "Branch" Users row | `user` = a demo user, `is_default` 1 | a User the script creates (`docs.shots@example.test`, Books User) when missing |
| User `docs.manager@example.test` | first name Docs, last name Manager, role Books Manager, `enabled` 1, `new_password` = `BOOKS_SHOTS_PASSWORD`, `send_welcome_email` 0 | made when missing, for the Notifications shot only. `@example.test` counts as a real email (`has_real_email` only refuses `@example.com`), and Books Manager may use push (0026 AC-2) and read the Notifications tab (0026 AC-8) |
| Books Accounting Settings | `enable_location_tracking` = 1 | needs Branch to exist first (0029 AC-1) |

**API surface** (the capture script's calls, all Frappe REST on the local site, as Administrator unless the row says otherwise):

| Call | Method | Key inputs | Key outputs | Auth | Key errors |
|---|---|---|---|---|---|
| `/api/method/login` | POST | `usr` Administrator, `pwd` from `BOOKS_SHOTS_PASSWORD` | session cookie | password | 401: stop with "check BOOKS_SHOTS_PASSWORD" |
| `/api/resource/Books Location/Branch` | GET, then POST if 404 | name | the location | session | 417 on save: stop and print the message |
| `/api/resource/Books Pos Profile/Branch Counter` | GET, then POST if 404 | `inventory`, copied fields | the profile | session | as above |
| `/api/resource/User/docs.shots@example.test` | GET, then POST if 404 | email, first name, role Books User | the user | session | as above |
| `/api/resource/Books Location/Branch` | PUT | `users` table with the demo user | the location | session | as above |
| `/api/resource/User/docs.manager@example.test` | GET, then POST if 404; PUT only the missing role or `enabled` if it exists | email, first and last name, role Books Manager, `enabled` 1, `new_password` (POST only), `send_welcome_email` 0 | the user | session | 417 on POST: skip the Notifications shot (password policy); other errors stop |
| `/api/method/login` (second browser context, after opening the site) | POST | `usr` docs.manager@example.test, `pwd` from `BOOKS_SHOTS_PASSWORD` | session cookie for the Notifications shot | password | 401: skip that shot with "could not sign in as docs.manager@example.test"; other statuses stop |
| `/api/resource/Books Accounting Settings/Books Accounting Settings` | PUT | `enable_location_tracking` 1 | settings | session | "Add a second location..." means the Branch step failed |

**Value sourcing**:

| Action | Value produced / displayed | Source |
|---|---|---|
| Page text, all three features | behavior described | the shipped specs 0026, 0028, 0029 (their ACs) checked against the running app on the capture site, not memory |
| Settings tab names in the docs | "General", "Notifications" | `frontend/src/pages/Settings/useSettings.ts` tab titles |
| Menu item labels and toasts | "Turn on notifications", "Notifications are on for this device." | 0026 AC-2, AC-4 strings as built in `frontend/src/utils/pushNotifications` |
| Push titles listed on the Notifications page | "Payment received", "Low stock: {item}", "Low stock items: {count}", subscription titles | 0026 AC-5, AC-6, AC-7, AC-15 |
| Daily reminder time | about 08:00 in the site's time zone | 0026 AC-15 |
| Capture site address | URL | `BOOKS_SHOTS_USD_URL`, default `http://shots-usd.localhost:8000` (same as `home-screenshots.mjs`) |
| Admin password | secret | `BOOKS_SHOTS_PASSWORD` environment variable, never written to a file or printed |
| Screenshot file names | `books-docs-<page>-<n>-<subject>-v4.png` | the existing pattern in `public/images/docs/` |
| Image size | 1600 by 1000 pixels (viewport 1600 by 1000, device scale 1) | every existing `*-v4.png` in `public/images/docs/` is 1600 by 1000 |
| Docs link targets | page paths | `docs.ts` `docsPathMap`, checked by `docs_pages.json` |

**Key invariants**:
- The script never runs against a non local address, never touches a customer site, and never stores or prints the password.
- Every docs URL, title and canonical that exists today stays the same (spec 0024 AC-10). Only the two new pages are added to the snapshot.
- No sentence on the POS page contradicts spec 0028; no page describes location tracking as on by default.
- Docs pages stay prerendered with no scripts (spec 0024), so images are plain Markdown images.

**Security model**: Docs are public; they describe roles (Books Manager, System Manager, Books User, Books Cashier) but expose no config key names, secrets or internal hosts. The capture script uses a local Administrator password from the environment only.

**Configuration required**:
- `BOOKS_SHOTS_PASSWORD`: Administrator password of the local demo site (already used by `screenshots:home`), also given to `docs.manager@example.test` when the script makes it. No second secret.
- `BOOKS_SHOTS_USD_URL` (optional): the local USD demo site address.
- Local capture site only: placeholder `books_fcm_service_account`, `books_fcm_web_config`, `books_fcm_vapid_key` in its `site_config.json`, so the Notifications tab renders.

**Critical test scenarios**:
- Happy path: on a fresh seeded USD shots site, `npm run screenshots:docs` makes Branch, Branch Counter and the user, turns tracking on, and writes four PNGs; a second run writes the same four and creates nothing new, verifies **AC-8**, **AC-9**.
- Failure case: with no placeholder FCM keys, the script writes three PNGs and prints that the Notifications shot was skipped because push is not set up; with the keys set but `docs.manager@example.test` given another password, it writes three PNGs and prints that it could not sign in as that user; with `BOOKS_SHOTS_USD_URL=https://demo-us.rarebooks.cc` it refuses before signing in, verifies **AC-8**, **AC-10**.
- Links: opening Documentation from the Location form, a POS Profile and the Settings Notifications tab lands on the new or rewritten page, and `docs-links.test.mjs` passes with the sibling checkout, verifies **AC-11**.
- Guards: `npm test` in rarebooks-site passes with the new snapshot, and the diff of `docs-head-snapshot.json` only adds two entries, verifies **AC-12**.

## Build plan

Tracer Bullet: the first slice takes one page all the way through (text, screenshot, link map, guards) before the other two follow the same path.

1. Location tracking thread: write `settings/location-tracking.mdx`; write `scripts/docs-screenshots.mjs` with the local address guard, the idempotent demo data steps and the dashboard picker and Location Users shots; add `npm run screenshots:docs`; add the `ModelNameEnum.Location` entry to `docsPathMap` and the page to `docs_pages.json`; write the head snapshot again. Satisfies **AC-1**, **AC-8**, **AC-9**, **AC-11**, **AC-12**.
2. Location links: add the one line links to the ten existing pages and tick spec 0029's docs item. Satisfies **AC-2**, **AC-13**.
3. POS rewrite: rewrite the profile, shift and shift list parts of `point-of-sale.mdx`, add the location line, add the profile picker shot to the script, and map `ModelNameEnum.POSProfile`. Satisfies **AC-3**, **AC-4**, **AC-5**, **AC-9**, **AC-11**.
4. Notifications: write `settings/notifications.mdx`, the Reorder level text on `items.mdx`, the link from the phone page, the Notifications tab shot with its skip rule (taken as `docs.manager@example.test`, made when missing, in its own browser session), the `NotificationSettings` map entry, and the snapshot again. Satisfies **AC-6**, **AC-7**, **AC-9**, **AC-10**, **AC-11**, **AC-12**.
5. Check every page against the running capture site (each label, tab name and message as it appears), run `npm run check`, `npm test`, and the frontend docs link tests, then verify on rarebooks.cc after the site deploys. Satisfies **AC-1** to **AC-7**, **AC-12**.

## Consequences

**Positive**:
- Every shipped feature through spec 0031 has a docs page, and /books links land on it.
- The capture script can retake the four shots after a UI change, instead of hand work.

**Negative / tradeoffs**:
- The script creates demo data (a second location, profile and user) and turns tracking on for the local USD shots site, which changes how that site looks for `screenshots:home` afterwards (location columns and the picker show). Turn tracking off before taking homepage shots, or use a fresh site.
- The Notifications shot needs placeholder Firebase values on the capture site, one more manual setup step.
- The local capture site gains a Books Manager user that shares the Administrator password. Acceptable on a local `*.localhost` site only, which the address guard enforces.
- Two repos change together (pages in rarebooks-site, map in rarebooks-web); the sibling drift test fails until both are in place.

**Neutral**:
- The POS Settings screenshot (`...-pos-settings-v4.png`) is kept; it still shows the default counter's cash account, which is still right.

## Follow-up

- [ ] After deploy, confirm the two new pages are live on rarebooks.cc (rarebooks-site `site-revamp` is 56 commits ahead of `main`; check which branch deploys).
- [ ] Consider a docs step in the `/scope` feature template, so a future feature ships its docs page as one of its own ACs, as specs 0030 and 0031 did.

## Rationale

Reasoning and options: see [rationale.md](rationale.md).
