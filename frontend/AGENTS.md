# frontend (Vue app at /books)

## Overview

The Books user interface: a Vue 3 + frappe-ui 1.0.0 single page app that renders forms, lists and reports from Frappe's DocType meta and talks to the `frappe_books` app over `/api/v2` and whitelisted methods. It holds no business rules of its own.

## Key files

| File | Owns |
|---|---|
| `src/frappe/` | The Frappe data layer: meta, schema, `FrappeDoc`, `/api/v2` calls, field state. Mapped in [docs/framework-backed-doctypes.md](../docs/framework-backed-doctypes.md) |
| `src/web/api.ts` | `call()` for whitelisted methods, server errors, session expiry |
| `src/utils/supportChat.ts` | The tawk.to support chat: the only place that loads the tawk.to script or calls `Tawk_API`, from the server signed `books.support_chat` boot block, on the first pick only (spec 0009) |
| `src/utils/pushNotifications.ts` | Push notifications for this device: the app menu state, turn on and off, the start up register, the sign out step, and `listenForPushClicks`; the only place that loads `firebase` (lazily, never at start up) (spec 0026) |
| `src/utils/analytics.ts` | PostHog product analytics: `startAnalytics` from the `books.analytics` boot block, `track`, `trackPageview` (route template), `captureError` and `scrubEvent`; the only module that imports `posthog-js`, and only with a dynamic import after start up (spec 0027) |
| `src/utils/docs.ts` | Every help link: the RareBooks docs address `DOCS_BASE_URL`, the screen to page map `docsPathMap`, `docsUrl`/`openDocs`, and `holdDocsPath` for overlays (spec 0015) |
| `src/utils/locations.ts` | Location tracking on the client: `locationTrackingOn`, the limited user check, the location filter options and the dashboard location pick (spec 0029) |
| `src/utils/onlineStore.ts` | `storeOpened`: whether the shop ever turned its online store on, from `books.store_opened` in the boot; the Online Orders sidebar entry shows from then on (spec 0045) |
| `models/baseModels/OnlineOrder/`, `src/components/OnlineOrder/`, `src/utils/onlineOrders.ts` | Online orders: the model (`act`, `cancelMany`, the status pill), what the form adds (contact buttons, action dialogs, history), and the checks and failure texts (spec 0045) |
| `models/index.ts` | `frappeModels`: one model per schema name, extending `FrappeDoc` ([models/README.md](models/README.md)) |
| `fyo/` | Shared primitives: the `fyo` singleton, translation, formatting, money, observer events ([fyo/README.md](fyo/README.md)) |
| `src/web/main.ts`, `src/initFyo.ts`, `src/router.ts` | Startup and routes ([src/README.md](src/README.md)) |
| `reports/` | Client classes for the server script reports ([reports/README.md](reports/README.md)) |
| `src/pages/`, `src/components/`, `src/mobile/` | Screens (the dashboard is `src/pages/Dashboard/`), shared components, the POS and phone views |
| `tests/*.test.mjs`, `tests/helpers/` | Node unit tests (`server.mjs` stubs the server) |
| `tests/ui/` | Playwright browser tests ([tests/ui/README.md](tests/ui/README.md)) |

## Commands

```bash
yarn dev         # Vite on :6969, set BOOKS_SITE_URL if the bench site is not on :8000
yarn test        # node --test tests/*.test.mjs
yarn test:ui     # Playwright, needs a running site at BOOKS_TEST_URL (default http://books-test.localhost:8000)
yarn typecheck   # vue-tsc --noEmit
yarn lint        # eslint .
```

## Conventions

