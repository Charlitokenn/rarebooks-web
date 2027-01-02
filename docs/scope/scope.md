# Scope: RareBooks version-16 dashboard port

The version-16 branch is the stable release of RareBooks on Frappe 16 and MariaDB. This slice brings three dashboard features across from `develop`: the Account balances card, the Best sellers chart, and choosing which accounts the balances card lists. They are ported by hand, not cherry picked, because `develop` renamed the ledger and invoice fields that this code reads.

**Build approach:** Tracer Bullet (each feature is built end to end, server query, permission check, Vue card and tests, and works before the next starts).
**Workflow:** GA (after `/develop`: `/check verify` on a real v16 site, `/test`, a fresh model `/check review`, then `/document`). The project default level of rigor. `/architect` is the recommended first stop for a feature with a real decision, but skippable when you already know the build. Any feature can carry its own tag (e.g. `· Beta`) to do more or less.

_These are recommendations to keep your build orderly, not requirements. Skip anything that does not fit: if you already know how to build a feature, use `/develop` and skip `/architect`. You decide when a feature is `done`._

## At a glance

| # | Feature | Phase | Status |
|---|---------|-------|--------|
| A | Dashboard (period picker, invoice cards, cashflow, profit and loss, top expenses) | Existing | existing |
| B | Marketing site, current look (homepage, compare, alternatives) | Existing | existing |
| 1 | Project context for version-16 | Foundation | done |
| 2 | Account balances card | Slice 1 | done |
| 3 | Best sellers chart | Slice 2 | done |
| 4 | Choose dashboard accounts | Slice 3 | done |
| 5 | Expenses | Slice 4 | done |
| 6 | Trial and read only lock | Slice 5 | done |
| 9 | Lock hardening | Slice 5 | in-progress |
| 7 | Trial end export and site removal | Slice 5 | in-progress |
| 8 | Billing control site | Slice 5 | in-progress |
| 11 | Hosting on Frappe Cloud | Slice 5 | in-progress |
| 12 | Custom domains on registration | Slice 5 | in-progress |
| 10 | Support chat | Slice 6 | in-progress |
| 13 | Self serve onboarding | Slice 7 | in-progress |
| 14 | Documentation links to the RareBooks docs | Slice 8 | done |
| 15 | Release a sign up | Slice 9 | in-progress |
| 16 | Marketing design system | Slice 10 | in-progress |
| 17 | Marketing nav and footer | Slice 10 | in-progress |
| 18 | Marketing homepage | Slice 10 | in-progress |
| 19 | Pricing page | Slice 10 | in-progress |
| 20 | Compare and alternatives pages | Slice 10 | in-progress |
| 21 | Sign up conversion tracking | Slice 10 | planned |
| 22 | Marketing site load speed | Slice 10 | in-progress |
| 23 | Welcome page after sign up | Slice 7 | in-progress |
| 24 | Dashboard greeting | Slice 11 | done |
| 25 | Docs and blog restyle | Slice 12 | in-progress |
| 26 | Bulk import from the control site | Slice 13 | in-progress |
| 27 | Push notifications | Slice 14 | done |
| 28 | Product analytics with PostHog | Slice 15 | in-progress |
| 29 | Per user POS profiles | Slice 16 | done |
| 30 | Location tracking for income and expenses | Slice 16 | done |
| 31 | Bulk upload of Price Lists | Slice 17 | done |
| 32 | Opening stock on a Material Receipt | Slice 18 | done |
| 33 | User docs for location tracking, POS profiles and push | Slice 19 | done |
| 34 | Swahili everywhere on /books | Slice 20 | in-progress |
| 35 | Lipa Namba fallback on the Subscription page | Slice 21 | done |
| 36 | Grand slam offers on the marketing site | Slice 22 | reverted |
| 37 | Campaign attribution funnel | Slice 15 | done |
| 38 | Temporary address until the domain is live | Slice 23 | in-progress |
| 39 | Ad conversions for TikTok and Meta | Slice 24 | in-progress |
| 40 | Online store settings | Slice 25 | done |
| 41 | Store home and item listing | Slice 25 | done |
| 42 | Store item page | Slice 25 | done |
| 43 | Store cart | Slice 25 | done |
| 44 | Store checkout | Slice 25 | done |
| 45 | Online orders in Books | Slice 25 | done |
| 46 | TikTok and Meta pixels on the store | Slice 26 | in-progress |
| 47 | Store search engines and link sharing | Slice 26 | in-progress |
| 48 | Store load speed on cheap phones | Slice 26 | in-progress |
| 49 | User docs for the online store | Slice 26 | done |
| 50 | POS tab on phones | Slice 27 | done |
| 51 | POS discounts | Slice 28 | done |
| 52 | Items sold notifications | Slice 29 | in-progress |
| 53 | Tanzania monthly plan | Slice 30 | in-progress |

## Already built

### A. Dashboard · existing
The version-16 dashboard: a period picker, paid and unpaid invoice cards, the cashflow chart, profit and loss, and top expenses. The new cards join it as one more row. code in `frontend/src/pages/Dashboard/` and `frappe_books/reports/dashboard.py`

### B. Marketing site, current look · existing
The `rarebooks-site` marketing pages as they are before the redesign: the homepage (Hero, Comparison, Guarantee, Pricing, Call to action), the Navbar and Footer, and the compare and alternatives pages, on the purple brand tokens in `global.css`. code in `rarebooks-site` (`src/pages/index.astro`, `src/components/`, `src/layouts/CompareLayout.astro`, `src/layouts/AlternativesLayout.astro`, `src/styles/global.css`)

## Foundations

### 1. Project context for version-16 · done
version-16 has no `AGENTS.md`, so `/architect` and `/develop` have no project rules to read. Draft them from the real v16 code, so later skills don't follow develop's rules (Frappe 17, three databases).
**Done when:** root and nested `AGENTS.md` describe the v16 stack (Frappe 16, MariaDB, frappe-ui 1.0.0, `Books Ledger Entry`) and its lint, typecheck and test commands.
- [x] Capture the project context: `/audit`

## Slice 1: Account balances card

