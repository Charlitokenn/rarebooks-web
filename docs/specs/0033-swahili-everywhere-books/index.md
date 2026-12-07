# 0033. Swahili everywhere on /books

**Date**: 2026-12-07 (updated 2026-12-07: regional codes, no offline queue, locked site may switch; month and weekday names follow the user's language)
**Status**: In Progress

Decision history: [rationale.md](rationale.md).

## Summary

Every user of /books can pick their own language from the app menu (the menu behind their avatar, which every role can open on desktop and phone), and the page reloads in that language. Swahili is turned on for every site, new and existing, with no manual step, and the other languages a site has enabled can be picked too. English stays the site default. Frappe ships no Swahili, so the Swahili for the Frappe core strings /books shows ships in our own app, in a file kept apart from the Books translations. A test walks every screen in Swahili and fails on any English left. Until a native Tanzanian Swahili speaker has reviewed the strings through a sheet we export and import back, Swahili carries a "Draft" tag in the picker, and the feature is not done.

## Requirements

**User stories**:
- As a Books Cashier in Tanzania, I want /books in Swahili, so I can sell without fighting English words.
- As any /books user (Manager, User or Cashier), I want to pick my own language from the app menu on my phone, so I don't need the desk or a Manager.
- As a shop owner setting up a new site, I want to choose Swahili before I start the setup wizard, so setup is in my language too.
- As a Books Manager, I want my staff to choose their own language without changing mine or the site's, so each person works in the language they read best.
- As the product owner, I want a native speaker to review the machine draft in a plain sheet, so the Swahili reads naturally before we call it done.

**Acceptance criteria**:
- **AC-1**: The app menu (`getAppMenuItems` in `src/utils/appMenu.ts`) has a "Language" item for every role that can open /books, on desktop and phone. It opens a list of languages, with the current one marked. Picking a different one saves it for the signed in user, then reloads the page on the same route. After the reload, every /books screen reads in that language. The code picked is stored as is, `en` included (never left empty), so a later change of the site default doesn't move the user. Which languages are offered is AC-2's rule.
- **AC-1a**: When the tab has unsaved work (a dirty form, or a POS cart with items), picking a language first asks "You have unsaved changes. Switch language and lose them?" (translated). Cancel keeps everything and saves nothing. Another tab with unsaved work does not reload at once: it reloads when that work is saved or cleared. /books has no POS offline queue today; any later screen or store that holds work a reload would lose (an offline queue included) registers itself through `registerUnsavedWork()`, so this guard covers it with no change to the picker.
- **AC-2**: The picker lists every enabled Language row by its `language_name` (for example "Kiswahili", "Français"), sorted by that name, with English included. Regional codes are listed like any other row (Frappe enables `pt-BR`, `sr-CS` and `zh-TW` by default); nothing is filtered by the shape of the code. A regional code gets its base language's strings wherever it has none of its own, through Frappe's parent language fallback (`get_parent_language` in `frappe/translate.py`). Swahili is enabled on every site, so it is always listed.
- **AC-3**: The user's current language is marked in the list even when a Manager has since disabled it. A disabled language can't be picked again, by the picker or the server. Disabling a language never changes any user's `User.language`; those users keep it until they switch. Enabling or disabling a Language clears every user's cached boot (a `doc_events` `on_update` hook on Language calling `frappe.clear_cache()`), so each user's list is current on their next page load.
- **AC-4**: While a language is in `DRAFT_LANGUAGES`, the picker shows a translated "Draft" badge next to its name, translated with its own context (`language picker`) so it never shares a translation with the document status "Draft". Swahili starts in that set and leaves it only when the reviewed sheet is applied (AC-15).
- **AC-5**: Saving changes only the signed in user's own `User.language`. The method takes no user argument, refuses Guest, and refuses a language that doesn't exist or isn't enabled with "{0} is not an enabled language." (translated). Every role with /books access (`has_app_permission`) may call it, including Books Cashier, who can't write User rows directly. It works on a locked hosted site too: `frappe_books.language.set_my_language` is in `ALLOWED_METHODS` in `frappe_books/subscription/lock.py` (spec 0005), so a user of a locked site can read the lock notice and the pay screen in their own language. It still writes only the caller's own User row, never books data.
- **AC-6**: After a change, every other /books tab open in the same browser reloads on its own route, so no tab shows two languages.
- **AC-7**: When the save fails (offline, server error, or a refused language), the user sees the error as a toast, their language stays as it was, and nothing reloads. While a save is running, the language items are disabled, so a double tap sends one request.
- **AC-8**: Swahili (`sw`) is enabled on every site with no manual step: `after_install` enables it on new sites (warm pool sites included), and a patch in `patches.txt` enables it on existing sites at `bench migrate`. Both create the `sw` row (`Kiswahili`) if it is missing. Each enables it once; nothing enables it again later, so a System Manager who disables it afterwards is respected. A later migrate never turns it off. Its `date_format`, `time_format`, `number_format` and `first_day_of_the_week` stay blank, and a test proves that enabling or saving the `sw` row never fills them (Frappe's `Language.on_update` copies those fields into the defaults of every user of that language). System Settings `language` is not changed by this feature.
- **AC-9**: Picking Swahili (or any language) changes no number, currency, date or time format and no text direction. The client keeps formatting from Books System Settings `locale` and `date_format`, and direction comes from boot `layout_direction` as today. Month and weekday names are words, not formats: they follow the user's language (AC-18). The order of day, month and year, the separators, the digits and the first day of the week do not change.
- **AC-10**: The Frappe core strings /books shows (core doctype labels and options, validation and permission errors, `msgprint` texts, desk strings reused in /books) have Swahili from `frappe_books/translations/sw.csv`. Regenerating `main.pot` and updating `sw.po` never drops them.
- **AC-11**: The fixed English inside the frappe-ui 1.0.0 components /books uses shows in the user's language: through translated props where the component accepts them (`placeholder`, `label` and the like), and through a `patch-package` patch that routes the rest through a global `__()` (DatePicker "Today", its year, shortcut and aria labels, Dialog "Close", "Select option", and any others the walk of AC-14 finds).
- **AC-12**: The setup wizard opens with a Language select (defaulting to the user's current language, else English), listing the same languages as AC-2. Picking one saves the signed in user's own `User.language` (the owner, or Administrator when they run setup) through the AC-5 method and reloads the wizard in it. `complete_frappe_setup` keeps passing `"language": "English"`, so System Settings `language` is still `en` after setup. Records that setup creates (accounts, item groups and other seed rows) keep their English names; they are data.
- **AC-13**: Printed views and PDFs render in the language of the user printing, unless a print language is set explicitly (the Print Format's `default_print_language` or a `_lang` passed to the print call), which keeps Frappe's precedence and wins. The test prints a Sales Invoice and a POS receipt with no print language set. Push notifications go out in each recipient's `User.language`, as spec 0026 already does. Both are covered by the walk of AC-14 or a test.
- **AC-14**: A Playwright walk signs in as a Books Manager, a Books User and a Books Cashier with Swahili, on desktop and on a phone, and opens every screen each can reach: dashboard, every list and form in the sidebar, every report, POS, the Import Wizard, Settings, the setup wizard, print views, the app menu, dialogs and an error from a refused save. It fails when the client `t` lookup recorded a miss, or when visible chrome text matches an English msgid. The matching rules:
  - Candidates are msgids of Frappe's or frappe_books' `main.pot` whose Swahili differs from the source (or that have no Swahili). Identical words such as "POS" and "PDF" are never flagged.
  - A msgid with `{0}` style placeholders becomes a pattern, each placeholder matching any text, and must match the whole text.
  - Scanned: visible text nodes, `placeholder`, `title` and `aria-label` (Playwright `isVisible`), excluding data areas: table and list cells' values, input values, and elements marked `data-books-data`.
  - Test data is seeded with names that start with `ZZT ` so it can't equal a msgid.
  - The allowlist (`frontend/tests/ui/fixtures/translation-allowlist.json`) is keyed by msgid plus route, with `*` for every route, and holds only brand names and true data.
  - The walk runs in CI against a built site (compiled `.mo`).
- **AC-15**: `bench --site <site> execute frappe_books.translation_review.export_sheet --kwargs "{'path': '<file>'}"` writes one CSV with a row per Swahili string from `sw.po` and `sw.csv`, keyed by (`source`, `context`): `file`, `source`, `context`, `draft`, `where` (the routes it shows on, from the committed `frontend/tests/ui/fixtures/translation-where.json` that the walk rewrites, empty for a string not seen), `fix` and `note`. `apply_sheet` with the same arguments writes every non empty `fix` back to the file the row came from, refuses the whole sheet if any fix's `{0}` placeholders don't match its source, and reports rows changed. Applying the reviewed sheet removes `sw` from `DRAFT_LANGUAGES` in the same commit.
- **AC-16**: The feature is done only after a native Tanzanian Swahili speaker has reviewed the whole sheet and it has been applied (AC-15). Code can merge and deploy before that, with Swahili marked Draft.
- **AC-17**: Every new user facing string this feature adds is translated at runtime (`t` in TS and Vue, `_()` in Python), is in `main.pot`, and has Swahili in `sw.po`.
- **AC-18**: Month and weekday names in /books follow the signed in user's language (boot `lang`), never the site `locale` or the browser. This covers the DatePicker, DateRangePicker and DateTimePicker (the month and year header, the month list and the weekday column headers) and every date /books displays through luxon (Date and Datetime values in lists, forms and reports, chart axes, the AccountBalances "as of" date). The rules:
  - Month names come from `Intl.DateTimeFormat(<lang>-u-nu-latn, { month: 'short' })` (and `'long'` where a long name shows). For Swahili that is "Jan Feb Mac Apr Mei Jun Jul Ago Sep Okt Nov Des". A language Intl doesn't know falls back to English names; nothing errors.
  - The seven weekday column headers are `__()` strings, Sunday first, msgids "S M T W T F S" with one context per day (`weekday initial: Sunday` … `weekday initial: Saturday`), so the two "S" and two "T" never share a translation. Their Swahili is a machine draft in `sw.po` that the native reviewer settles through the sheet (AC-15, AC-16).
  - The week starts on Sunday in every language, as today. No locale (dayjs `sw`, Intl `sw-TZ`, both Monday first) may move the grid.
  - Digits stay Latin in every language (luxon `defaultNumberingSystem` `latn`), so an Arabic speaker's dates keep the digits AC-9 promises.
  - A date typed into a picker parses when it uses the shown language's month names ("Mac 5, 2026"), English month names ("Mar 5, 2026"), or numbers, and gives the same date in each case.
  - Picking a language changes the names after the reload (AC-1) and nothing else: an English user sees exactly what they see today.

## Decision

**Chosen option**: Option 1, ship Swahili in `frappe_books` (Books strings in `locale/sw.po`, Frappe core strings in `translations/sw.csv`), enable the `sw` Language on every site by `after_install` and a patch, and let each user pick from the app menu through one whitelisted method that writes only their own `User.language`, then reload.

**Implementation skills**: `frappe-app-dev` (`.agents/skills/frappe-app-dev/`) · `frappe-code-review` (`frappe/skills`, `.agents/skills/frappe-code-review/`) · `code-style` (`frappe/skills`, `.agents/skills/code-style/`) · `vue-best-practices` (`vuejs-ai/skills`, `.agents/skills/vue-best-practices/`) · `playwright-best-practices` (`currents-dev/playwright-best-practices-skill`, `.agents/skills/playwright-best-practices/`) · `instrument-product-analytics` (`PostHog/skills`, `.agents/skills/instrument-product-analytics/`)

**Decisions made in design (RECOMMEND items)**:
- **Picker data in the boot**, as `boot.books.language` (`{current, options: [{code, name, enabled, draft}]}`), built by `frappe_books.language.boot_block`. The app menu needs it the moment it opens, with no request. Runner up: a call when the menu opens, which adds a wait and an offline failure for a list that changes only when a Manager enables a language.
- **One method, `frappe_books.language.set_my_language(language: str) -> None`**, which loads the session user's User and saves it with `ignore_permissions=True`. Saving through the document runs `User.on_update`, which clears that user's cache (boot and `get_user_lang`) and sets the per user locale defaults. On `frappe.TimestampMismatchError` (someone edited the same User in the desk at that moment) it reloads the User and saves once more. Runner up: `frappe.db.set_value` plus a manual `clear_cache(user=...)`, which skips Frappe's own locale default handling.
- **The list stays current through a hook**: `doc_events = {"Language": {"on_update": "frappe_books.language.on_language_update"}}` clears every user's cache (`frappe.clear_cache()`), because Frappe caches each user's boot and `Language.on_update` doesn't clear it. Runner up: fetch the list on menu open, which costs a request each time for a list that rarely changes.
- **Unsaved work guard** reuses what already knows: the form's dirty state and the POS cart, each registered through `registerUnsavedWork()`. One helper, `hasUnsavedWork()` in `src/utils/language.ts`, is asked before a switch and before another tab's reload. There is no POS offline queue yet; when one is built it registers itself the same way (AC-1a). Runner up: keep the offline queue in AC-1a as owed, which would leave AC-1a unverifiable until a separate feature lands.
- **Every enabled Language row is offered, regional codes included** (AC-2). The site's enabled list is the one rule, Frappe already falls back from `pt-BR` to `pt` for strings, and the built `boot_block` already does this. Runner up: offer only base codes, which hides languages a site enabled on purpose (Frappe enables `pt-BR`, `sr-CS` and `zh-TW` by default) and needs a filter nobody asked for.
- **A locked site may change language** (AC-5): `set_my_language` goes in the lock's `ALLOWED_METHODS` and in its allowlist test. Changing your own language is not bookkeeping, and a user who reads only Swahili must understand the lock notice and how to pay. Runner up: keep it refused with the lock notice, which keeps the allowlist smaller but leaves those users unable to read why the site is locked.
- **The draft marker is a code constant**, `DRAFT_LANGUAGES = frozenset({"sw"})` in `frappe_books/language.py`. It travels with the strings it describes, needs no migration, and the review commit drops it. Runner up: a site config key, which could differ between sites holding the same strings.
- **A global `__()` for frappe-ui**, set in `src/web/translations.ts` to the same map `t` reads (Frappe `{0}` placeholders), and `patch-package` (new dev dependency, `postinstall` in `frontend/package.json`) to wrap frappe-ui's fixed strings in it. Runner up: a Vite transform plugin that rewrites those literals, which hides the change outside `node_modules` diffs and breaks silently on upgrade.
- **Miss detection without production cost**: `t` records a miss only when `window.__booksTranslationMisses` is an array, which the Playwright walk sets with an init script. The server side check is the visible text match against both `main.pot` files, so a Frappe `_()` miss is caught where it shows. The allowlist lives at `frontend/tests/ui/fixtures/translation-allowlist.json`. Runner up: wrapping Frappe's `_()` in a test hook, which touches core code paths for a test.
- **Other tabs reload through a `BroadcastChannel('books-language')`** message, posted after a successful save and handled in `src/web/main.ts`. Runner up: a `storage` event, which needs a throwaway localStorage write.
- **Review commands live in `frappe_books/translation_review.py`** (`export_sheet`, `apply_sheet`), run with `bench execute`, not whitelisted. `where` comes from the walk's record of screen to string (written to `frontend/tests/ui/.translation-where.json` by the walk), else empty. Runner up: a standalone script, which can't reuse Frappe's Babel catalog helpers.
- **Month and weekday names from the user's language** (AC-18), set once at boot in `src/utils/dateNames.ts` from boot `lang`, so every screen agrees. Runner up: the site `locale` through Intl, which would force a whole site onto a Swahili locale (changing number formats for everyone) before any one user could see Swahili months, and breaks "each user picks their own".
- **Intl for months, `__()` for weekday headers.** CLDR's Swahili short months are right and need no upkeep, and every other language gets its own for free. CLDR's Swahili narrow weekdays are "S M T W T F S" (they read as English, and nothing distinguishes them) and its short ones are whole words ("Jumapili"), too wide for a seven column grid, so those seven go to the reviewer. Runner up: `__()` for both, which puts 12 more strings per language in review and loses CLDR names for every language without a reviewer.
- **One custom dayjs locale, `books`**, built at boot from the English locale with `months`, `monthsShort` and `weekdaysMin` replaced (Intl months, `__()` weekdays) and `weekStart: 0`, then made the global dayjs locale through frappe-ui's exported `dayjs` (the same instance its pickers use). Its `monthsShort` makes the picker's strict parse accept "Mac"; frappe-ui's loose `dayjs(raw)` fallback still accepts "Mar". The `patch-package` patch changes the fixed `months` array in `DatePicker/utils.ts` and `WEEKDAYS` in `CalendarPanel.vue` to read `dayjs.monthsShort()` and `dayjs.weekdaysMin()`. Runner up: load dayjs's own `sw` locale, which ships per language files, sets `weekStart: 1` and brings weekday codes nobody has reviewed.
- **Luxon** gets `Settings.defaultLocale = lang` and `Settings.defaultNumberingSystem = 'latn'` in the same boot step. /books never parses with luxon `fromFormat`, so only display changes. Runner up: passing a locale at each `toFormat` call, which misses the next call someone adds.
- **Analytics**: `track('language_changed', { language: code })` after a successful save. A language code is a kind, not personal data (spec 0027 AC-6).

## Rationale

Reasoning and options: see [rationale.md](rationale.md).

## Feature design

**Data model sketch** (no new doctype and no new field):

| Record | Field | Rule |
|---|---|---|
| Language `sw` (Frappe) | `enabled` | Set to 1 by `after_install` and patch `frappe_books.patches.enable_swahili`. Migrate's `sync_languages` only inserts missing rows, so it never resets it |
| Language `sw` | `date_format`, `time_format`, `number_format`, `first_day_of_the_week` | Left blank (AC-8, AC-9) |
| User (Frappe) | `language` (Link to Language, may be empty) | Written only by `set_my_language`, for the session user. Empty means the site default |
| System Settings (Frappe) | `language` | Stays `en`; setup still passes English |
| File `frappe_books/locale/sw.po` | Books strings, built from `main.pot` | Updated with Frappe's gettext tools |
| File `frappe_books/translations/sw.csv` | Frappe core strings /books shows, `source,translation[,context]` | Hand kept; never touched by pot regeneration |

**State transitions**: a language is Draft while its code is in `DRAFT_LANGUAGES`, then Reviewed once the sheet is applied (AC-15). A user's language moves only when that user saves it.

**API surface** (whitelisted Python keeps type annotations):

| Method | HTTP | Inputs | Output | Who | Errors |
|---|---|---|---|---|---|
| `frappe_books.language.set_my_language` | POST | `language: str` (req, a Language name) | none; the client reloads | any signed in user with /books access, on a locked site too | `PermissionError` for Guest or no /books access; `ValidationError` "{0} is not an enabled language." |
| `frappe_books.language.boot_block` | via `extend_bootinfo` | none | `{current, options: [{code, name, enabled, draft}]}` | the booting user | none |
| `frappe_books.translation_review.export_sheet` | `bench execute` | `path: str` | CSV file | bench operator | none |
| `frappe_books.translation_review.apply_sheet` | `bench execute` | `path: str` | rows changed | bench operator | refuses the sheet on a placeholder mismatch, naming the rows |

**Value sourcing**:

| Action | Value | Source |
|---|---|---|
| App menu, setup wizard | Language list | `boot.books.language.options`: Language rows with `enabled = 1`, plus the user's current one if disabled, sorted by `language_name` |
| App menu | Name shown | `Language.language_name` (each language names itself, so it is not translated) |
| App menu | Current language | `boot.books.language.current` = `frappe.local.lang` at boot (Frappe's `get_user_lang`: User.language, else System Settings, else `en`) |
| App menu | Draft badge | `code in DRAFT_LANGUAGES` in `frappe_books/language.py` |
| App menu | Whether an option can be picked | `options[].enabled` |
| Save | Who is changed | `frappe.session.user`, never a parameter |
| Reload | Where it lands | `location.reload()`, which keeps the current URL and route |
| Other tabs | Which tabs reload | every /books page listening on `BroadcastChannel('books-language')` in this browser |
| Every screen | Translated strings | Frappe boot `__messages` = `get_all_translations(lang)`, merging each app's `translations/<lang>.csv` and compiled `.mo`, frappe first, then frappe_books (so ours beat Frappe's), then the site's own Translation rows on top (a site's desk edits beat both files) |
| Switch, other tab reload | Whether there is unsaved work | `hasUnsavedWork()`: every check registered through `registerUnsavedWork()` (today the open form's dirty state and the POS cart) |
| Save | Value stored | the code picked, `en` included |
| frappe-ui fixed strings | Translation | `window.__`, set from the same map in `src/web/translations.ts` |
| Numbers, dates | Format | Books System Settings `locale` and `date_format` (unchanged) |
| Text direction | `dir` | boot `layout_direction` (unchanged) |
| Prints | Language | an explicit print language if set (Print Format `default_print_language`, or `_lang`), else the printing user's request language (`frappe.local.lang`) |
| DatePicker and luxon dates | Month names | `Intl.DateTimeFormat(<boot lang>-u-nu-latn, { month })`, through the `books` dayjs locale and luxon `Settings.defaultLocale` set in `src/utils/dateNames.ts` (AC-18) |
| DatePicker | Weekday headers | `__('S', null, 'weekday initial: Sunday')` and the six others, from boot `__messages` (`sw.po`) |
| DatePicker | First day of the week | fixed Sunday (`weekStart: 0`), not from any locale |
| Prints | Month names | Frappe's `format_date`, which already formats with babel in `frappe.local.lang` (the printing user's language), so prints and screens agree |
| Push | Language | each recipient's `User.language` (`notifications/sending.py`, unchanged) |
| Review sheet | `where` | the walk's screen to string record, else empty |

**Key invariants**:
- A user's `User.language` changes only by that user's own request (or a System Manager in the desk, as today).
- `sw` stays enabled on every site after any migrate.
- Picking a language never changes formats, digits, the first day of the week, direction, the site default or any stored record name. It changes words only, month and weekday names included.
- `sw.csv` holds only msgids that are not in frappe_books' `main.pot`, so each string has one home. The walk test checks this.
- Every `{n}` placeholder in a translation matches its source (checked by `apply_sheet` and by a Python test over both files).

**Security model**: `set_my_language` checks `has_app_permission()` and refuses Guest, writes only `frappe.session.user`, and accepts only an enabled Language. It is the one /books method added to the lock's `ALLOWED_METHODS`; on a locked site it runs in a normal transaction, so the lock's guard does not apply to it, and its own checks are the only gate. Enabling or disabling languages stays with System Manager in the desk. The review commands are bench only and never whitelisted. No personal data is involved; the analytics event carries only the code.

**Configuration required**: none (no keys, secrets or site config). New dev dependency `patch-package` in `frontend/`.

**Critical test scenarios**:
- Happy path: a Cashier on a phone opens the app menu, picks Kiswahili, the page reloads on the POS route in Swahili, and a second tab reloads too. Verifies **AC-1**, **AC-6**.
- Unsaved work: with items in the POS cart, picking a language asks first; Cancel keeps the cart. A second tab with a dirty form waits until it is saved. Verifies **AC-1a**.
- Stale list: a System Manager enables a language; another user's next page load lists it. Verifies **AC-3**.
- Permission: a call naming another user is impossible (no argument); Guest gets `PermissionError`; a disabled or unknown language gets the translated error. Verifies **AC-5**, **AC-3**.
- Locked site: on a locked hosted site a Cashier picks Kiswahili; the save succeeds, the page reloads with the lock notice in Swahili, and a books write in the same session is still refused. Verifies **AC-5**.
- Regional code: with `pt-BR` enabled, it is listed by its own name; a user who picks it sees the `pt` strings. Verifies **AC-2**.
- Failure: the save request fails offline; a toast shows, nothing reloads, the language is unchanged. Verifies **AC-7**.
- Install and migrate: a fresh site and a migrated old site both list Kiswahili with blank formats; a second migrate leaves it enabled. Verifies **AC-8**.
- Formats: a sales invoice shows the same amounts and dates in English and Swahili. Verifies **AC-9**.
- The walk: every screen for every role, desktop and phone, has no unallowed English and no `t` miss. Verifies **AC-10**, **AC-11**, **AC-13**, **AC-14**.
- Setup: a new owner picks Kiswahili in the wizard, finishes in Swahili, and System Settings still reads `en`. Verifies **AC-12**.
- Month names: a Kiswahili user sees "Mac" in a picker header, a list's Date column (default `date_format` `MMM d, y`) and a chart axis; the grid still starts on Sunday with the reviewed weekday headers; typing "Mac 5, 2026", "Mar 5, 2026" or "2026-03-05" each picks 5 March. An English user sees today's text unchanged. Verifies **AC-18**, **AC-9**.
- Review round trip: export, change two fixes, apply; a placeholder mismatch refuses the whole sheet. Verifies **AC-15**.

## Build plan

Tracer Bullet: first a thin thread from the server to the menu to a reload in Swahili, then thicken coverage.

1. Thin thread, server: `frappe_books/language.py` with `DRAFT_LANGUAGES`, `boot_block` (added to `extend_bootinfo` as `books.language`), `set_my_language` (with the one retry) and the Language `on_update` hook; `enable_swahili()` (creates the row if missing, enables it) called from `after_install` and as patch `frappe_books.patches.enable_swahili` in `patches.txt`. Python tests for the rules, the refusals, Cashier access, the cache clear, and migrate leaving `sw` enabled with blank formats even after the row is saved. Satisfies **AC-1**, **AC-2**, **AC-3**, **AC-5**, **AC-8**.
2. Thin thread, client: the "Language" submenu in `src/utils/appMenu.ts` (same pattern as Theme), the Draft badge with its context, `hasUnsavedWork()` and the confirm, the save with disabled items while running, the error toast, `location.reload()`, the `BroadcastChannel` listener in `src/web/main.ts` (deferred while there is unsaved work), and the analytics event. Node tests for the menu items, and Playwright on desktop and phone for switch, unsaved work, other tab reload, failure and unchanged formats. Satisfies **AC-1**, **AC-1a**, **AC-4**, **AC-6**, **AC-7**, **AC-9**.
3. Locked site: add `frappe_books.language.set_my_language` to `ALLOWED_METHODS` in `frappe_books/subscription/lock.py` (the allowlist test picks it up), and a Python test that a locked site saves the caller's language while a books insert in the same request context is still refused. Satisfies **AC-5**.
4. Setup wizard: the Language select at the top of `src/pages/SetupWizard/SetupWizard.vue` using the boot list and the same method; Playwright for a full setup in Swahili with System Settings still `en` and seed names in English. Satisfies **AC-12**.
5. frappe-ui: `window.__` in `src/web/translations.ts`, translated props where components accept them, and the `patch-package` patch for frappe-ui 1.0.0 fixed strings, with a node test that fails if the patch no longer applies. Satisfies **AC-11**.
5a. Month and weekday names: `src/utils/dateNames.ts` (Intl month names, the seven weekday `__()` strings, the `books` dayjs locale, luxon `Settings`), called once in `src/web/main.ts` after translations load; extend the `patch-package` patch so frappe-ui's `months` and `WEEKDAYS` read the global dayjs locale; add the weekday msgids to `main.pot` and a draft to `sw.po`. Node tests for the names in `sw` and `en`, Sunday first, Latin digits for `ar`, and the three typed forms parsing to one date; Playwright on desktop and phone for the picker and a list date in Kiswahili and English. Satisfies **AC-18**, **AC-9**.
6. The walk: the `t` miss recorder, the allowlist, and `tests/ui/translation-walk.spec.ts` over every screen for the three roles on desktop and phone, writing the screen to string record. Add every core string it finds to `frappe_books/translations/sw.csv` and every Books string to `main.pot` and `sw.po` until it passes, including print views. Python test that both files have matching placeholders and no msgid in both. Satisfies **AC-10**, **AC-13**, **AC-14**, **AC-17**.
7. Review tooling: `frappe_books/translation_review.py` with `export_sheet` and `apply_sheet`, plus Python tests for the round trip and the placeholder refusal. Satisfies **AC-15**.
8. Native review: export the sheet, the reviewer fills `fix` and `note`, apply it, drop `sw` from `DRAFT_LANGUAGES`, run the walk again. Satisfies **AC-15**, **AC-16**.

## Migration plan

**Strategy**: no data migration beyond enabling one Language row.
**Phases**:
1. Deploy code and run `bench migrate`; the patch enables `sw`. Users see the Language item and nothing else changes until someone picks a language.
**Rollback**: revert the code. The `sw` row stays enabled, which is harmless (it only adds an option in the desk); users who picked Swahili keep it until they switch.
**Risks**: the frappe-ui patch fails to apply on a frappe-ui upgrade; the test in build task 5 catches it.

## Consequences

**Positive**:
- Tanzanian staff can use /books in their own language, chosen per person, on any device.
- Core strings ship with our app on every deploy, so no site depends on a desk edit or on Frappe's release timing.
- The walk keeps Swahili complete as screens change, instead of relying on someone noticing English.

**Negative / tradeoffs**:
- We own the Swahili for the core strings we show. A Frappe upgrade that rewords a core msgid brings that string back in English until the walk catches it and we add it to `sw.csv`.
- The `patch-package` patch ties us to frappe-ui 1.0.0's internals; each upgrade needs the patch redone.
- Other enabled languages are listed even where /books has few or no strings for them (bs, hr, my, nb, sr, th, zh-TW have no frappe_books `.po`), so those users see mostly English. Only Swahili is promised complete.
- The walk is long (three roles, two viewports, every screen) and adds CI time.
- A site's own Translation rows (desk edits) beat our files, so a site that edited a string keeps its own wording.
- Strings from `sw.po` need the compiled `.mo`; a deploy that skips `bench build` would show them in English with no error. The Follow-up adds a check after deploy.
- On one site, two users can see the same date with different month names ("Mar 5, 2026" and "Mac 5, 2026"). Screenshots and spoken references differ by person; the stored date never does.
- Swahili weekday headers stay a machine draft until the review, and the patch now also reaches into frappe-ui's calendar internals.
- Enabling or disabling a language clears every user's cached boot, so the next page load for everyone is a little slower. It is rare.
- Done waits on an outside person (the reviewer).

**Neutral**:
- Account and other seed names stay English on Swahili sites; owners can rename them.
- A language change always costs one page reload.

## Follow-up

- [ ] Find and engage the native Tanzanian Swahili reviewer (retail and accounting vocabulary), and give them the sheet and a short checklist (keep placeholders, keep brand names, prefer shop words). Needed for **AC-16**.
- [ ] Ask the reviewer to settle the seven weekday headers (context `weekday initial: …`) as one set, so they read as a row and stay distinct. Needed for **AC-18**, **AC-16**.
- [ ] User docs in `rarebooks-site`: a "Change your language" page, and a `docsPathMap` entry if the picker gets a help link (spec 0015).
- [ ] Consider contributing the core Swahili in `sw.csv` upstream to Frappe, which would let us shrink that file over time.
- [ ] The support chat widget per language (spec 0009 follow up) can now key off `User.language`.
- [ ] Push the local commits 29fb314 (the `sw.po` draft) and f430476 (the scope row) with this spec.
- [ ] A check after deploy that `get_all_translations("sw")` holds the Books strings (proves the `.mo` compiled).