- Models extend `FrappeDoc` and carry no `formulas`, `defaults` or data code. Presentation only settings go in `static presentation`; see the "Where each part goes" table in the framework doc.
- The schema name (for example `SalesInvoice`, `Item`) is the route key and the `frappeModels` key. Table rows use the child DocType name without `Books ` (for example `SalesInvoiceItem`).
- Talk to the server through `src/frappe/` and `src/web/api.ts`. No raw `fetch` in components, and no `createResource`.
- A write the database rolled back because another one changed the same rows (`QueryDeadlockError`, as when two counters pay at once) is sent again by `retryRolledBack` in `src/web/api.ts`: always through `src/frappe/api.ts`, and for a `call()` only with `retryRolledBack: true`, which needs a method that never commits partway. Never resend after any other failure; the first try may have been saved.
- Screens never handle server messages. A `msgprint` sent with a successful write or `call()` shows as a toast through `src/frappe/serverMessages.ts`, which only `request()` in `src/frappe/api.ts` and the `serverMessagesHandler` set in `src/web/api.ts` call. The form's preview passes `quiet` (spec 0006).
- On a locked hosted site a write fails with `SiteLockedError` (403) or `InReadOnlyMode` (503). `src/web/api.ts` turns both into the lock notice by error type (`isLockErrorType` in `src/utils/subscription.ts`), never by status alone, so screens don't handle them (spec 0005).
- Before it words that notice, `getLockStatus` in `src/web/api.ts` awaits a fresh status (`fetchLockStatus`, one shared `get_subscription` call with `with_plans: false`): always for `InReadOnlyMode`, which may be Frappe's own maintenance mode, and for `SiteLockedError` while the stored status says open. The status call itself passes `skipLockStatus`, so it can't start another one (spec 0007 lock hardening).
- No store library: shared state is the `fyo` singleton (`fyo.singles`, `fyo.observer`), refs in `src/utils/refs.ts`, and `provide`/`inject` with keys from `src/utils/injectionKeys.ts`.
- An online order is read only in the form. Its buttons come from `actions` in the server's `order_details`, never worked out on the client, and the order is read again after every action, also one that failed or got no answer (spec 0045 AC-4, AC-15).
- A list can open already filtered (`openFilters`), with a search box that looks past those filters (`searchLabel`) and its own empty text (`emptyMessage`), all from the model's `getListViewSettings`. A `primary` action whose `nextStep` returns a label gets its own button beside the menu.
- Dashboard cards extend `src/pages/Dashboard/BaseDashboardChart.vue` (the `period` prop, `loadData` around their own `setData`, `cardClass` for phones) and show `ChartLoadError` on a failed load.
- Charts come from `frappe-ui/charts`; check that frappe-ui 1.0.0 has a prop before you use it, since `develop` is on a newer frappe-ui.
- Styling is Tailwind with the frappe-ui preset; use logical (RTL safe) classes from `tailwindcss-rtl`.
- Translate with the `t` tag at runtime, never in module level constants (they run before translations load).
- Docs links go through `src/utils/docs.ts`, never a hand built URL. A screen sets `docsPathRef` from `docsPathMap` in `activated` and clears it in `deactivated`; an overlay over a screen (the Settings dialog) uses `holdDocsPath`, so a screen that activates under it can't take over (spec 0015 AC-2, AC-7).
- The Import Wizard writes Int, Float and Currency cells with `getImportNumberText` in `src/utils/precision.ts`, in the user's import number format (`boot.books.number_format`, not `sysdefaults.number_format`). The site's control site import uses the same rule, checked by the shared `frappe_books/tests/import_csv_cases.json` (spec 0025 AC-17).
- Usage events go through `track` in `src/utils/analytics.ts`, never `posthog-js` directly, and carry only kinds (the schema name, counts), never a record name, customer, amount or URL with an id; pageviews send the route template, and `scrubEvent` rewrites URLs and error messages before they leave the browser (spec 0027 AC-6, AC-7).
- The POS sells under the profile from `currentPOSProfile()` in `src/utils/posProfiles.ts` (null is the default counter) and sends it as `pos_profile` on shifts, invoices and the POS read calls; the pick is kept per user in browser storage (`books:pos-profile:<user>`) and the server checks it (spec 0028 AC-3, AC-4).
- POS discounts: the line and sale sheets share `src/components/POS/DiscountEditor.vue`, with the rules in `src/utils/posDiscounts.ts`. Whether a cart is above a limit comes from the server's `discount_limit_message`; never work it out in the client. Only the open POS may take a sale discount off by itself (`usePOSSaleDiscount`), never the Sales Invoice form. Show a sale's money with `formatSaleMoney`, since the sale can be in another currency (spec 0050).
- On a phone, the bottom tabs, the menu sheet and the report switcher read one sidebar, built when `MobileDesk.vue` mounts (`usePhoneSidebar`), so a setting that changes the sidebar shows there after a reload. `src/mobile/tabGroups.ts` picks the tabs from it and never reads a setting or a right itself (spec 0049).
- A location field, column or filter shows only while `locationTrackingOn()` is true. It reads Accounting Settings, so the screens follow a save without a reload. A table column that a setting turns off goes in the model's `hiddenTableFields()`. The dashboard location pick is kept per user in browser storage (`books:dashboard-location:<user>`) (spec 0029).
- Import with the path aliases (`fyo/`, `src/`, `models/`, `utils/`, `reports/`, `schemas/`), not long relative paths.
- Components are PascalCase `.vue`; utils camelCase `.ts`; tests kebab case `*.test.mjs` and `*.spec.ts`.