### 2. Account balances card · done
A dashboard card that lists each leaf cash and bank account's balance as of today, with the total. Each account links to the General Ledger for that account. Ported from develop's spec 0001.
**Done when:** a ledger reader sees each cash and bank balance as of today and the total, the balances don't reload on a period change, a user without ledger read gets a permission error from the server and sees no card, and the card works on a phone.
spec [0001](../specs/0001-account-balances-card/index.md)
code in `frappe_books/reports/dashboard.py` and `frontend/src/pages/Dashboard/AccountBalances.vue`
- [x] Design it (spec): `/architect account balances card` (port develop's spec 0001 to the v16 names: `Books Ledger Entry`, `reverted`)
- [x] Build it: `/develop account balances card`
  - [x] Server method `get_cash_balances` with its happy path, cut off and permission tests (AC-1, AC-2, AC-4, AC-8)
  - [x] Thin card end to end: client call, minimal card, the new dashboard row and its gate, mobile mock (AC-1, AC-3, AC-4, AC-8, AC-11, AC-12)
  - [x] Card complete: colors, ledger links, scrolling with sticky header and Total, loading, empty and error states, stale load guard, zero and negative tests (AC-5, AC-6, AC-7, AC-9, AC-10, AC-12)
  - [x] Layout polish and Playwright tests, desktop and phone (AC-2, AC-3, AC-6, AC-7, AC-9, AC-10, AC-11, AC-12)
- [x] Verify it: `/check verify account balances card`
- [x] Test it: `/test account balances card`
- [x] Review it (fresh model): `/check review account balances card`
- [x] Document it: `/document account balances card`

## Slice 2: Best sellers chart

### 3. Best sellers chart · done
A donut chart of the period's five best selling items by base currency sales, with the total sales of every item. Ported from develop's spec 0002 in its final top five shape, with no Others slice.
**Done when:** a sales reader sees the period's top five items and the total, with returns netted in. A sale made late on the period's last day counts. A user who can read sales but not the ledger still sees the chart, in the left half of the row.
spec [0002](../specs/0002-best-sellers-chart/index.md)
code in `frappe_books/reports/dashboard.py` and `frontend/src/pages/Dashboard/BestSellers.vue`
- [x] Design it (spec): `/architect best sellers chart` (port develop's spec 0002 to the v16 names: invoice `date` as a Datetime, item link `item`, `exchange_rate`, item name from the Item's own name; settle whether Frappe 16's `get_list(run=False)` works as a subquery and whether frappe-ui 1.0.0 has the chart props used)
- [x] Build it: `/develop best sellers chart`
  - [x] Server method `get_best_sellers` on one `get_list`, the shared invoice fixture, happy path and the permission test for every sales role (apply the fallback if a role fails) (AC-1, AC-4, AC-6, AC-8)
  - [x] Thin card end to end: client call, minimal `BestSellers.vue`, the widened row gate, mobile mock (AC-6, AC-7, AC-8, AC-10)
  - [x] Edge rule tests: discounts, currency, period edge, returns, draft and cancelled, zero or below, ties, few and none (AC-1, AC-2, AC-3, AC-4, AC-5, AC-9)
  - [x] Card complete and Playwright tests, desktop and phone: states, centre label, left column fallback, no click action (AC-6, AC-7, AC-9, AC-10, AC-11)
- [x] Verify it: `/check verify best sellers chart`
- [x] Test it: `/test best sellers chart`
- [x] Review it (fresh model): `/check review best sellers chart`
- [x] Document it: `/document best sellers chart`

## Slice 3: Choose dashboard accounts

### 4. Choose dashboard accounts · done
Let a user who can save Accounting Settings pick which leaf asset and liability accounts the balances card lists, from a Dashboard section in Accounting Settings. With none picked, the card falls back to every cash and bank account. Ported from develop's spec 0003.
**Done when:** picked accounts show on the card in chart order. A duplicate or a non leaf, non asset, non liability pick is refused on save. A saved pick that later stops qualifying is skipped on the card and doesn't block saving other settings. The "Choose accounts" button shows only to users who can write Accounting Settings.
spec [0003](../specs/0003-choose-dashboard-accounts/index.md)
code in `frappe_books/reports/dashboard.py`, `frappe_books/frappe_books/doctype/books_accounting_settings/`, `frappe_books/frappe_books/doctype/books_dashboard_account/` and `frontend/src/pages/Dashboard/AccountBalances.vue`
- [x] Design it (spec): `/architect choose dashboard accounts` (port develop's spec 0003; merge into v16's own Accounting Settings model and controller, which differ from develop's)
- [x] Build it: `/develop choose dashboard accounts`
  - [x] Server thread: Books Dashboard Account child table, `_dashboard_accounts()` read through `get_list` with the Settings check and the Cash and Bank fallback, delete block, test helper, read path and delete tests first (AC-4, AC-5, AC-8, AC-9, AC-10)
  - [x] Settings end to end: `DashboardAccount` row model with no Create, help line in `SettingsField.vue`, read only check for non writers, node test, pick shows on the card after the reload (AC-1, AC-2, AC-6)
  - [x] Save rules and the gate: `validate_dashboard_accounts()` with the stale row rule, `canRead.settings` on the dashboard row and card, Python rule, mirror and permission tests (AC-3, AC-4, AC-5, AC-9)
  - [x] "Choose accounts" button in every card state, then Playwright tests for the settings flow, the button and the gate, desktop and phone (AC-1, AC-2, AC-4, AC-5, AC-6, AC-7, AC-9)
- [x] Verify it: `/check verify choose dashboard accounts`
- [x] Test it: `/test choose dashboard accounts`
- [x] Review it (fresh model): `/check review choose dashboard accounts`
- [x] Document it: `/document choose dashboard accounts`

## Slice 4: Expenses

### 5. Expenses · done
Let you record, view and change the money the business spends that isn't a purchase invoice (rent, utilities, fees). Expenses get their own list and form, reached from the sidebar under Purchases. Bulk upload goes through the Import Wizard: Managers only, and each expense is saved as a draft (AC-12).
**Done when:** a user with the right role can create, view, edit and list expenses from Purchases → Expenses in the sidebar. The server checks the caller's rights for every action. The list and form work on a phone.
spec [0004](../specs/0004-expenses/index.md) · code in `frappe_books/frappe_books/doctype/books_expense/`, `frappe_books/accounting/accounts.py` and `frontend/models/baseModels/Expense/`
- [x] Design it (spec): `/architect expenses` (settle the data model, whether an expense posts to the ledger and feeds the dashboard's Top Expenses, which roles can record or change one, and what editing means once it is submitted)
- [x] Build it: `/develop expenses`
  - [x] Server thread: Books Expense and its rows, the EXP- series and patch, the controller that validates, posts, cancels and deletes, and its Python tests (AC-4, AC-5, AC-6, AC-8, AC-16)
  - [x] Thin screen end to end: models, sidebar item, list, General Ledger Ref Type, node tests and a Playwright happy path (AC-1, AC-2, AC-3, AC-5, AC-6)
  - [x] Pickers and rules: the Paid From server search with the `linkQueries` hook, supplier filters, the duplicate warning, and tests (AC-3, AC-4, AC-7, AC-8)
  - [x] Entry points and extras: phone create menu, search, linked entries, import, print format, Duplicate (AC-9, AC-10, AC-11, AC-12, AC-13, AC-14)
  - [x] Phone layout and the full Playwright suite, desktop and phone, with the Cashier gate (AC-8, AC-15)
  - [x] Books User pickers: two account searches gated on the expense rights, so a Books User records expenses without account rights (AC-3, AC-8, AC-17)
  - [x] Server messages: show a message returned with a successful save as a toast, so the duplicate warning reaches you, per spec [0006](../specs/0006-server-messages-on-success.md) (AC-7)
- [x] Verify it: `/check verify expenses`
- [x] Test it: `/test expenses`
- [x] Review it (fresh model): `/check review expenses`
- [x] Document it: `/document expenses`

## Slice 5: Subscription gating

A new site gets a 30 day clock: days 1 to 21 are the free trial, and days 22 to 30 are the window to pay. A site that hasn't subscribed by day 26 turns read only. On day 30 the data is sent to the owner and the site is removed.

### 6. Trial and read only lock · done
Track each site's trial clock and subscription state. Show how many days are left and how to subscribe. From day 26, without a subscription, the site turns read only: you can still view and export your records, but you can't add or change anything. Paying lifts the lock at once.
**Done when:** a new site has full access on days 1 to 25, sees a subscribe prompt from day 22, and from day 26 without a subscription the server refuses every create, edit, submit, cancel and delete (no matter the role) while viewing and export still work. A subscribed site is never locked. The prompt and the lock notice work on a phone.
spec [0005](../specs/0005-trial-read-only-lock/index.md) · code in `frappe_books/subscription/` and `frappe_books/frappe_books/doctype/books_subscription/`
- [x] Design it (spec): `/architect trial and read only lock` (settle where the trial clock and subscription state live and who can change them, how payment is taken and confirmed, how the server enforces read only across every doctype and whitelisted method, what export covers, and what happens with time zones and a payment that arrives late in the window)
- [x] Build it: `/develop trial and read only lock`
  - [x] Server thread: the read only transaction spike first, Books Subscription single and its guard, phase and time zone rules, install and patch, `before_request` and `before_job` locks with the allowlist, wildcard `doc_events`, `apply_state`, Python tests (AC-1, AC-2, AC-3, AC-5, AC-6, AC-7, AC-9, AC-17, AC-18)
  - [x] Thin UI end to end: status in boot, the banner in the app shell, lock error mapping in `api.ts`, the Subscription page and sidebar item, node tests and one Playwright locked save test (AC-2, AC-3, AC-4, AC-5, AC-8)
  - [x] Control site contract: signing helpers, `receive_state` with rate limit and replay rule, signed pull, `start_checkout`, plans and the return refresh, payment pending and Retry states, the control stub and tests (AC-10, AC-11, AC-12, AC-15, AC-16)
  - [x] Paid lifecycle: active, renew soon, grace and lapsed texts and boundary tests (AC-13, AC-14)
  - [x] Phone layout and the full Playwright suite, desktop and phone, across every phase (AC-19, rechecks AC-2 to AC-16)
  - [x] Review follow ups (spec 0005 milestone 6): `lock_reason` and no dates for a site locked with no trial start, and an atomic claim of the 10 second pull window that a push clears (AC-8, AC-12, AC-16)
- [x] Verify it: `/check verify trial and read only lock`
- [x] Test it: `/test trial and read only lock`
- [x] Review it (fresh model): `/check review trial and read only lock`
- [x] Document it: `/document trial and read only lock`

### 9. Lock hardening · in-progress
Close the minor findings from the fresh model review of feature 6, so the paywall holds up under real traffic and real mistakes, and make its tests independent of what the test site was left in. (from review 2026-11-18-v16-dashboard-features-trial-lock)
**Done when:** two pushes at once never answer 400 or log a false "bad value"; a checkout link is accepted only over https outside developer mode; a bad time zone in System Settings falls back to UTC and logs once instead of failing every request; Frappe's own maintenance mode no longer shows "Subscribe to make changes again"; the first refused write after a site turns read only shows the current phase's text; the time zone and concurrent push paths have tests; and the two order sensitive tests (`test_is_locked_reads_nothing_on_an_unmanaged_site`, `test_a_bad_value_answers_400_and_changes_nothing`) set their own starting state, with the Milestone 6 setup line in `verify.md` fixed.
spec [0007](../specs/0007-lock-hardening/index.md) · code in `frappe_books/subscription/` and `frontend/src/utils/subscription.ts`
- [x] Design it (spec): `/architect lock hardening` (most items update spec 0005: how concurrent pushes are serialized, the wording for a real maintenance mode, the time zone fallback, and whether the client waits for a fresh status before the first lock notice)
- [x] Build it: `/develop lock hardening`
  - [x] Server hardening: the locking read for pushes, pulls and checkout, the 400 or 500 split, the https checkout rule, and the UTC fallback in the subscription clock, with no log of its own (AC-1, AC-2, AC-3, AC-4)
  - [x] The right notice on the first refused write: `with_plans` on `get_subscription`, the awaited status, the maintenance text and the loop guard (AC-5, AC-6, AC-7)
  - [x] Tests that don't depend on the site: `clear_trial_start()`, the two order sensitive tests, and spec 0005's verify.md setup line (AC-8)
- [ ] Verify it: `/check verify lock hardening`
- [x] Test it: `/test lock hardening`
- [x] Review it (fresh model): `/check review lock hardening`
- [x] Document it: `/document lock hardening`

### 7. Trial end export and site removal · in-progress
On day 30, if the site still hasn't subscribed, zip every record, email it to the owner, then remove the site for good. This can't be undone, so warnings go out before it happens.
**Done when:** an unsubscribed site gets warnings before day 30, then on day 30 the owner receives a zip of all their records and the site is removed. A site that subscribes at any point before the removal is never removed. A failed export or email stops the removal and gets flagged, it doesn't delete anyway.
spec [0007](../specs/0007-trial-end-export-removal/index.md) · code in `frappe_books/subscription/removal.py`, `frappe_books/subscription/runner.py`, `frappe_books/commands.py`, and the `rarebooks_control` repo (Milestone 4)
- [x] Design it (spec): `/architect trial end export and site removal` (settle what runs the removal, since a site can't safely remove itself, what the zip holds and in what format, how a large zip reaches the owner, the warning schedule, retries and a safety hold, and what is kept for legal or audit reasons; spec 0005 gives the day 30 `removal_on` date and the `lapsed` phase, and suggests the billing control site as the runner)
- [ ] Build it: `/develop trial end export and site removal`
  - [x] One export end to end against stubs: lapsed `removal_on`, the two Books Subscription fields, `removal.py`, `build_export`, the `books-removal-run` command with its secrets file and signed calls, the new banner texts (AC-1, AC-2, AC-3, AC-5, AC-6, AC-7, AC-8, AC-15, AC-18, AC-19)
  - [x] Cancel and failure paths: `clear`, `step_failed` with secret scrubbing, deferred exports, control site down (AC-11, AC-12, AC-15)
  - [x] The drop behind dry run: local and remote checks, Frappe's in process drop with the case's archived path, repeat safe, phone layout and Playwright (AC-9, AC-10, AC-14, AC-19)
  - [x] Control site removal side, in `rarebooks_control` (needs feature 8): hosting bench, removal case and warnings, signed endpoints, emails, download link, approval, cap, kill switch, alerts (AC-4, AC-5, AC-7, AC-9, AC-11 to AC-17, AC-20, AC-21)
  - [ ] Rollout: replaced by feature 11 (spec 0010), which moves the runner onto the control site and the Frappe Cloud API
- [ ] Verify it: `/check verify trial end export and site removal`
- [ ] Test it: `/test trial end export and site removal`
- [ ] Review it (fresh model): `/check review trial end export and site removal`
- [ ] Document it: `/document trial end export and site removal`

### 8. Billing control site · in-progress
A small central Frappe app of yours (`rarebooks_control`, its own repo) that keeps the list of hosted sites and their per site secrets, takes payment (ClickPesa yearly for Tanzania, PayPal Subscriptions monthly or yearly for everyone else), and pushes each change to the customer site through the signed contract in spec 0005. Production use of feature 6 waits on it. (from spec 0005)
**Done when:** a customer site's Subscribe button reaches a real ClickPesa or PayPal checkout, a confirmed payment pushes a `paid_until` that lifts the lock within a minute, a PayPal cancel, suspend or expiry pushes the change, and a bad webhook signature changes nothing.
spec [0008](../specs/0008-billing-control-site/index.md) · code in the `rarebooks_control` repo, plus `frappe_books/commands.py`, `frappe_books/subscription/control.py` and the Subscription page in this repo
- [x] Design it (spec): `/architect billing control site` (settle the site registry and secret rotation, ClickPesa checkout links, its webhook checksum header and key, and its dashboard return URL, PayPal plans and webhook verification, how `paid_until` is computed (the paid period starts at trial end when someone pays early), push retries, and where it is hosted)
- [ ] Build it: `/develop billing control site`
  - [x] The thread, one ClickPesa payment end to end against stubs: new repo and CI, the data model and Billing Manager role, signing with golden vectors and signed responses, `register_site` and `books-register-site`, `get_state`, ClickPesa checkout and webhook, lock then fetch then write, one push; this repo's contract update (AC-1, AC-2, AC-3, AC-6, AC-7, AC-8, AC-13, AC-21)
  - [x] PayPal: subscriptions with `start_time` at trial end, verified webhooks, `provider_reference` rule, money checks, refunds, double subscription cancel, the "starts on" note and refusal messages on the customer site, a sandbox run, then the sandbox date fixes: noon Pacific `start_time` and the charge day counted as paid (AC-4, AC-5, AC-9, AC-10, AC-11, AC-21, AC-23)
  - [x] Reliability: versioned push queue with retries and alerts, the return page, reconcile jobs, mismatch and unknown payment alerts, receipts, retention, `being_removed` and `billing_state()` for spec 0007 (AC-5, AC-10, AC-12, AC-13, AC-16, AC-17, AC-18, AC-19)
  - [x] Operator tools and hardening: manual edit and Push now, secret rotation through the runner, two factor sign in, per site rate limits, signature failure alert (AC-14, AC-15, AC-20, AC-22)
  - [ ] Rollout: the control bench group on Frappe Cloud comes from feature 11 (spec 0010); here, Resend, ClickPesa and PayPal live setup and the TZS 1,000 launch check (AC-3, AC-4, AC-19, AC-23)
- [ ] Verify it: `/check verify billing control site`
- [ ] Test it: `/test billing control site`
- [x] Review it (fresh model): `/check review billing control site`
- [ ] Document it: `/document billing control site`

### 11. Hosting on Frappe Cloud · in-progress
Run removal, registration and secret rotation on your Frappe Cloud dedicated server, where there is no root login, host cron or database root password. The control site drives the hourly removal round over signed HTTPS, each site builds its export in a background job and uploads it through a presigned link, and sites are archived and configured through the Frappe Cloud API. (from spec 0010, amends features 7 and 8)
**Done when:** a registered staging site goes from Pending to Active with no secret typed by hand, is taken through day 30 in dry run with its export uploaded and no archive, and a throwaway site is archived in live through the Frappe Cloud API after every gate passes; nothing in this repo or `rarebooks_control` still reads the runner secrets file or host cron.
spec [0010](../specs/0010-frappe-cloud-hosting/index.md) · amended by specs [0011](../specs/0011-archive-call-mark.md) and [0013](../specs/0013-archived-site-proof/index.md) · code in `frappe_books/subscription/remote.py`, `removal.py`, `lock.py`, and the `rarebooks_control` repo (`removal.py`, `registry.py`, `site_calls.py`, `providers/frappe_cloud.py`)
- [x] Design it (spec): `/architect hosting on Frappe Cloud`
- [ ] Build it: `/develop hosting on Frappe Cloud`
  - [x] The thread, one export driven by the control site: signed site endpoints, the export job past the lock, Books Removal Settings, the round with presigned upload and the stuck export rule (AC-1 to AC-5, AC-9, AC-17)
  - [x] The drop through Frappe Cloud: API client, guards, commit then archive, the archived poll, backup wording (AC-6, AC-7, AC-8, AC-13)
  - [x] Registration and rotation through the API: register, retry config, the 5 minute ping, the secret swap (AC-10, AC-11, AC-12, AC-16)
  - [x] Archive mark and config rules (spec 0011): `archive_requested_on` replacing `archive_job`, `config_job` removed, the locked drop poll for every config status, the digest reconciliation, the Retry config and registration fixes (spec 0011 AC-1 to AC-11; 0010 task 14)
  - [x] Archive proof (spec 0013): `site_archived` with the 403 plus released name rule in the poll, the drop start read and the reconcile; domain cleanup started only in `mark_removed` with the `domain_exists` done rule (spec 0013 AC-1 to AC-8)
  - [x] Cleanup and alerts: remove the runner and bench commands, dormant days check, digest lines (AC-14, AC-15, AC-16, AC-17)
  - [ ] Rollout on Frappe Cloud: control bench group, API key, R2, dry run on a staging site, the wrong key check, then one live archive of a throwaway site with a subdomain that reaches Removed by the spec 0013 proof and finishes its domain cleanup (AC-6, AC-7, AC-10, AC-11, AC-13, AC-14; spec 0013 AC-9)
- [ ] Verify it: `/check verify hosting on Frappe Cloud`
- [ ] Test it: `/test hosting on Frappe Cloud`
- [ ] Review it (fresh model): `/check review hosting on Frappe Cloud`
- [ ] Document it: `/document hosting on Frappe Cloud`

### 12. Custom domains on registration · in-progress
When the control site registers a hosted site, it gives the site its own `rarebooks.cc` subdomain (for example `site1.rarebooks.cc`) as its main address, with no manual DNS or Frappe Cloud steps. Extends feature 11 (spec 0010 registration) and the return link host rule in spec 0008 AC-5.
**Done when:** registering a new site creates its DNS record, adds the domain on Frappe Cloud and makes it primary, and switches the control site's `site_url` only once the new address answers with the site's signature; until then the site keeps working on its `.frappe.cloud` address, a failure is shown with a Retry like Retry config, and archiving a site removes its record and domain.
spec [0012](../specs/0012-custom-domains-registration/index.md) · amends specs 0008 (AC-5) and 0010 · amended by spec [0013](../specs/0013-archived-site-proof/index.md) (cleanup) · code in the `rarebooks_control` repo (`registry.py`, `providers/cloudflare.py`, `providers/frappe_cloud.py`, `site_calls.py`, `api.py`, `removal.py`, `removal_mail.py`, the Books Hosted Site form and list, `tests/test_domains.py`)
- [x] Design it (spec): `/architect custom domains on registration` (settle where the subdomain comes from and what happens on a clash, the DNS provider and its token's reach, proxied or DNS only, the background steps and their status, retries and alerts, the `site_url` switch, cleanup at archive, and whether demo-site and demo-us move too)
- [ ] Build it: `/develop custom domains on registration`
  - [ ] The thread, one existing site to its new address against stubs: confirm the Frappe Cloud domain methods live, the Domain fields, the Cloudflare client, Add domain, the five steps under one lock rule, the return host rule (AC-1, AC-2, AC-4 to AC-9, AC-12, AC-13)
  - [x] Registration with a required, prefilled subdomain (AC-1, AC-2, AC-3)
  - [x] Failures, Retry domain and visibility: the 2 hour rule, fail fast cases, one alert, the form headline and digest (AC-6, AC-7, AC-10, AC-12, AC-14)
  - [x] Cleanup at archive: start at the archive request, the sweep before the mode check, the done rules, the 24 hour alert (AC-11)
  - [ ] Rollout: the zone on Cloudflare, the scoped token and config keys, Add domain on demo-site and demo-us, one new registration and one archive (AC-3, AC-4, AC-8, AC-9, AC-11, AC-13)
- [ ] Verify it: `/check verify custom domains on registration`
- [ ] Test it: `/test custom domains on registration`
- [ ] Review it (fresh model): `/check review custom domains on registration`
- [ ] Document it: `/document custom domains on registration`

## Slice 6: Support chat

### 10. Support chat · in-progress · Beta
Add a tawk.to chat widget to every /books screen, so a signed in user can reach support from anywhere, including the Subscription page and the read only lock. When they start a chat, their name, email and organization show up on the visitor in the tawk.to dashboard, so you don't have to ask who they are.
**Done when:** a signed in user on any /books screen can open the chat, and the tawk.to dashboard shows their name, email and organization on that chat; the details come from the server for the signed in user, so a user can't pose as someone else; the widget still loads on a locked site; it doesn't cover key controls on a phone; and the app works normally if tawk.to is blocked or down.
spec [0009](../specs/0009-support-chat/index.md) · code in `frappe_books/support_chat.py` and `frontend/src/utils/supportChat.ts`
- [x] Design it (spec): `/architect support chat` (settle where the widget keys live and who can change them, how the name, email and organization are sent and whether they are signed so a visitor can't fake them, what counts as the organization on this site, the language the widget shows, and what users are told about the data going to tawk.to)
- [ ] Build it: `/develop support chat`
  - [x] Thin thread: the signed `support_chat` boot block from the bench config keys, and a "Chat with support" item in the app menu that loads tawk.to on first open with the bubble hidden (AC-1, AC-2, AC-3, AC-4, AC-10)
  - [x] Support details and entry points: company, site, roles, version, live phase and screen path, plus buttons on the locked banner and the Subscription page (AC-5, AC-6, AC-7)
  - [x] Failure and sign out: the load timeout toast with the support email, late load guard, `Tawk_API.logout` at sign out and the expired session guard (AC-3, AC-8, AC-9, AC-11)
  - [ ] Tests and rollout: Playwright with a stub tawk.to, rollout notes, Secure Mode on, the privacy policy naming tawk.to, and a manual check with the real widget on a hosted site (AC-1, AC-3 to AC-10)
- [ ] Verify it: `/check verify support chat`
- [ ] Test it: `/test support chat`

## Slice 7: Self serve onboarding

### 13. Self serve onboarding · in-progress
A visitor on the marketing site (the `rarebooks-site` repo) signs up, picks a subdomain, and gets their own hosted Books site at `<subdomain>.rarebooks.cc` with a trial running, with no operator step. The marketing site hands the request to the control site, which creates the site on Frappe Cloud, registers it (feature 11), sets up its subdomain (feature 12) and starts the trial (feature 6). Spans `rarebooks-site`, `rarebooks_control` and this repo. Promoted from Deferred (spec 0008).
**Done when:** a new visitor goes from the marketing site's sign up to signed in on their own `<subdomain>.rarebooks.cc` site with a trial running, with no manual step; the subdomain rules and clash checks of spec 0012 apply before anything is created; they see where their site is while it is being built, and get an email once it is ready; a failed or stuck build alerts you once and never leaves a half made site billed or unarchived; one person can't create sites without limit; and the current license key trial on the marketing site either keeps working or is retired on purpose.
spec [0014](../specs/0014-self-serve-onboarding/index.md) · amends specs 0010, 0012 and 0013 · code in `rarebooks-site` (`src/pages/api/onboarding/`, `src/pages/dashboard/`), the `rarebooks_control` repo (`onboarding.py`, `pool.py`, `registry.py`, `removal.py`, `providers/frappe_cloud.py`, Books Signup, Books Onboarding Settings) and `frappe_books/subscription/onboarding.py`
- [x] Design it (spec): `/architect self serve onboarding` (settle how the marketing site talks to the control site and how that call is signed, how a new site is created on Frappe Cloud and Books installed on it, how the first Books user is made and signed in the first time, what the visitor sees while the site is built and if it fails, limits against abuse, and what happens to the license key trial)
- [ ] Build it: `/develop self serve onboarding`
  - [x] The thread, one sign up claiming one hand made pool site: confirm `press.api.site.new` live, the schema, `claim_site` and `owner_link` on Books, the signed marketing calls, the claim and owner steps, Ready in the Primary step, the Worker form, status page, open link and Ready email (AC-1 to AC-6, AC-8 to AC-14, AC-21 to AC-24)
  - [x] The pool builds itself: skip rules, the committed Building row, `new_site`, the top up under the settings lock, the poll into config and ping (AC-11, AC-15, AC-20)
  - [x] Failures and limits: daily cap and Queued alert, owner tries, the 2 hour rule, Discard cases with the twice checked login guard and label release, build failure pause, stale pool sites, Retry (AC-10, AC-13, AC-16 to AC-19)
  - [x] Retire the desktop trial: export and drop `trials`, remove the license routes, pages and Keymint (AC-7)
  - [x] Discard over a trial case: no trial case for a Claimed site before Ready, a Discard cancels one that isn't under way, Retry on any Removed case, the sweep repairs a missing Discard (AC-17 to AC-20)
  - [ ] Rollout: settings and Worker secrets, staging with `discard_mode` dry_run, one sign up end to end, one forced failure, then live with pool size 2 (AC-1 to AC-24)
- [ ] Verify it: `/check verify self serve onboarding`
- [ ] Test it: `/test self serve onboarding`
- [ ] Review it (fresh model): `/check review self serve onboarding`
- [ ] Document it: `/document self serve onboarding`

### 23. Welcome page after sign up · in-progress
Rename `/dashboard` to `/welcome`: a reception page while a new site is being created, which sends a signed in user whose site is ready straight to their site (from spec 0022).
**Done when:** a new user waits on `/welcome` while their site is created; a signed in user whose site is ready who opens `/welcome` lands on their site; and old `/dashboard` links still work.
spec [0023](../specs/0023-welcome-page-after-sign-up/index.md) · amends spec 0014 · code in `rarebooks-site` (`src/middleware.ts`, `src/pages/welcome/`, `src/layouts/WelcomeLayout.astro`, `src/components/onboarding/`, `src/lib/onboarding/`) and the `rarebooks_control` repo (`onboarding.py` `_summary`)
- [x] Design it (spec): `/architect welcome page after sign up` (settle the route change and redirects, what the page shows while the site is created, and how it fits spec 0014's sign up flow)
- [ ] Build it: `/develop welcome page after sign up`
  - [x] The thread: shared reads, `/welcome` and `/welcome/open` with the Ready redirect, prefetch guard and retry fallback, the 302 legacy map, Clerk redirect props, load speed test updates (AC-1 to AC-4, AC-6, AC-9)
  - [x] Control site address while building, then the reception shell and the waiting, failed and Ready cards (AC-3 to AC-8, AC-11)
  - [x] Links, copy, docs page and the no `/dashboard` guard, then remove the old shell (AC-10, AC-12)
  - [ ] Staging run, then the switch to 301 after one week live (AC-1 to AC-12)
- [ ] Verify it: `/check verify welcome page after sign up`
- [ ] Test it: `/test welcome page after sign up`
- [ ] Review it (fresh model): `/check review welcome page after sign up`
- [ ] Document it: `/document welcome page after sign up`

## Slice 8: Documentation links

### 14. Documentation links to the RareBooks docs · done · Beta
The sidebar's Documentation item, the search bar's docs link and the Get started cards open the matching page on the RareBooks docs site (`rarebooks.cc`, the `rarebooks-site` repo) instead of `docs.frappe.io`. Each screen still opens its own section, as `docsPathMap` does today.
**Done when:** no link in the /books app points to `docs.frappe.io`; opening Documentation from a form, list, report or settings screen lands on that screen's page on the RareBooks docs site; a screen with no matching page (for example Sales Quote, GST reports or Expenses) opens a sensible fallback page, never a 404; and the docs base address lives in one place.
spec: [0015](../specs/0015-documentation-links/index.md)
code in `frontend/src/utils/docs.ts`, tests in `frontend/tests/docs-links.test.mjs`
- [x] Design it (spec): `/architect documentation links` (settle where the docs base address lives, the map from each screen to its RareBooks docs page, and the fallback for screens with no page yet)
- [x] Build it: `/develop documentation links`
  - [x] Thin thread: `docs.ts` (base address, map, `docsUrl`, `openDocs`) and the sidebar Documentation item and F1 on it (AC-2, AC-3)
  - [x] Guard tests: `docs_pages.json`, the 404 guard, the sibling drift check and the `docs.frappe.io` scan (AC-1, AC-8)
  - [x] Fallbacks, the search bar link and the Get started links (AC-3 to AC-6)
  - [x] Settings tab following (page and dialog), POS and Lead (AC-7)
- [x] Verify it: `/check verify documentation links`
- [x] Test it: `/test documentation links`

## Slice 9: Release a sign up

### 15. Release a sign up · in-progress
A Billing Manager can release a person's Ready or Failed sign up, with a reason, so the same email and Clerk account can sign up for another site. The old site keeps running untouched, and the marketing site drops its stale copy of the request. Amends spec 0014's one sign up per email, ever. Spans the `rarebooks_control` and `rarebooks-site` repos. from spec 0014
**Done when:** a released person signs up again from `/dashboard/start` with no hand made database edit; every release keeps who, when and why; the old site still gets its trial and removal cases; and a sign up still being set up can't be released.
spec [0016](../specs/0016-release-sign-up/index.md) · amends spec 0014 · code in `rarebooks-site` (`src/pages/api/onboarding/`, `src/lib/onboarding/signups.ts`) and the `rarebooks_control` repo (`onboarding.py`, `removal.py`, Books Signup)
- [x] Design it (spec): `/architect release sign up`
- [ ] Build it: `/develop release sign up`
  - [x] Worker heal: drop a D1 row only on a signed 404 for its request, and check it before reuse on the start form (AC-8 to AC-10)
  - [x] Control site: the Released status and fields, `release_signup` with its refusals, `fail_signup` and `awaits_signup` reading Released (AC-2 to AC-7)
  - [ ] Desk button and dialog, then a release and sign up again on staging (AC-1 to AC-10) · desk built and checked locally; the staging run is still to do
- [ ] Verify it: `/check verify release sign up`
- [ ] Test it: `/test release sign up`
- [ ] Review it (fresh model): `/check review release sign up`
- [ ] Document it: `/document release sign up`

## Slice 10: Marketing site redesign

A fresh look for the public pages of `rarebooks-site`, with the feel of Wave (waveapps.com): bright, friendly and roomy, rounded buttons, real product screenshots and alternating feature rows. It keeps the RareBooks brand, logo and copy and does not copy Wave's colors, art or words. Docs, the blog and `/dashboard` keep their current look this pass. Every page keeps its URL, title, meta and canonical link, stays fast on mobile, and meets WCAG 2.2 AA.

### 16. Marketing design system · in-progress · Beta
The shared look every redesigned page builds on: color tokens, type scale, spacing, buttons, section and card patterns, and a screenshot frame, in the style direction above. Settle how it lives beside the shadcn tokens `/dashboard` uses, so the dashboard look doesn't change.
**Done when:** the tokens and base components are in one place and documented; text and buttons pass WCAG 2.2 AA contrast with visible focus; fonts stay light enough to keep mobile Core Web Vitals good; and `/dashboard` and the docs look the same as before.
spec [0017](../specs/0017-marketing-design-system/index.md) · code in `rarebooks-site` (`src/styles/marketing.css`, `src/components/marketing/`, `src/pages/design-system.astro`, `src/layouts/Layout.astro`, `tests/marketing/`)
- [x] Design it (spec): `/architect marketing design system` (study Wave's look on a machine that can reach it, then settle the palette, type, components and where the tokens live)
- [ ] Build it: `/develop marketing design system`
  - [x] The thread: before screenshots, Fraunces, `marketing.css` on `global.css` with the color tokens and band rules, the Layout switch, `MkSection`, `MkHeading`, `MkButton`, the preview page and the contrast test (AC-1, AC-3, AC-5, AC-8)
  - [x] Full tokens, focus rings, reduced motion, fallback faces and preload, with a local Lighthouse pass (AC-1, AC-6, AC-7, AC-11)
  - [x] Content and screenshot components: highlight, card, badge, check list, FAQ, the resize script with its manifest, screenshot frame and feature row (AC-4, AC-6, AC-7, AC-8)
  - [ ] README, then the before and after checks and the deployed Lighthouse, axe and keyboard pass (AC-2, AC-3, AC-9, AC-10)
- [ ] Verify it: `/check verify marketing design system`
- [ ] Test it: `/test marketing design system`

### 17. Marketing nav and footer · in-progress · Beta
A new header and footer for every marketing page: product and resources links, Sign in, and a clear Start free trial button, working well on a phone.
**Done when:** the nav is sticky and works with keyboard and screen reader (menus open, close and trap focus correctly); on a phone it becomes a menu that opens and closes cleanly; Sign in and Start free trial reach the right Clerk and `/dashboard/start` routes; the footer lists the product, compare, docs and legal links.
spec [0018](../specs/0018-marketing-nav-footer/index.md) · code in `rarebooks-site` (`src/components/marketing/MkNav.astro`, `MkFooter.astro`, `MkLogo.astro`, `MkSocialIcon.astro`, `src/constants/navigation.ts`, `src/lib/marketing/navigation.ts`, `src/layouts/LegalLayout.astro`, `src/pages/privacy.astro`, `src/pages/terms.astro`, `tests/marketing/navigation.test.ts`)
- [x] Design it (spec): `/architect marketing nav and footer` (settle a simple nav or a dropdown menu, and the link set)
- [ ] Build it: `/develop marketing nav and footer`
  - [x] The thread: baseline numbers, the link list, logo, sticky header with the server side signed in buttons and the skip link, on the homepage (AC-2, AC-3, AC-4, AC-6, AC-8, AC-12)
  - [x] Phone menu and footer: the dialog with its close rules and scroll lock, then the four column footer with social icons (AC-5, AC-8, AC-9, AC-12)
  - [x] Spread: every marketing page and the 404, the Compare marker, old padding and the old Navbar and Footer removed (AC-1, AC-2, AC-6, AC-7)
  - [ ] Legal pages: drafted `/privacy` and `/terms` behind the approval flag, then the README, axe, keyboard and Lighthouse checks (AC-10, AC-11, AC-13)
  - [ ] Your approval: the legal name and address, the wording review, then `approved: true` (AC-10)
- [ ] Verify it: `/check verify marketing nav and footer`
- [ ] Test it: `/test marketing nav and footer`

### 18. Marketing homepage · in-progress · Beta
A homepage in the new style: a hero with a real /books screenshot and one strong call to action, a trust row, alternating feature rows with screenshots, the free trial promise, a pricing teaser and a closing call to action.
**Done when:** the homepage renders in the new style on desktop and phone; every feature row uses a real product screenshot sized for speed; title, meta, canonical and social card are unchanged or better; mobile Largest Contentful Paint stays good; and the contact modal and sign up buttons still work.
spec [0019](../specs/0019-marketing-homepage/index.md) · code in `rarebooks-site` (`src/pages/index.astro`, `src/components/marketing/home/`, `src/constants/home.ts`, `scripts/home-screenshots.mjs`, `public/og/home.jpg`) and this repo (`frappe_books/demo/shop.py`)
- [x] Design it (spec): `/architect marketing homepage` (settle the section order, the copy each section needs, and which screenshots to take)
- [ ] Build it: `/develop marketing homepage`
  - [ ] The thread: the TZS demo shop seed, the capture script with the dashboard shot, the new trial numbers and the new hero, deployed (AC-3, AC-4, AC-5, AC-15, AC-16)
  - [x] Every shot in both currencies, the social image and the new title and description (AC-8, AC-13, AC-15, AC-16)
  - [x] The trust row, feature rows, trial promise, pricing teaser and FAQ, with the signed in swap (AC-1, AC-7 to AC-12)
  - [x] The demo dialog, the closing call to action and removing the old components (AC-1, AC-2, AC-6, AC-11)
  - [ ] Checks: every claim shown on the demo shop, then Lighthouse, axe and the image budget (AC-14, AC-17)
- [ ] Verify it: `/check verify marketing homepage`
- [ ] Test it: `/test marketing homepage`

### 19. Pricing page · in-progress · Beta
Pricing in the new style, with the local (TZS) and international (USD) prices still picked from the visitor's country and the setup offers kept.
**Done when:** plans show the real prices from `src/constants/pricing.ts` in the right currency for the visitor; each plan's button starts the sign up; the comparison of what each plan includes reads well on a phone; and the existing `/#pricing` link still lands on pricing.
spec [0020](../specs/0020-pricing-page/index.md) · code in `rarebooks-site` (`src/pages/pricing.astro`, `src/components/marketing/pricing/`, `src/constants/pricingPage.ts`, `src/constants/pricing.ts`, `src/lib/marketing/pricing.ts`, `src/layouts/Layout.astro`, `src/constants/navigation.ts`, `tests/marketing/pricing.test.ts`)
- [x] Design it (spec): `/architect pricing page` (settle whether pricing stays a homepage section or gets its own `/pricing` page, and the plan table shape)
- [ ] Build it: `/develop pricing page`
  - [ ] The thread: `/pricing` with the plan cards in both currencies, the signed in swap, the cache header, the nav and footer links and the teaser's See full pricing link, deployed (AC-1, AC-3 to AC-7, AC-14)
  - [x] The setup offers, the everything included list, the FAQ and the closing call to action (AC-1, AC-2, AC-8 to AC-10)
  - [x] Search and tests: title, description, canonical, social card, the `jsonLd` Layout prop, and the node tests (AC-12, AC-13, AC-14, AC-17)
  - [ ] Checks: every claim on the demo shop or the control site, the phone pass, the Schema.org validator, then Lighthouse, axe and the keyboard (AC-11, AC-13, AC-15, AC-16)
- [ ] Verify it: `/check verify pricing page`
- [ ] Test it: `/test pricing page`

### 20. Compare and alternatives pages · in-progress · Beta
Restyle `CompareLayout` and `AlternativesLayout` and their index pages with the new design system, so all eighteen comparison pages match without editing each one.
**Done when:** every `/compare/*` and `/alternatives/*` page renders in the new style; each keeps its URL, title, meta, canonical and any structured data; and the comparison tables read well on a phone.
spec [0021](../specs/0021-compare-alternatives-pages/index.md) · code in `rarebooks-site` (`src/data/competitors.ts`, `src/data/retiredCompetitors.ts`, `src/pages/compare/`, `src/pages/alternatives/`, `src/layouts/CompareLayout.astro`, `src/layouts/AlternativesLayout.astro`, `src/components/marketing/home/HomeCta.astro`, `src/lib/marketing/breadcrumb.ts`, `src/lib/marketing/escapeHtml.ts`, `astro.config.mjs`, `tests/marketing/`)
- [x] Design it (spec): `/architect compare and alternatives pages` (phone table, structured data, bands and highlights, copy, and the competitor list refresh)
- [ ] Build it: `/develop compare and alternatives pages`
  - [x] The thread: Xero checked and written with sources, the new data shape and its tests, both `[slug]` routes and the rebuilt layouts with the phone table, signed in swap, cache header, head and breadcrumb, deployed beside the legacy pages (AC-1 to AC-13, AC-17)
  - [x] The list: all 21 products checked against the keep rule, the retired map and successors settled, borderline cases decided by you (AC-1, AC-10)
  - [x] The content: every kept and added entry researched and written with sources, RareBooks claims checked on the demo shop, your copy review (AC-3 to AC-7, AC-15)
  - [x] The switch, one commit: route 301s, the `/blog/*` redirects, the old files removed and the alphabetical index pages (AC-2, AC-7, AC-10, AC-14, AC-17)
  - [ ] Checks: phone pass, axe, Lighthouse, keyboard and the Schema.org validator on the deployed pages (AC-8, AC-9, AC-16)
- [ ] Verify it: `/check verify compare and alternatives pages`
- [ ] Test it: `/test compare and alternatives pages`

### 21. Sign up conversion tracking · needs a decision · Beta
Track clicks on every Start free trial and sign up button so you can compare conversion before and after the redesign.
**Done when:** each sign up call to action sends one named event with the page and button location; the events show in your analytics; tracking is in place on the current site before the new pages ship, so there is a baseline; and no tracking runs before any consent the privacy policy needs.
- [ ] Design it (spec): `/architect sign up conversion tracking` (settle the event names and how they reach the existing Google Tag Manager, and whether consent is needed)

### 22. Marketing site load speed · in-progress
Make every marketing page fast on a phone by loading only what first paint needs: the chat waits for the visitor's first touch, Contact us opens the chat instead of a form, Google Tag Manager gives way to a light PostHog setup, and Turnstile leaves pages that don't use it (from spec 0021, whose Checks are blocked on it).
**Done when:** every marketing page on `Layout.astro` shows LCP ≤ 2.5 s, TBT ≤ 200 ms and CLS ≤ 0.1 on the median of 3 Lighthouse mobile runs; Contact us opens the chat with an email fallback; pageviews and the sign up and contact clicks reach PostHog through `/ingest`; and a test fails if an eager script comes back.
spec [0022](../specs/0022-marketing-site-load-speed/index.md) · code in `rarebooks-site` (`src/layouts/Layout.astro`, `src/components/TawkWidget.astro`, `src/pages/ingest/`, `src/middleware.ts`, `src/pages/privacy.astro`, `tests/marketing/`)
- [x] Design it (spec): `/architect marketing site load speed`
- [ ] Build it: `/develop marketing site load speed`
  - [ ] Baseline and the thread: Lighthouse before numbers, then the chat on first interaction, deployed and measured (AC-1, AC-2, AC-12)
  - [x] Contact us opens the chat, with the form, its API route and email template removed (AC-3, AC-4, AC-12)
  - [ ] GTM out, PostHog in: the key, the snippet after load, the `/ingest` proxy, the middleware skip and the two events (AC-5 to AC-9, AC-12)
  - [ ] Turnstile out of Layout, the privacy page, then the full Lighthouse, axe and keyboard pass and the Clerk checkpoint (AC-1, AC-10, AC-11, AC-13, AC-14)
- [ ] Verify it: `/check verify marketing site load speed`
- [ ] Test it: `/test marketing site load speed`
- [ ] Review it (fresh model): `/check review marketing site load speed`
- [ ] Document it: `/document marketing site load speed`

## Slice 11: Dashboard greeting

### 24. Dashboard greeting · done · Beta
Greet each signed in user by name at the top of the dashboard, above the paid and unpaid invoice cards: Good morning, Good afternoon or Good evening, by the time of day.
**Done when:** the dashboard shows "Good morning, <first name>" before 12:00, "Good afternoon, <first name>" from 12:00 to 17:00 and "Good evening, <first name>" from 17:00, on the user's own device clock; the name comes from the signed in Frappe user (first name, else full name, else the greeting alone), so each user sees their own; the text is translated; and it fits on a phone.
code in `frontend/src/utils/greeting.ts`, `frontend/src/pages/Dashboard/DashboardGreeting.vue` and `frontend/src/pages/Dashboard/Dashboard.vue`
- [x] Build it: `/develop dashboard greeting`

## Slice 12: Docs and blog restyle

### 25. Docs and blog restyle · in-progress · Beta
Give the Starlight docs at `rarebooks.cc` and the blog the marketing look from feature 16 (colors, type, buttons), with a header and footer that feel like the marketing nav and footer (feature 17), so moving between the marketing pages and the docs feels like one site. The blog plugin (`starlight-blog`) is installed but switched off today, with no posts, so this also settles whether the blog comes back. Promoted from Deferred; `/dashboard` stays deferred.
**Done when:** every docs page and the blog (if it returns) use the marketing tokens and fonts, in light and dark; the docs search, sidebar, table of contents and pagination still work on a phone and by keyboard; text, links and code blocks pass WCAG 2.2 AA contrast; every docs URL, title and canonical link is unchanged; docs pages stay fast on mobile; and `/dashboard` looks the same as before.
spec: [0024](../specs/0024-docs-blog-restyle/index.md) · code in `rarebooks-site` (`src/styles/mk-tokens.css`, `src/styles/docs.css`, `src/components/docs/`, `astro.config.mjs`, `tests/docs/`)
- [x] Design it (spec): `/architect docs and blog restyle` (settle how the marketing tokens reach Starlight beside `global.css`, whether the docs use the marketing nav and footer or a restyled Starlight header, dark mode, and whether the blog is turned back on)
- [x] Build it: `/develop docs and blog restyle`
  - [x] Snapshot and thin thread: head snapshot, `mk-tokens.css` and `mk-fonts.css`, `docs.css` as the only customCss, the header with logo and search (AC-1, AC-2, AC-10)
  - [x] Look: dark palette and contrast test, full header and phone menu, fonts and preload (AC-3, AC-6, AC-7)
  - [x] Reading parts: Starlight sidebar back, table of contents, search, pagination, footer strip, code blocks (AC-4, AC-5, AC-8, AC-14)
  - [x] Clean up and guards: blog removed, no scripts and head tests, README (AC-9, AC-10, AC-11, AC-15)
- [ ] Verify it: `/check verify docs and blog restyle` (deployed Lighthouse and axe, before and after screenshots; AC-12, AC-13)
- [ ] Test it: `/test docs and blog restyle`

## Slice 13: Bulk import from the control site

### 26. Bulk import from the control site · in-progress
A spreadsheet style grid on the control site where you paste or type rows into the columns of any document type the site's Import Wizard imports (Sales and Purchase Invoices, Payments, Expenses, Parties, Items, Journal Entries, Taxes, Accounts, Addresses, Number Series, plus the stock types when inventory is on). The control site checks every cell is in the right format first, then you pick one hosted site and the rows are imported into that site only. Billing Manager only; builds on the signed site calls of features 8 and 11.
**Done when:** a Billing Manager can fill the grid for each importable document type, sees every wrong cell marked with its reason before anything is sent, picks one Active hosted site and gets the rows imported there through the site's own controller rules (no other site touched), sees per row success or failure from the site, and a user without Billing Manager, or a call without a valid signature, imports nothing.
spec [0025](../specs/0025-bulk-import-control-site/index.md) · code in `frappe_books/subscription/bulk_import.py` and the `rarebooks_control` repo (`bulk_import.py`, the Books Bulk Import DocType, `public/js/vendor/jspreadsheet/`)
- [x] Design it (spec): `/architect bulk import from the control site` (settle where the column list and format rules come from (read from the picked site, or kept on the control site), how rows reach the site (a new signed endpoint into Frappe's Data Import, or something else), all or nothing versus keep what saved like the wizard, size limits and background jobs, drafts versus submit, which site states can be picked (locked, being removed), and the audit trail of who imported what where)
- [ ] Build it: `/develop bulk import from the control site`
  - [x] Site read side: importable types, columns from meta, the CSV builder, `import_columns` with the lock and type checks, drift tests (AC-3, AC-11, AC-13, AC-15, AC-17)
  - [x] The thread, one Books Item import end to end: the Books Bulk Import DocType and grid, `start_import` and `import_report`, `send` with confirmed attempts, `refresh` and the sweep (AC-1, AC-2, AC-4, AC-7, AC-8, AC-9, AC-14, AC-16)
  - [x] The dry run: structural checks and caps, `preview_import` writing nothing, warnings on the grid, Checked gating Import (AC-5, AC-6, AC-12)
  - [x] Every type, child tables and submit, the shared number rule in the site and the wizard, golden CSV cases in Python and node (AC-3, AC-7, AC-15, AC-17)
  - [x] Retry, refusals, stall rule, Reload columns, paste and CSV load, then retention and removal clearing (AC-4, AC-10, AC-11, AC-14)
  - [x] The eligibility amend: only a live removal under way blocks a site, a Released sign up counts, the picker searches subdomain and company (AC-2, build plan step 8)
  - [x] The review fix: `import_report` sends the logs so far, a stall keeps saved rows, late writes never undo a send (AC-10, AC-11)
  - [ ] The cross check amend: the stall ends by the count rule, `send` re-checks its late writes and waits for a running previous attempt, one ops alert after 24 hours unreachable (AC-9, AC-10, AC-11, build plan step 9)
- [ ] Verify it: `/check verify bulk import from the control site`
- [ ] Test it: `/test bulk import from the control site`
- [x] Review it (fresh model): `/check review bulk import from the control site`
- [ ] Document it: `/document bulk import from the control site`

## Slice 14: Push notifications

### 27. Push notifications · done
Push notifications on phones and computers for three events: a payment received, an item reaching its reorder level, and the subscription nearing or reaching its end. Each user turns them on per device from the app menu; Books Managers receive them; a shop switches whole events off in Settings. Sent straight to Firebase Cloud Messaging with one Firebase project for every hosted site; off on any site without the Firebase keys.
**Done when:** a Manager who turned notifications on gets a push for a customer payment (one per POS sale), for an item crossing its reorder level (once until restocked), and for the trial ending, renewal due, grace and read only phases, in their own language, and tapping it opens the right /books screen; a user can turn it off per device and sign out stops it on that browser; a failed send never blocks a submit; and the service account key never leaves the server.
spec: [0026](../specs/0026-push-notifications/index.md)
code in `frappe_books/notifications/`, `frontend/src/utils/pushNotifications.ts` and `frappe_books/pwa/service_worker.js`
- [x] Design it (spec): `/architect push notifications`
- [x] Build it: `/develop push notifications`
  - [x] The thread, a payment push end to end: `fcm.py`, Books Push Device and the register calls, the boot block, Books Notification Settings and its Settings tab, `notify` and `send_job`, the payment and POS sale hooks (AC-1, AC-3, AC-5, AC-8, AC-9, AC-10, AC-12)
  - [x] The device side: the `firebase` module, the app menu entry, start up re register, sign out, and the service worker `push` and `notificationclick` handlers (AC-2, AC-3, AC-4, AC-11, AC-13)
  - [x] Low stock: the Books Item fields and the locked check after stock posting and on item save (AC-6)
  - [x] Subscription and cleanup: the hourly phase job, the locked site case, stale device removal, and the Playwright pass (AC-7, AC-13, AC-14)
  - [x] The verify amend: the trial push names the lock date (`lock_starts_on`) with the new text, and skips a site whose PayPal subscription is set to start after the trial (AC-7, build plan step 11)
  - [x] The daily low stock summary: the 08:00 hourly job, its own switch and the patch, one push for all low items (AC-8, AC-15, build plan step 12)
- [x] Verify it: `/check verify push notifications` (real iPhone step still to try)
- [x] Test it: `/test push notifications`
- [x] Review it (fresh model): `/check review push notifications`
- [x] Document it: `/document push notifications`

## Slice 15: Product analytics

### 28. Product analytics with PostHog · in-progress
PostHog in the /books app and the control site, joined to the marketing site's PostHog (spec 0022). /books sends pageviews by route template, generic doc events and frontend errors under a keyed hash id; the control site sends the lifecycle (sign up, trial, checkout, payment, lapse, removal) from Python after commit. No email, person's name, record name or shop amount leaves a site; shops can opt out; self hosted installs send nothing.
**Done when:** a shop user's screens, doc events and errors reach the PostHog EU project with no record names; each lifecycle moment on the control site sends its event once and never touches billing when PostHog is down; a marketing sign up click joins that shop's lifecycle; a Books Manager can turn it off; and the privacy page says what is sent.
spec: [0027](../specs/0027-product-analytics-posthog/index.md) · code in `frappe_books/analytics.py`, `frontend/src/utils/analytics.ts`, `rarebooks_control` (`providers/posthog.py`, `analytics.py`) and `rarebooks-site` (`src/pages/api/onboarding/signup.ts`, `src/pages/privacy.astro`)
- [x] Design it (spec): `/architect product analytics with PostHog`
- [ ] Build it: `/develop product analytics with PostHog`
  - [x] The /books thread: boot block with the hash id, lazy `posthog-js`, route template pageviews and `before_send` (AC-1 to AC-6, AC-19)
  - [x] /books thickened: the opt out field, doc and POS, import and print events with the early queue, errors and silent failure (AC-7 to AC-11)
  - [x] Control site: `providers/posthog.py`, `queue_event` after commit, every lifecycle event and the daily date job (AC-12 to AC-16)
  - [x] Funnel and rollout: the Books Signup field, the Worker cookie read, the privacy line and the config keys (AC-17 to AC-19)
- [ ] Verify it: `/check verify product analytics with PostHog`
- [x] Test it: `/test product analytics with PostHog`
- [x] Review it (fresh model): `/check review product analytics with PostHog`
- [ ] Document it: `/document product analytics with PostHog`

### 37. Campaign attribution funnel · done
Carry the campaign tags of a visitor's first tagged visit (the flyer QR codes first) from rarebooks.cc through sign up to the shop: a server set cookie, the tags stored once on Books Signup, sent on `site_requested` and as `acquisition_*` properties of the `site` group, and a PostHog dashboard from scan to sign up and from sign up to first sale and first payment. Amends spec 0027; no change in /books.
**Done when:** a tagged scan followed by a sign up shows its tags on the Books Signup in the desk, on `site_requested` and on the site group; the "Campaign funnel" dashboard counts scans, sign ups, first sales and first payments by flyer, side and area; and nothing about attribution can fail a sign up.
spec: [0037](../specs/0037-flyer-attribution-funnel/index.md) · code in `rarebooks-site` on `site-revamp` (`src/middleware.ts`, `src/lib/attribution.ts`, `src/pages/api/onboarding/signup.ts`, `src/pages/privacy.astro`) and `rarebooks_control` (`attribution.py`, `onboarding.py`, `analytics.py`, Books Signup)
- [x] Design it (spec): `/architect campaign attribution funnel`
- [x] Build it: `/develop campaign attribution funnel` (accepted with the Lighthouse TBT miss moved to feature 22)
  - [x] Control site thread: the cleaning rule and shared fixture, the six Books Signup fields, `request_site` storing the tags once (AC-3, AC-5, AC-8)
  - [x] Marketing thread: the middleware cookie, `signup.ts` with the signed `attribution` (no retry), landing coverage and the `www` redirect (AC-1 to AC-4, AC-13). Deployed and checked live 2026-12-12 (cookie, landing paths, `www` 301); Cloudflare's Google tag gateway turned off; still owed: TBT 221 to 264 ms against the 200 ms spec 0022 budget (PostHog and Clerk now the top scripts)
  - [x] Events and words: tags on `site_requested`, `acquisition_*` on every site event (a `site_key` breakdown, no group analytics), the privacy line, the spec 0027 exception and the anonymization note (AC-6 to AC-10)
  - [x] Staging proof and the "Campaign funnel" dashboard (AC-11, AC-12). Dashboard built (PostHog 1205373); a real phone scan and sign up on production proved the whole path on one PostHog person (2026-12-12)
- [x] Verify it: `/check verify campaign attribution funnel` (12 of 13 ACs live; AC-13's control site half owed to `/test`)
- [x] Test it: `/test campaign attribution funnel` (AC-13 control half added; the two PostHog dashboard queries stay manual)
- [x] Review it (fresh model): `/check review campaign attribution funnel`
- [x] Document it: `/document campaign attribution funnel`

## Slice 16: Multi location shops

Two shop locations, each with its own counter, stock, cash and shift, and a P&L you can view per location or for all locations together. The balance sheet stays combined for the whole site (no balance sheet per location). Stock per location already works.

### 29. Per user POS profiles · done
Each POS user works under their own POS profile, so two cashiers can sell from two locations at the same time. Each profile has its own counter cash account and its own shifts, and every POS invoice records the profile and location it was sold from. Today the profile, cash account and open shift are one shared value on Books Pos Settings.
**Done when:** two users with profiles for different locations sell at the same time, each sale takes stock from its own profile's location; each profile opens, counts and closes its own shift against its own cash account; a POS invoice shows the profile and location it came from; a cashier cannot pick a profile they are not allowed to use (checked on the server); and a site with one profile works as it does today.
spec [0028](../specs/0028-per-user-pos-profiles/index.md)
code in `frappe_books/commerce/pos_profiles.py` and `frontend/src/utils/posProfiles.ts`
- [x] Design it (spec): `/architect per user POS profiles`
- [x] Build it: `/develop per user POS profiles`
  - [x] Thin thread: users table, shifts and the counter lock per profile, invoices linked to their shift, payment accounts (AC-1, AC-2, AC-4 to AC-8, AC-13)
  - [x] The profile drives the sale: location, customer, pricing, print, stock check, returns, amends and held drafts (AC-8 to AC-11)
  - [x] Picker, header and profile form, shift list column, frozen location and cash account, translations, Playwright on desktop and phone (AC-3, AC-12, AC-15, AC-16)
  - [x] Upgrade patch, the turn POS off guard and the rollback check (AC-14, AC-15)
- [x] Verify it: `/check verify per user POS profiles`
- [x] Test it: `/test per user POS profiles`
- [x] Review it (fresh model): `/check review per user POS profiles`
- [x] Document it: `/document per user POS profiles`

### 30. Location tracking for income and expenses · done
Income and expense postings carry the location they belong to, so P&L and the sales and purchase reports can show one location or all locations together. Assets, liabilities and equity are not split, so the balance sheet stays combined. Builds on feature 29, which gives POS invoices their location.
**Done when:** every income and expense ledger entry from invoices, expenses, journal entries and the POS shift close records a location; P&L, the sales and purchase lists and their reports filter by one location, with "All locations" giving today's combined totals; the balance sheet is unchanged; existing entries are given a location by a patch or show as "No location"; and a user only sees locations they are allowed to.
spec [0029](../specs/0029-location-tracking-income-expenses/index.md)
code in `frappe_books/accounting/locations.py` and `frontend/src/utils/locations.ts`
- [x] Design it (spec): `/architect location tracking for income and expenses`
- [x] Build it: `/develop location tracking for income and expenses`
  - [x] Thin thread: the tracking switch, the ledger `location` column and posting, expenses with their default chain, the P&L filter (AC-1 to AC-3, AC-10, AC-11, AC-13)
  - [x] Invoices, returns, the automatic transfer and stock postings split per location; journals per row, the POS cash journal and payments; the General Ledger filter (AC-3 to AC-9, AC-12, AC-13)
  - [x] Access: the Users table on Books Location synced to User Permissions, the permission hooks, and the Balance Sheet, Trial Balance and balances guard (AC-15 to AC-17)
  - [x] Dashboard location picker, then the backfill when tracking is turned on, translations and Playwright on desktop and phone (AC-1, AC-14, AC-18 to AC-21)
- [x] Verify it: `/check verify location tracking for income and expenses`
- [x] Test it: `/test location tracking for income and expenses`
- [x] Review it (fresh model): `/check review location tracking for income and expenses`
- [x] Document it: `/document location tracking for income and expenses`

## Slice 17: Price List import

### 31. Bulk upload of Price Lists · done
Let you load many Price Lists, each with its item rates, from a spreadsheet: in the site's Import Wizard, and in the control site's bulk import grid (feature 26), which picks the type up from the site's importable list.
**Done when:** a user with the right role sees Price List in the Import Wizard and imports price lists with their item, unit and rate rows through the controller's rules; a Billing Manager can pick Price List in the control site grid, sees wrong cells marked before sending, and gets the rows imported into the one picked site; a user without import rights on Price List, or an unsigned call, imports nothing.
spec [0030](../specs/0030-price-list-import/index.md) · code in `frappe_books/subscription/bulk_import.py`, `frontend/src/importer.ts`, the Books Price List DocType, and `bulk_import.py` in the `rarebooks_control` repo
- [x] Design it (spec): `/architect bulk upload of price lists` (settle who may import Price Lists (Books Price List has no import permission today), what happens when a price list name already exists (Update existing is deferred in spec 0025), one row per item rate with the parent repeated or one row per list, and whether this amends spec 0025 or gets its own spec)
- [x] Build it: `/develop bulk upload of price lists`
  - [x] The thread, one price list end to end: the import right, Price List in both lists, the template fixture, a blank unit and defaults, Books User refused (AC-1, AC-3, AC-4)
  - [x] The gate and its refusal: one gate table on `enable_price_list`, the drift tests, a signed 409 `type_not_offered` on the site and Refused on the control site (AC-2, AC-8, AC-9)
  - [x] Edges and the control site: an existing name, a duplicate rate and the resend, one grid import end to end (AC-5, AC-6, AC-7)
  - [x] Docs and translations: the import section in `masters/price-list.mdx` in rarebooks-site (AC-10)
- [x] Verify it: `/check verify bulk upload of price lists`
- [x] Test it: `/test bulk upload of price lists`
- [x] Review it (fresh model): `/check review bulk upload of price lists`
- [x] Document it: `/document bulk upload of price lists`

## Slice 18: Opening stock

### 32. Opening stock on a Material Receipt · done
A box you can tick on a Material Receipt to mark it as opening stock (goods the shop already owned when it started using RareBooks). A ticked receipt credits Opening Balance Equity instead of Stock Adjustment, so loading stock no longer shows up as profit in the P&L. A plain receipt, used to correct a stock count, still posts to Stock Adjustment as it does today.
**Done when:** a Books Manager can tick Opening stock on a Material Receipt and its stock value is credited to Opening Balance Equity, with no Stock Adjustment line in the P&L; the box is off by default and a receipt left unticked posts exactly as before; a Books User or Books Cashier cannot submit a ticked receipt (checked on the server); a ticked row is refused for an item that already has stock history at that location; cancelling a ticked receipt reverses its equity entry; Material Issue, Transfer and Manufacture are unchanged; and opening stock receipts can be told apart on the form and in the list.
spec [0031](../specs/0031-opening-stock-material-receipt/index.md) · code in `frappe_books/inventory/opening_stock.py`, `inventory/stock_posting.py`, `inventory/transaction.py`
- [x] Design it (spec): `/architect opening stock on a material receipt`
- [x] Build it: `/develop opening stock on a material receipt`
  - [x] Thin thread: the two fields, `counter_account` in stock posting so post, cancel and repost credit Opening Stock Equity (AC-1 to AC-3, AC-9 to AC-11)
  - [x] Rules: Manager only submit, rate above zero, history and serial checks as locking reads, the backdating refusal on every stock document and invoice transfer, the cancel guard (AC-4 to AC-8, AC-10)
  - [x] Settings, setup wizard and patch for the equity account; the demo shop (AC-12, AC-13, AC-15; AC-15 accepted on the code)
  - [x] List column and form, Playwright, and the docs pages with the journal entry recipe (AC-14, AC-16)
- [x] Verify it: `/check verify opening stock on a material receipt` (on demo-us, 2026-12-02; AC-15 demo seed and the AC-6 batch and serial checks were not run there, accepted by the engineer on the code and automated tests)
- [x] Test it: `/test opening stock on a material receipt` (2026-12-02: 50 stock movement tests pass on books-test, five value sourcing checks added)
- [x] Review it (fresh model): `/check review opening stock on a material receipt`
- [x] Document it: `/document opening stock on a material receipt`

## Slice 19: Docs catch up

### 33. User docs for location tracking, POS profiles and push · done
Docs pages on rarebooks.cc for three features that shipped without them: a Location Tracking page (spec 0029), a rewrite of the POS profile and shift parts of the Point of Sale page (spec 0028), and a Notifications page (spec 0026), with four screenshots taken by a script from a local demo site and the /books Documentation links mapped to them.
**Done when:** the Location form, a POS Profile and the Settings Notifications tab open their own docs page; the Point of Sale page says nothing that contradicts per user profiles; the four screenshots can be taken again with one command against a local demo site only; and every existing docs URL, title and canonical is unchanged.
spec [0032](../specs/0032-docs-locations-pos-push/index.md) · code in `rarebooks-site` (`src/content/docs/settings/`, `src/content/docs/transactions/point-of-sale.mdx`, `scripts/docs-screenshots.mjs`, `public/images/docs/`) and `frontend/src/utils/docs.ts`
- [x] Design it (spec): `/architect docs for location tracking, POS profiles and push`
- [x] Build it: `/develop user docs for location tracking, POS profiles and push`
  - [x] Location tracking thread: the page, the capture script with its first two shots, the link map entry and the head snapshot (AC-1, AC-8, AC-9, AC-11, AC-12)
  - [x] Location links from ten existing pages and the spec 0029 docs item ticked (AC-2, AC-13)
  - [x] Point of Sale rewrite with the profile picker shot and the POS Profile link (AC-3 to AC-5, AC-9, AC-11)
  - [x] Notifications page, Reorder level on Items, the Notifications tab shot and link (AC-6, AC-7, AC-9 to AC-12)
- [x] Verify it: `/check verify user docs for location tracking, POS profiles and push`
- [x] Test it: `/test user docs for location tracking, POS profiles and push` (2026-12-06: 16 tests in rarebooks-site `tests/docs/spec-0032.test.ts`, full suite 117 of 117; the link check found and fixed the `#install-rarebooks` anchor in settings.mdx)
- [x] Review it (fresh model): `/check review user docs for location tracking, POS profiles and push` (2026-12-06: Changes requested, 1 major, [findings](../reviews/2026-12-06-v16-dashboard-features-docs-locations-pos-push.md))
- [x] Document it: `/document user docs for location tracking, POS profiles and push`

## Slice 20: Swahili

### 34. Swahili everywhere on /books · in-progress
Every screen of /books reads in Swahili for a user who picks it, including the labels, buttons and messages that come from Frappe core, not only RareBooks' own strings. Swahili is turned on by default on every site, new and existing, and each user picks their own language from Settings in /books, without opening the desk. A machine drafted `frappe_books/locale/sw.po` (1,768 of 1,942 strings) and a regenerated `main.pot` are already committed locally (29fb314, not pushed) as a starting point.
**Done when:** a user who picks Swahili in /books Settings sees every /books screen they can open (forms, lists, reports, POS, setup wizard, dialogs, errors, print templates and push notifications) in Swahili after the page reloads, with no English left except brand names and data; Swahili can be picked on every site with no manual step, new sites and existing ones after migrate; a user changes only their own language, checked on the server; right to left and number formats are unchanged; and a native Tanzanian Swahili speaker has reviewed the strings.
spec [0033](../specs/0033-swahili-everywhere-books/index.md) · code in `frappe_books/language.py`, `frappe_books/subscription/lock.py`, `frappe_books/translations/sw.csv`, `frappe_books/locale/sw.po`, `frappe_books/translation_review.py`, `frontend/patches/`, `frontend/src/utils/appMenu.ts`, `frontend/src/utils/language.ts`, `frontend/src/pages/SetupWizard/SetupWizard.vue`, `frontend/src/web/translations.ts` and `frontend/tests/ui/`
- [x] Design it (spec): `/architect swahili everywhere on /books` (settle how Frappe core strings /books shows get Swahili, since Frappe ships none; whether Swahili only becomes selectable or also the default language for new sites; where the language picker sits in /books Settings and what a reload looks like; how strings are found that are not in `main.pot` yet; and who reviews the draft and how)
- [ ] Build it: `/develop swahili everywhere on /books`
  - [x] Thin thread: enable `sw` on every site, `set_my_language`, the boot list and its cache clear, the app menu picker with the unsaved work guard, reload and other tabs (AC-1 to AC-9); a locked site may switch language too (build step 3, AC-5)
  - [x] Setup wizard Language select and frappe-ui strings through props and the patch (AC-11, AC-12); the setup wizard select is built (build step 4, AC-12); the frappe-ui strings are built through `window.__` and `frontend/patches/frappe-ui+1.0.0.patch` (build step 5, AC-11)
  - [x] Month and weekday names in the user's language: Intl months and `__()` weekday headers through a `books` dayjs locale and luxon `Settings`, Sunday first, Latin digits, Swahili and English typed months both parse, in the picker and every displayed date (build step 5a, AC-18)
  - [x] The Swahili walk on every screen for three roles, desktop and phone, filling `sw.csv` and `sw.po` until it passes, prints included (AC-10, AC-13, AC-14, AC-17); the walk is `frontend/tests/ui/translation-walk.spec.ts` (build step 6), and the review sheet commands are built in `frappe_books/translation_review.py` (build step 7)
  - [ ] Review sheet export and apply, then the native speaker's review applied and the Draft tag removed (AC-15, AC-16)
- [ ] Verify it: `/check verify swahili everywhere on /books`
- [ ] Test it: `/test swahili everywhere on /books`
- [ ] Review it (fresh model): `/check review swahili everywhere on /books`
- [ ] Document it: `/document swahili everywhere on /books`

## Slice 21: Lipa Namba fallback

### 35. Lipa Namba fallback on the Subscription page · done
When a Tanzanian site (TZS pricing) cannot reach a ClickPesa checkout, because ClickPesa is not set up or the checkout call fails, the Subscription page shows a fallback way to pay by M-Pesa Lipa Namba instead of a dead end. That fallback is your Lipa Namba payment image, which you can swap at any time from the control site, with a full width "Send payment confirmation" chat button to send the M-Pesa message after paying (the WhatsApp button is hidden since 2026-12-09). International (USD, PayPal) sites never see it.
**Done when:** a Tanzanian site whose ClickPesa checkout is not set up or errors out sees the payment image, the number to copy, the amount, and one full width "Send payment confirmation" chat button, in English and Swahili, on desktop and phone, even while the control site is down; a site whose ClickPesa works sees the normal Subscribe button only; a USD site never sees it; the image, number and WhatsApp number change from the control site with no release; and a Lipa Namba payment, once a Billing Manager confirms it in desk, lifts the lock the same way a ClickPesa payment does.
spec [0035](../specs/0035-lipa-namba-image/index.md) (supersedes [0034](../specs/0034-lipa-namba-fallback/index.md)) · code in `frappe_books/subscription/` (`lipa_namba.py`, `api.py`, `state.py`, `lock.py`), `frontend/src/pages/Subscription/`, and the `rarebooks_control` repo (`api.py`, `billing.py`, Books Lipa Namba Payment, Books Lipa Namba Settings)
- [x] Design it (spec): `/architect lipa namba fallback on the subscription page` (0034 first; redesigned as a swappable image in 0035)
- [x] Build the 0034 version (typed transaction ID flow), now superseded; its show rule, `PaymentUnavailable`, `last_yearly_price` and desk confirm are kept by 0035
- [x] Build it: `/develop lipa namba fallback on the subscription page`
  - [x] Control site: Books Lipa Namba Settings with its checks, and the `lipa_namba` block in `get_state` (AC-7, AC-8)
  - [x] Customer site: cache the image safely and reshape the `lipa_namba` block, with the WhatsApp link (AC-1 to AC-6, AC-8, AC-9)
  - [x] The panel end to end against a local control bench, including the outage case (AC-1 to AC-4, AC-10)
  - [x] Retire the 0034 report flow on both sites, and the rejection email wording (AC-11, AC-12)
  - [x] Confirm dialog time zone fix, Swahili, layout checks and the number guard (AC-5, AC-13, AC-14)
  - [x] Wording amendment 2026-12-09: the instruction line by read only and phase (unlock, renew, activate), "My confirmation message:" on WhatsApp, Swahili and tests (spec 0035 step 11; AC-2, AC-4, AC-14)
  - [x] Contact button amendment 2026-12-09: hide the WhatsApp button, one full width "Send payment confirmation" chat button, hide the support card while the panel shows, Swahili and tests (spec 0035 step 12; AC-3, AC-4, AC-14, AC-15)
- [x] Verify it: `/check verify lipa namba fallback on the subscription page`
- [x] Test it: `/test lipa namba fallback on the subscription page`
- [x] Review it (fresh model): `/check review lipa namba fallback on the subscription page`
- [x] Document it: `/document lipa namba fallback on the subscription page`

## Slice 22: Grand slam offers

### 36. Grand slam offers on the marketing site · reverted
**Reverted 2026-12-12:** `rarebooks-site` commit `4263b45` undid the build (`f95e9dc`), so the site is back to its earlier copy. The steps below record how far it got; the deferred items from spec 0036 only apply if the offers come back.
Turn the one plan into two named offers on rarebooks.cc: **Funga Daftari** for Tanzania (a year of RareBooks with the shop set up free when paid by day 21, plus the Duka Linalingana refund guarantee) and **The Weekend Switch** abroad (the yearly plan with the history import and setup included, plus a 60 day Switch Back Free guarantee). The homepage hero, a new offer band, the pricing page and a new Refunds section in the terms change; the plans and checkout do not.
**Done when:** each country sees its offer word for word on the homepage and `/pricing` from one shared component; every number comes from `src/constants/`; only real standalone prices are shown; `/terms` has the Refunds section; every new promise is confirmed in `verify.md`; and the pages still pass the contrast and load speed tests at phone width.
spec [0036](../specs/0036-grand-slam-offers/index.md) · code in `rarebooks-site` (`src/constants/offers.ts`, `src/constants/terms.ts`, `src/constants/home.ts`, `src/constants/pricingPage.ts`, `src/constants/pricing.ts`, `src/constants/index.ts`, `src/lib/marketing/home.ts`, `src/lib/marketing/offers.ts`, `src/lib/marketing/pricing.ts`, `src/components/marketing/MkOffer.astro`, `src/components/marketing/home/`, `src/components/marketing/pricing/PricingSetup.astro`, `src/pages/terms.astro`, `tests/marketing/`)
- [x] Design it (spec): `/architect grand slam offers on the marketing site`
- [ ] Build it: `/develop grand slam offers on the marketing site`
  - [x] Offer constants, the per day and 3 month values, and `homeValues` on the new sources (AC-6)
  - [ ] The Tanzania homepage thread: hero, offer band with its three buttons, signed in swap, deployed to a preview (AC-1, AC-3, AC-5, AC-7)
  - [x] The abroad homepage, the pricing page offer sections, the new FAQ items and trial step (AC-2, AC-4, AC-8 to AC-10, AC-14)
  - [x] The terms Refunds section, phone width, contrast and load speed (AC-11, AC-13)
  - [ ] `verify.md`: every new promise confirmed before merge (AC-12)
- [ ] Verify it: `/check verify grand slam offers on the marketing site`
- [ ] Test it: `/test grand slam offers on the marketing site`
- [ ] Review it (fresh model): `/check review grand slam offers on the marketing site`
- [ ] Document it: `/document grand slam offers on the marketing site`

## Slice 23: Temporary address

### 38. Temporary address until the domain is live · in-progress
A new owner opens their site on its `.frappe.cloud` address as soon as their account exists, not after the 25+ minute domain steps. Once `<subdomain>.rarebooks.cc` is primary, Books redirects browser pages from the old name and the open app moves itself, carrying the sign in with a single use token. Amends specs 0012, 0014 and 0023.
**Done when:** a new sign up is Ready right after its Owner step, its owner works on `.frappe.cloud` with the temporary address banner, and after the Primary step lands signed in on `<subdomain>.rarebooks.cc` without losing unsaved edits; API calls and checkout returns on the old name still work; a domain failure after Ready never fails the sign up or discards the site.
spec [0038](../specs/0038-temporary-address-until-domain/index.md) · code in `frappe_books/subscription/` (`address.py`, `onboarding.py`, `lock.py`), `frappe_books/hooks.py`, `frontend/src/` (app move, banner, PWA gate), the `rarebooks_control` repo (`onboarding.py`, `registry.py`, a patch) and `rarebooks-site` (`/welcome` checklist)
- [x] Design it (spec): `/architect temporary address until the domain is live`
- [ ] Build it: `/develop temporary address until the domain is live`
  - [ ] The thread: `address.py`, `owner_link` on the current address, `planned_host`, the page redirect with the token handover and lock allowlist, Ready at the Owner step, checked on staging (AC-1, AC-2, AC-6 to AC-10a)
  - [x] The app move: boot block, the 60 second check, the open document registry and dirty guard, the banner and the PWA gate (AC-11 to AC-14)
  - [x] Control rules: domain failure no longer fails a sign up, the release refusal, the rollout patch (AC-3 to AC-5a)
  - [x] `/welcome`: three step checklist and Ready card wording (AC-15, AC-16)
  - [ ] Rollout in the Migration plan order, one live sign up watched end to end (AC-1 to AC-16)
- [ ] Verify it: `/check verify temporary address until the domain is live`
- [ ] Test it: `/test temporary address until the domain is live`
- [ ] Review it (fresh model): `/check review temporary address until the domain is live`
- [ ] Document it: `/document temporary address until the domain is live`

## Slice 24: Ad conversions for TikTok and Meta

### 39. Ad conversions for TikTok and Meta · in-progress
Send TikTok (Events API) and Meta (Conversions API) the moments that matter from the control site, so both ad networks learn which clicks become shops: CompleteRegistration at sign up, StartTrial when the shop is ready, Subscribe on the first payment. Each is matched on that network's click id and browser cookie and the hashed owner email. Both pixels on rarebooks.cc stay for page views, in production only. Amends spec 0027's no email rule with one written exception.
**Done when:** a staging sign up from a link carrying `ttclid` and `fbclid` shows all three events in both networks' Test events tabs with the hashed email and click id; renewals, exempt sites and skipped emails send nothing; a failure at one network never touches a sign up, a payment, an email, PostHog or the other network; and the privacy page names TikTok and Meta.
spec [0039](../specs/0039-tiktok-ads-conversions/index.md) · code in the `rarebooks_control` repo (`providers/tiktok.py`, `providers/meta.py`, `ads.py`, `onboarding.py`, `billing.py`, Books Signup) and `rarebooks-site` (`src/middleware.ts`, `src/lib/ads.ts`, `src/pages/api/onboarding/signup.ts`, `src/components/TiktokPixel.astro`, `src/components/MetaPixel.astro`, `src/pages/privacy.astro`)
- [x] Design it (spec): `/architect ad conversions for tiktok and meta`
- [ ] Build it: `/develop ad conversions for tiktok and meta`
  - [ ] The thread: TikTok and Meta providers, `ads.py`, CompleteRegistration with hashed email, seen in both Test events tabs (AC-6 to AC-9, AC-11)
  - [ ] Matching data: `rb_ttclid` and `rb_fbc` cookies, `signup.ts` body, shared cases fixture, the four Books Signup fields (AC-2 to AC-5, AC-8)
  - [ ] StartTrial and first payment Subscribe for both networks with all skip rules (AC-8, AC-9)
  - [ ] Pixel gates in production, privacy line, spec 0027 exception, daily test code check (AC-1, AC-10, AC-11, AC-13)
  - [ ] Staging proof and production config (AC-12)
- [ ] Verify it: `/check verify ad conversions for tiktok and meta`
- [ ] Test it: `/test ad conversions for tiktok and meta`
- [ ] Review it (fresh model): `/check review ad conversions for tiktok and meta`
- [ ] Document it: `/document ad conversions for tiktok and meta`

## Slice 25: Online store

Each shop gets its own public store on its own address (`<subdomain>.rarebooks.cc` or its custom domain), while staff keep using `/books`. Buyers browse published items, fill a cart and check out as guests, paying by the shop's manual payment details or on delivery or pickup. The order lands in Books. Included in every plan. Built as one thin thread first (one item listed, one guest order placed and seen in Books), then each page is completed.

### 40. Online store settings · done
One place in Books where a Manager turns the store on and sets it up: store name, logo, one brand colour, a banner, contact and social links, which items are published, delivery and pickup (with one flat delivery fee), the payment methods offered (manual details such as a Lipa Namba or bank account, and pay on delivery or pickup), and the shop's delivery, return and privacy text.
**Done when:** a Books Manager can turn the store on and off and save every setting; nothing is public until the store is on; only published, sellable items can be listed; a user without the right gets a permission error from the server; the screen works on a phone.
spec [0040](../specs/0040-online-store-settings/index.md) · code in `frappe_books/store/`, the Books Store Settings and Books Item doctypes, and the Online Store screen in `frontend/`
- [x] Design it (spec): `/architect online store settings`
- [x] Build it: `/develop online store settings`
  - [x] The thin thread: the settings single with the turn on rules, the publish check on Item, `store_is_open` and `public_settings`, and the Online Store screen (AC-1 to AC-7, AC-13, AC-15, AC-17, AC-23)
  - [x] Bulk publish from the Item list (AC-8)
  - [x] Public image copies, look and prefill (AC-9 to AC-11, AC-22)
  - [x] Delivery fee, price list, contact, policies and the store address (AC-12, AC-14, AC-16, AC-18, AC-19)
  - [x] Change history, usage events and Swahili (AC-20, AC-21)
  - [x] The starting privacy text in the site's language, not the Manager's (AC-11)
  - [x] The pickup points table drops its Location column while inventory is off (AC-3, AC-17, AC-23)
- [x] Verify it: `/check verify online store settings`
- [x] Test it: `/test online store settings`
- [x] Review it (fresh model): `/check review online store settings`
- [x] Document it: `/document online store settings`

### 41. Store home and item listing · done
The public front page of the store at the shop's root address: banner, the shop's name and logo in its colour, published items by item group with price, image and a sold out mark, and a footer with contact, social and policy links. Decides how the root address serves the store while `/books` and the API keep working, and what a guest may read.
**Done when:** a visitor with no account sees only published items with the right price and stock state; a turned off store shows a plain "closed" page; `/books`, sign in and API calls are unchanged; draft prices, costs and unpublished items never leave the server; the page works on a phone.
spec [0041](../specs/0041-store-home-item-listing/index.md) · code in `frappe_books/store/` (the page renderer, root state and catalogue) and `frappe_books/templates/store/`
- [x] Design it (spec): `/architect store home and item listing`
- [x] Build it: `/develop store home and item listing`
  - [x] The thin thread: the pinned root test, `store_ever_opened`, `root_state`, the store page renderer, a bare home and the closed page (AC-1 to AC-4, AC-17, AC-21)
  - [x] The catalogue: listed items, prices, sold out, order, the 60 second cache and its clearing, home sections (AC-5 to AC-10, AC-19, AC-20)
  - [x] Group and search pages, paging, and the temporary address moves (AC-11, AC-16)
  - [x] Header, footer, staff bar and policy pages with escaping (AC-12 to AC-15, AC-18)
  - [x] The look and the phone checks (AC-19, AC-22)
- [x] Verify it: `/check verify store home and item listing`
- [x] Test it: `/test store home and item listing`
- [x] Review it (fresh model): `/check review store home and item listing`
- [x] Document it: `/document store home and item listing`

### 42. Store item page · done
One page per published item: images, description, price, stock state and units, with Add to cart.
**Done when:** a visitor opens an item from the listing or a shared link, sees its price and whether it is in stock, and can add a quantity up to what is available; an unpublished or deleted item shows a not found page.
spec [0042](../specs/0042-store-item-page/index.md) · code in `frappe_books/store/` (the item page, raw path parsing and live stock), `frappe_books/templates/store/` (the item page, buy box and cart script) and the Books Item `store_description` field
- [x] Design it (spec): `/architect store item page`
- [x] Build it: `/develop store item page`
  - [x] The thin thread: the `/item` route with raw path decoding, the not found page, live stock line and limit, the buy box and the cart script writing `books_store_cart_v1` with the header count (AC-1, AC-2, AC-5 to AC-7, AC-9, AC-17)
  - [x] Store description on Books Item and on the page (AC-4, AC-16)
  - [x] Image, back link, no price case, WhatsApp, Share, noscript order link, More from this group and the temporary address move (AC-3, AC-8, AC-10 to AC-16, AC-18)
  - [x] The 0041 look, clamping, the phone checks and the 0041 script rule amendment (AC-6, AC-7, AC-16, AC-17, AC-19)
- [x] Verify it: `/check verify store item page`
- [x] Test it: `/test store item page`
- [x] Review it (fresh model): `/check review store item page`
- [x] Document it: `/document store item page`

### 43. Store cart · done
The buyer's cart, kept in their browser across visits: change quantities, remove items, see the subtotal, the delivery fee or pickup, and the total.
**Done when:** the cart survives a reload; prices and stock are checked again on the server before checkout, and a changed price or a sold out item is shown to the buyer, never silently charged; an empty cart shows a way back to the store.
spec [0043](../specs/0043-store-cart/index.md) · code in `frappe_books/store/` (`cart.py` with `quote` and `build_cart`, `totals.py`, `available_quantities` by location) and `frappe_books/templates/store/` (the cart page, fragment and the shared cart script)
- [x] Design it (spec): `/architect store cart`
- [x] Build it: `/develop store cart`
  - [x] The thin thread: `/cart` and its states, autoescape in every store partial, `quote` and `build_cart` with the live listed check and prices, the script call, and the header cart link (AC-1 to AC-5, AC-17 to AC-20)
  - [x] Totals with tax and the delivery fee through `store_totals` (AC-12, AC-20)
  - [x] Delivery or pickup, stock per point, and the line rules: lowering, lines that can't be ordered, empty cart, Checkout (AC-6 to AC-9, AC-13, AC-14)
  - [x] Price change marks with the 0042 seen price amendment, editing, and the fallbacks (AC-10, AC-11, AC-15, AC-16, AC-22)
  - [x] The 0041 look and the phone checks (AC-19 to AC-21)
- [x] Verify it: `/check verify store cart`
- [x] Test it: `/test store cart`
- [x] Review it (fresh model): `/check review store cart`
- [x] Document it: `/document store cart`

### 44. Store checkout · done
Guest checkout: name, phone, delivery address or pickup, and one of the shop's payment methods. The order is placed, its items are held, and the thank you page shows the order number, how to pay (the shop's details for manual pay) and a WhatsApp link to the shop about the order.
**Done when:** a guest places an order without an account; the server recomputes every price, fee and total and refuses a sold out item; two buyers can't both buy the last unit; the buyer becomes (or matches) a Customer in Books; a resubmitted form doesn't create a second order; abuse such as bot orders is limited.
spec [0044](../specs/0044-store-checkout/index.md) · code in `frappe_books/store/` (`checkout.py` with `review` and `place_order`, `buyer.py`, `orders.py`, holds in `catalogue.py`), the `Books Online Order` DocTypes and `frappe_books/templates/store/` (the checkout, its script and the thank you page)
- [x] Design it (spec): `/architect store checkout`
- [x] Build it: `/develop store checkout`
  - [x] The thin thread: the order record and its numbers, `/checkout`, `review`, `place_order` with its lock and order key, and a bare thank you page, for one pickup order (AC-1, AC-3, AC-7, AC-8, AC-13, AC-14, AC-20 to AC-23, AC-25)
  - [x] Holds: online orders keep stock from other online buyers and never from the counter (AC-8 to AC-11)
  - [x] The buyer and the Customer: every field, delivery, phone numbers and matching (AC-2, AC-4, AC-5, AC-12)
  - [x] Changed orders, refusals, limits and private error logs (AC-6, AC-13, AC-17 to AC-20)
  - [x] The thank you page in every state, the look and the phone checks (AC-2, AC-15, AC-16, AC-19, AC-23, AC-24)
- [x] Verify it: `/check verify store checkout`
- [x] Test it: `/test store checkout`
- [x] Review it (fresh model): `/check review store checkout`
- [x] Document it: `/document store checkout`

### 45. Online orders in Books · done
Where staff see and work online orders in `/books`: a list of new orders, mark one paid, fulfil it (it becomes the sale in the ledger and stock), or cancel it. Staff get a push notification for each new order. An unpaid order that is never fulfilled releases its held items after a time the shop sets.
**Done when:** a new online order shows in Books and pushes to shop staff within a minute; marking paid and fulfilling post the sale and move stock exactly once; cancelling or expiry releases the hold; each action checks the caller's role on the server; the order screens work on a phone.
spec [0045](../specs/0045-online-orders-in-books/index.md) · code in `frappe_books/store/fulfilment.py`, `frontend/models/baseModels/OnlineOrder/`, `frontend/src/components/OnlineOrder/`
- [x] Design it (spec): `/architect online orders in books`
- [x] Build it: `/develop online orders in books`
  - [x] The thin thread: list, order screen, mark as paid and fulfil for one prepaid pickup order, posted once at the agreed total (AC-1 to AC-5, AC-9 to AC-11, AC-15, AC-21)
  - [x] Fulfil in full: unpaid and delivery orders, where to ship from, short stock, clashes and lost answers (AC-9, AC-12, AC-15)
  - [x] The other actions: not paid, keep longer, after the hold, customer, cancel one or many, contact, history, undone sales, delete, and expiry (AC-6 to AC-8, AC-13, AC-14, AC-16, AC-17, AC-22 to AC-25)
  - [x] Pushes for new and paid orders, with the new switch (AC-18, AC-19)
  - [x] Phone, Kiswahili, and going live without the preview flag (AC-20, AC-26)
- [x] Verify it: `/check verify online orders in books`
- [x] Test it: `/test online orders in books`
- [x] Review it (fresh model): `/check review online orders in books`
- [x] Document it: `/document online orders in books`

## Slice 26: Store reach

### 46. TikTok and Meta pixels on the store · in-progress
A shop pastes its TikTok and Meta pixel ids in the store settings, and the store fires the standard events itself: ViewContent on an item page, AddToCart, InitiateCheckout, and Purchase with value and currency when an order is placed. No hand written scripts from shops. The store tells buyers it uses ad pixels.
**Done when:** with both ids set, all four events show in each network's test events tool with the right value and currency; with no id set no pixel loads; a bad id never breaks the store or checkout; Purchase fires once per order; the store's privacy notice names TikTok and Meta.
spec [0046](../specs/0046-store-ad-pixels/index.md) · code in `frappe_books/store/` (`ads.py`), `frappe_books/templates/store/` (`ads_script.html`, `ads_notice.html`), Books Store Settings and `StoreSettings.ts`
- [x] Design it (spec): `/architect tiktok and meta pixels on the store`
- [ ] Build it: `/develop tiktok and meta pixels on the store`
  - [ ] The thin thread: a pixel id in the settings, late loading, page view and ViewContent seen in each network's Test events tool, and whether Meta takes TZS (AC-1, AC-4, AC-6 to AC-8, AC-16)
  - [x] The buyer's notice and the way to turn tracking off (AC-5, AC-13 to AC-15)
  - [x] Settings in full and the shopping events: pasted code, the dollar rate, AddToCart and InitiateCheckout (AC-2 to AC-4, AC-7 to AC-9, AC-17)
  - [x] Purchase once per order, the 2 second limit and the late send (AC-10 to AC-12, AC-16)
  - [ ] Script rules, Kiswahili settings and the staging proof (AC-18, AC-19)
- [ ] Verify it: `/check verify tiktok and meta pixels on the store`
- [x] Test it: `/test tiktok and meta pixels on the store`
- [x] Review it (fresh model): `/check review tiktok and meta pixels on the store`
- [x] Document it: `/document tiktok and meta pixels on the store`

### 47. Store search engines and link sharing · in-progress
Make store and item pages findable and nice to share: page titles and descriptions, the item image and price in the preview when a link is shared on WhatsApp, Instagram or Facebook, product structured data, and a sitemap per store.
**Done when:** a shared item link previews its image, name and price; each store serves its own sitemap of published items only; a turned off store and unpublished items are not indexed.
spec [0047](../specs/0047-store-search-and-sharing/index.md) · code in `frappe_books/store/` (`sharing.py`), `frappe_books/templates/store/` (`head_tags.html`), the `share_*` fields on Books Item and Books Store Settings
- [x] Design it (spec): `/architect store search engines and link sharing`
- [ ] Build it: `/develop store search engines and link sharing`
  - [ ] The thin thread: one item's small share picture and preview tags, seen in WhatsApp from a public staging store (AC-7, AC-10, AC-11, AC-14, AC-19)
  - [x] Words and pictures on every page, the closed one included (AC-7 to AC-9, AC-11)
  - [x] Finding: what search engines may list, canonical addresses, the sitemap and robots.txt (AC-1 to AC-6)
  - [x] Product, trail and shop facts for search engines (AC-16 to AC-18)
  - [ ] Upkeep and proof: bad pictures, old items, deleting, and the real preview and Google tools (AC-12, AC-13, AC-15, AC-19)
- [ ] Verify it: `/check verify store search engines and link sharing`
- [x] Test it: `/test store search engines and link sharing`
- [x] Review it (fresh model): `/check review store search engines and link sharing`
- [x] Document it: `/document store search engines and link sharing`

### 48. Store load speed on cheap phones · in-progress
Buyers arrive from ads on mobile data, so the store must open fast on a low end phone on a slow connection.
**Done when:** the store home and an item page meet a set load target on a slow mobile profile, item images are sized for the screen, and the pixels never block the first paint.
spec [0048](../specs/0048-store-load-speed/index.md) · code in `frappe_books/store/` (`pictures.py`, `sharing.py`), `frappe_books/templates/store/`, `frontend/tests/ui/online-store-speed.spec.ts`
- [x] Design it (spec): `/architect store load speed on cheap phones`
- [ ] Build it: `/develop store load speed on cheap phones`
  - [ ] The thin thread: today's numbers on staging, then one item from its photo to a light card and item page (AC-2, AC-5, AC-6, AC-9, AC-10, AC-13, AC-19)
  - [x] Every page: cart lines, the logo, the banner, and what loads first (AC-5, AC-6, AC-10 to AC-14)
  - [x] Upkeep: older items, lost files, deleting and the patch (AC-7, AC-8)
  - [x] Clean photos: hidden data removed from every picture the store shows (AC-15 to AC-17)
  - [ ] Guard and proof: the 300 KB browser test, and Lighthouse on staging with pixels off and on (AC-1 to AC-4, AC-18)
- [ ] Verify it: `/check verify store load speed on cheap phones`
- [x] Test it: `/test store load speed on cheap phones`
- [x] Review it (fresh model): `/check review store load speed on cheap phones`
- [x] Document it: `/document store load speed on cheap phones`

### 49. User docs for the online store · done · Beta
Docs pages in `rarebooks-site` on turning the store on, publishing items, payment and delivery settings, working online orders, and adding the TikTok and Meta pixels.
**Done when:** each page is in the docs sidebar, and the Books store screens link to their page.
code in `rarebooks-site` (`src/content/docs/online-store/`, `astro.config.mjs`, `scripts/docs-screenshots.mjs`) and `frontend/src/utils/docs.ts`
- [x] Write them: `/develop user docs for the online store`

## Slice 27: Phone navigation

### 50. POS tab on phones · done
On a phone, shops that use POS get it in the bottom tabs, in place of Purchases, so a cashier starts selling with one tap. Shops without POS, and users who may not use it, keep Purchases.
**Done when:** with POS on, the third bottom tab opens POS for each user the side menu offers it to; with POS off, or without the right, it is Purchases; the menu sheet and the desktop sidebar are unchanged; and the phone docs name the right tabs.
spec [0049](../specs/0049-phone-pos-tab.md) · code in `frontend/src/mobile/tabGroups.ts`, `frontend/src/mobile/MobileTabs.vue`, and the docs in `rarebooks-site`
- [x] Design it (spec): `/architect pos tab on phones`
- [x] Build it: `/develop pos tab on phones`
  - [x] The tab pick with its node tests (AC-1 to AC-5, AC-8)
  - [x] Browser tests with POS on and off, and a check on a real site at phone width (AC-1, AC-2, AC-5 to AC-8)
  - [x] The two docs pages in `rarebooks-site` (AC-1, AC-2)
- [x] Verify it: `/check verify pos tab on phones`
- [x] Test it: `/test pos tab on phones`
- [x] Review it (fresh model): `/check review pos tab on phones`
- [x] Document it: `/document pos tab on phones`

## Slice 28: POS discounts

### 51. POS discounts · done
A discount button on each cart line and one discount sheet, the same on the phone and the web; a discount on the whole sale that the server splits across the items; and optional limits for cashiers, a maximum percent and a maximum amount per sale.
**Done when:** a cashier can give, change and remove a line or sale discount on the phone and the web; tax, receipts, returns and reports agree with it; it never combines with a pricing rule or coupon; the server refuses anything above either maximum; and a cart above one says so and blocks Pay.
spec [0050](../specs/0050-pos-discounts/index.md)
code in `frontend/src/components/POS/`, `frontend/src/pages/POS/`, `frontend/src/utils/posDiscounts.ts`, `frontend/src/utils/posSaleDiscount.ts`, `frappe_books/commerce/sale_discount.py`, `frappe_books/commerce/discount_limits.py`
- [x] Design it (spec): `/architect pos discounts`
- [x] Build it: `/develop pos discounts`
  - [x] The line button and the shared sheet on the phone and the web (AC-1 to AC-3)
  - [x] The sale discount on the server: the split, the checks and returns (AC-5 to AC-12, AC-20)
  - [x] The sale discount in the POS: the control, when it comes off, checkout and coupon Cancel (AC-4, AC-13 to AC-16, AC-22 to AC-25)
  - [x] The maximum discount (AC-17 to AC-19)
  - [x] Swahili, glossary, the docs in `rarebooks-site`, and a check on a real site (AC-21)
  - [x] The maximum discount amount: the setting and the server check for both limits (AC-26 to AC-29)
  - [x] The cart warning, the blocked Pay and what is left in the sheet (AC-30 to AC-32)
  - [x] Swahili, glossary, docs and a real site check for the maximum amount (AC-33)
- [x] Verify it: `/check verify pos discounts`
- [x] Test it: `/test pos discounts`
- [x] Review it (fresh model): `/check review pos discounts`
- [x] Document it: `/document pos discounts`

## Slice 29: Items sold notifications

### 52. Items sold notifications · in-progress
Managers get one push for each item sold at the POS or in a fulfilled online order: its picture, the quantity sold, what is left, the amount paid and the discount given. At most 5 per sale, plus one with the sale's total, and a switch of its own in Settings.
**Done when:** a POS sale and a fulfilled online order each push one notification per item with the right amounts, discount and stock left; Android and Chrome show the item's picture and iPhones the same text without it; pictures stay private; a manager limited to some locations hears only of sales they may open; a refund sends nothing; a shop can turn it off and keep today's payment notifications; and nothing in it can block or undo a sale.
spec [0052](../specs/0052-items-sold-notifications/index.md)
code in `frappe_books/notifications/items_sold.py`, `frappe_books/notifications/item_pictures.py` and `frappe_books/pwa/service_worker.js`
- [x] Design it (spec): `/architect items sold notifications`
- [ ] Build it: `/develop items sold notifications`
  - [x] The item pushes in text for a POS sale: the switch and patch, amounts, discounts, stock left and who gets them (AC-1 to AC-4, AC-8, AC-9, AC-11, AC-13)
  - [x] Which pushes go out: the limit, the total and the rest, part paid, credit and points, refunds (AC-5, AC-10)
  - [x] Fulfilled online orders (AC-1, AC-9, AC-11, AC-13)
  - [x] Pictures: the private copies, their address and the service worker (AC-6, AC-7)
  - [ ] Settings tab, Swahili, glossary, the docs page in `rarebooks-site`, and a try on a real Android phone and iPhone (AC-6, AC-8, AC-12)
- [ ] Verify it: `/check verify items sold notifications`
- [ ] Test it: `/test items sold notifications`
- [ ] Review it (fresh model): `/check review items sold notifications`
- [ ] Document it: `/document items sold notifications`

## Slice 30: Tanzania monthly plan

### 53. Tanzania monthly plan · in-progress
Tanzanian shops pay by M-Pesa Lipa Namba, by the month (TZS 40,000) or by the year (TZS 400,000). You change either price for every shop or for one shop on the control site. ClickPesa is removed from all three repos.
**Done when:** a Tanzanian shop picks a plan on its Subscription page and sees its own price beside the Lipa Namba; you confirm a payment for 1 to 11 months or a year and the right days are added; a price changed for one shop or for all shows up without a release; owners get an email before and after a payment runs out; a shop with a payment waiting is never removed; the marketing site leads with the monthly price; and nothing in the three repos names ClickPesa outside docs, changelog and patches.
spec [0053](../specs/0053-tanzania-monthly-plan/index.md) · code in `frappe_books/subscription/`, `frontend/src/pages/Subscription/`, `rarebooks_control/billing.py`, `rarebooks_control/pricing.py` and `rarebooks_control/reminders.py` in `rarebooks_control`, and `src/constants/` in `rarebooks-site`
- [x] Design it (spec): `/architect tanzania monthly plan`
- [ ] Build it: `/develop tanzania monthly plan`
  - [x] One monthly payment end to end: plans, prices per shop, the paid period, the plan choice on the Subscription page (AC-1 to AC-8, AC-10 to AC-12, AC-18, AC-21)
  - [x] The rules around it: a different amount with a reason, the 7 day notice, both reminder emails, no removal while a payment waits (AC-9, AC-13 to AC-16)
  - [x] ClickPesa out of the control site and the customer site, with its general tests ported first (AC-7, AC-17 to AC-19)
  - [x] The marketing site and Swahili (AC-17, AC-20, AC-21)
  - [ ] The release in order: the new payment image, control site, customer sites, reminder emails on, marketing site, old keys removed (AC-1, AC-4, AC-18)
- [x] Verify it: `/check verify tanzania monthly plan`
- [ ] Test it: `/test tanzania monthly plan`
- [ ] Review it (fresh model): `/check review tanzania monthly plan`
- [ ] Document it: `/document tanzania monthly plan`

## Deferred

- Tanzania monthly plan: a payment gateway once confirming by hand takes too long, a "How to pay" docs page in `rarebooks-site`, and removing the retired `report_lipa_namba` endpoint (from spec 0053)
- POS: refresh the settings when the POS opens, so an installed phone app follows a change made on another device (from spec 0050)
- POS discounts: a manager's approval above the maximum, an agreed final price the cashier types, and holding rate changes to the maximum too (from spec 0050)
- Online store: mobile money paid straight into the shop's own provider account and confirmed automatically, and card payments (from the slice 25 scope)
- Online store: delivery fees by area, buyer accounts with past orders, SMS or email confirmations to the buyer, a choice of store themes, the buyer facing store in Swahili, server side Purchase events for the shop's own pixels, and a review of whether the store stays in every plan once usage is known (from the slice 25 scope)
- Tell visitors about the online store on the marketing homepage and pricing page (from the slice 25 scope)
- Online store: a buyer facing display name on Books Item, if shops' item codes read like codes (from spec 0041)
- Online store: show the owner in Books how a shared link will look, a Google verification field for self hosted shops, redirects from an item's old name, and cleaning the metadata (such as the place) out of full size public photos (from spec 0047)
- Online store: more than one image per item, ordering in other units from `uom_conversions`, and decimal quantities for units that are not whole (from spec 0042)

- A control site action to record a refund and end the plan, so a refunded site can't stay active (from spec 0036)
- A loss anchor on the offer, once 5 to 10 shop owners have said how much stock or cash goes missing each month (from spec 0036)
- A quarterly TZS price for owners who can't pay TZS 300,000 at once (new Books Plan rows) (from spec 0036)
- Get the marketing terms approved (`legal.approved`), with the Refunds section read by a lawyer, before the offers go live (from spec 0036)

- Bulk import: an Update existing mode, an email to the site owner after an import, a workbook of several types sent in order, and an asynchronous dry run if 2,000 rows proves too small (from spec 0025)
- Add a sitemap with `/pricing`, `/compare/*` and `/alternatives/*` (from spec 0020)
- Bring the blog back as its own feature once there are posts (posts, author, RSS, the `/blog` route) (from spec 0024)
- Restyle `/dashboard` to match the new marketing look (from the slice 10 scope; docs and blog moved to feature 25)
- Reword the "30 day trial" lines in `site-ready-email.tsx`, `StartForm.tsx` and the `create-your-site` doc to the spec 0005 numbers (21 days free, pay by day 30) (from spec 0019)
- When the dashboard is restyled: fix `global.css`'s `--color-muted` (today the marketing gray, which `bg-muted` in the dashboard relies on) and drop `@fontsource-variable/inter` if nothing uses it (from spec 0017)

- Docs pages for Sales Quote, the GST reports and Expenses in `rarebooks-site`, then repoint their map entries (from spec 0015)

- Repoint the `docs.frappe.io` link in `rarebooks-site`'s `point-of-sale.mdx` (from spec 0015)
- After opening stock ships, check how often shops hit the backdating refusal; if it is common, revisit allowing a same day entry (from spec 0031)

- Support chat: load tawk.to at app start for proactive chat if the team wants to reach out first; a widget per language keyed by the user's Frappe language (from spec 0009)

- Push notifications: payment pushes outside the POS still reach managers limited to other locations; give them the same check as POS sales (from spec 0052)
- Items sold notifications: a setting for the limit of 5 or a lowest amount, and normal invoices when their stock ships (from spec 0052)
- Push notifications: invoice overdue (needs a due date on Sales Invoice) and a POS shift close sales summary (from spec 0026; the summary should name the POS profile, from spec 0028)

- Fiscal (TRA VFD/EFD) receipts for Tanzanian payments (from spec 0008; self serve signup moved to feature 13)

- A "Removed" page so a removed site's URL explains what happened (from spec 0007)

- A "Change your language" docs page in `rarebooks-site`, contributing the core Swahili in `sw.csv` upstream to Frappe, and a check after deploy that the Swahili `.mo` compiled (from spec 0033)

- Anonymize Books Signup rows some time after their site is removed (from spec 0014); keep the six campaign fields (`utm_source`, `utm_medium`, `utm_campaign`, `utm_content`, `utm_term`, `utm_first_seen`) when a row is anonymized (spec 0037 AC-8)

- Name Clerk, Cloudflare Turnstile and Resend in the marketing site's privacy policy (from spec 0014)

- Project context for `rarebooks-site`: `/audit` there, naming the third `signing_vectors.json` copy, `turnstile-spin` and `workers-best-practices` (from spec 0014)

- Custom domains: renaming a site's subdomain (Change domain, the old label retired), and watching an Active domain for later drift such as a certificate gone Broken (from spec 0012)

- An outside heartbeat (an uptime check on a control site URL that reports `last_run_on`), so a stopped control site scheduler alerts you (from spec 0010)

- Small polish from the feature 6 review: clamp a future `issued_at` to now when storing `last_synced_on`, return `plans_error` as a typed object, and send `days_left` in the status so the client stops copying `LOCK_DAY` and `TRIAL_LAST_DAY` (from review 2026-11-18-v16-dashboard-features-trial-lock)

- A balance sheet per location (entries between locations for shared bank, payables and capital), if location level balance sheets are needed (from the slice 16 scope)
- A Manager tool to set the location on old submitted entries left as "No location" (from spec 0029)
- Location on the GSTR reports, if a shop ever files per branch (from spec 0029)
- A side by side P&L with one column per location (from spec 0029)
- A docs page for location tracking in `rarebooks-site`, and its documentation map entry (from spec 0029)
- A read only finance role, so a shop manager sees their P&L without Books Manager rights (from spec 0029)

- Tax on expenses (a Books Tax per row, posting to tax accounts), if input tax needs claiming back (from spec 0004)
- Foreign currency expenses with an exchange rate, if foreign bills become common (from spec 0004)

- Label the balances card's Total "Net" (or add a tooltip) when a picked liability is listed; revisit after real users pick one (from spec 0003)

- If the dashboard gets slow on a large site, measure `get_best_sellers` and consider an index on Books Sales Invoice `date` (from spec 0002)
- Check whether `frappe.get_list` on v16 applies a default page length from Python, which could cut rows in `get_top_expenses` and `_monthly_totals` (from spec 0001)

## Legend

**The decision box.** Every feature carries exactly one, the sub task whose label ends with `(spec)`. Skills locate it by that `(spec)` suffix, never by an exact label. Every other box is an execution box and `/architect` never ticks one.

**Feature lifecycle**: the scope updates as a feature moves; each row is what it shows and who sets it:

| State | Set by | The feature shows |
|---|---|---|
| `planned` · needs a decision | `/scope` | one box: `Design it (spec): /architect <feature>` |
| `in-progress` (designed) | **`/architect` at spec capture** | `Design it` ticked; spec linked; `Build it: /develop <feature>` + **2 to 5 milestones**; the tier's closing boxes (`Verify it` Alpha+, `Test it` Beta+, `Review it` + `Document it` GA); any surfaced follow up enrolled |
| `in-progress` (building) | `/develop` | milestone sub boxes tick one by one; code pointer filled |
| `in-progress` (verified) | `/check verify` | `Build it` + milestones ticked; `Verify it` ticked |
| `done` | **you, when you decide it is** (any skill sets it when you say so); `/sync` reconciles | boxes you ran ticked, skipped ones marked skipped; the tier's last stage (`Prototype` → after `/develop`; `Alpha` → after `/check verify`; `Beta`/`GA` → after `/test`) is the suggested point to call it done; `/sync` captures conventions |

- **Next step** = the first unticked box (always a command or a tracked milestone).
- **needs a decision** = run `/architect` first; otherwise straight to `/develop` (or `/audit` for project context). The tag drops once the spec is captured.
- **Atomic build tasks live in the spec's `## Build plan`, not here**: the scope carries only the milestone rollup.
- **Status** `planned` → `in-progress` → `done`, plus `existing` (pre workflow) and `dropped` (de scoped, kept for history).
- **Approach tag** beside a heading (e.g. `· Facade`) overrides the project default for that feature; no tag = inherits it.
- **Workflow tier tag** beside a heading (e.g. `· Beta`) sets that one feature's rigor above or below the project default; no tag inherits the default.
- **Workflow** (header line) is the project default, what runs after `/develop`: **Prototype** = nothing; **Alpha** = `/check verify`; **Beta** = `/check verify` then `/test`; **GA** = adds a fresh model `/check review` then `/document`. A feature built on an unratified decision (an `Assumed` spec) stays flagged, but that never blocks `done`.
- **Pointer line** (`spec <n> · code in <path>`): the spec link added by `/architect`, the code path by `/develop`.