## Gotchas

- A save waits for a running preview; in node tests call `await doc.whenFilled()` before asserting server filled values.
- `fyo/core/types.ts` and `schemas/types.ts` are only shared types now. The old camelCase bridge they belonged to is gone; do not rebuild it.
- Node tests load TypeScript through esbuild (`tests/helpers/fyo.mjs`), so run `yarn install` first.
- Prettier and ESLint pre-commit hooks run from `frontend/node_modules`, so they fail until it is installed.
- Run the guard tests (`settings-readers`, `settings-models`, `link-create`) after a merge from another branch.
- `tests/docs_pages.json` lists the `rarebooks-site` docs pages that `docsPathMap` may point at. Update it when a docs page there is added, renamed or removed; the drift check against `../rarebooks-site` runs only when that checkout sits next to this repo, so CI skips it (spec 0015 AC-8).
- frappe-ui's `text-<size>` classes set their own font weight (420), which beats `font-semibold`. Use the combined `text-<size>-semibold` (or `-medium`, `-bold`) class instead.
- Every tawk.to `setAttributes` call must carry the signed visitor identity (`hash` included): with Secure Mode on, tawk.to answers `UNAUTHORIZED_API_CALL` to one without it (spec 0009 AC-5).
- /books usually runs at `/books`, outside the service worker's `/books/` scope, so the worker doesn't control the page: `navigator.serviceWorker.ready` never resolves there and the worker can't `navigate()` it. Wait on the registration itself, and have the worker `postMessage` the page instead (spec 0026 AC-11).
- Headless Chromium's old mode reports notification permission as denied and refuses every notification. Push browser tests stub the permission, and the service worker test launches `chromium.launch({ channel: 'chromium' })` (the new headless mode).

## Agent skills

- [vue-best-practices](../.agents/skills/vue-best-practices/): `vuejs-ai/skills`, Vue 3 patterns
- [vue-router-best-practices](../.agents/skills/vue-router-best-practices/): `vuejs-ai/skills`, vue-router 4
- [vite](../.agents/skills/vite/): `antfu/skills`, Vite config and usage (this app is on Vite 5, so ignore Vite 8 only advice)
- [tailwindcss](../.agents/skills/tailwindcss/): `hairyf/skills`, Tailwind (this app is on v3, so ignore v4 only advice)
- [playwright-best-practices](../.agents/skills/playwright-best-practices/): `currents-dev/playwright-best-practices-skill`, writing tests in `tests/ui/`
- [playwright-cli](../.agents/skills/playwright-cli/): `microsoft/playwright-cli`, driving Playwright from the command line

_Drafted by /audit from the repo, worth a quick human pass. Edit freely: once a line stops matching this draft, later runs treat it as curated and will flag rather than overwrite it._
