# Verify: Swahili everywhere on /books · spec 0033 · updated 2026-12-07
_Steps derived from spec 0033 acceptance criteria. `/check verify` runs these; `/test` locks the durable ones._

Milestone 1 (the thin thread, build plan steps 1 and 2), build plan step 3 (the locked site) and build plan step 4 (the setup wizard select) are built. Steps for later milestones are marked **pending** and stay unticked until those milestones land.

## UI / manual
- [ ] As a Books Cashier on a phone (390 wide), open the app menu (Menu, then the company name), open Language → every enabled Language row is listed by its own name, sorted, English included, regional codes too (Português Brasileiro for `pt-BR`), Kiswahili with a "Draft" badge, the current one marked → AC-1, AC-2, AC-4
- [ ] Pick Kiswahili → the page reloads on the same route in Swahili; the menu item now reads "Lugha" and the badge "Rasimu" → AC-1, AC-4
- [ ] Do the same as a Books Manager and a Books User on desktop → each can switch; another user's language is unchanged → AC-1, AC-5
- [ ] With a second /books tab open on another route, switch in the first → the second reloads on its own route in the new language → AC-6
- [ ] Type into a new Party form, then pick a language in that tab → "You have unsaved changes. Switch language and lose them?" shows; Cancel keeps the text and saves nothing → AC-1a
- [ ] Type into a form in tab B, then **really switch** (headed browser, click tab A) and pick a language there → tab B does not reload; save the form in B → B reloads in the new language. (The browser test fakes the tab switch with `blur()`; this checks that a real tab switch commits the typed value.) → AC-1a, AC-6
- [ ] With items in a POS cart in tab B, switch language in tab A → B waits until the cart is held, paid or discarded → AC-1a
- [ ] Go offline (DevTools) and pick a language → a toast "Your language could not be changed. Check your connection and try again." shows; nothing reloads; the language is unchanged → AC-7
- [ ] Double tap a language quickly → one `set_my_language` request in the Network tab; the items are disabled while it runs → AC-7
- [ ] Note a price on POS and an invoice's date and amount in English, switch to Kiswahili → the same text, the same direction (`dir`) → AC-9
- [ ] As a System Manager in the desk, disable French while a user has it → that user's menu still marks Français but it can't be picked; another user's menu no longer lists it on their next page load → AC-3
- [ ] On a locked hosted site (`bench --site <site> execute frappe_books.tests.subscription.set_hosted_phase --kwargs '{"phase": "locked"}'`), sign in as a Books Cashier and pick Kiswahili → the save succeeds, the page reloads with the lock notice in Swahili; a books write is still refused → AC-5

## Commands
- [ ] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_language` → 13 tests OK → AC-1, AC-2, AC-3, AC-4, AC-5, AC-8, AC-9
- [ ] `cd frontend && node --test tests/language.test.mjs tests/app-menu.test.mjs` → all pass → AC-1, AC-1a, AC-2, AC-3, AC-4, AC-6, AC-7
- [ ] `cd frontend && yarn test:ui tests/ui/language-picker.spec.ts` (site served, built) → 4 pass → AC-1, AC-1a, AC-5, AC-6, AC-7, AC-9
- [ ] `cd frontend && yarn test:ui tests/ui/pos-layout.spec.ts -g "language switch"` → passes → AC-1a
- [ ] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_subscription_lock` → 12 tests OK, including `test_a_user_can_change_their_own_language_on_a_locked_site` and the allowlist test with `set_my_language` → AC-5
- [ ] `bench --site <site> migrate`, then `select name, enabled, date_format, time_format, number_format, first_day_of_the_week from tabLanguage where name='sw'` → enabled 1, all four blank; migrate again → still enabled, patch not run again → AC-8
- [ ] On a fresh `bench new-site` with frappe_books installed → `sw` enabled with blank formats → AC-8
- [ ] Disable `sw` in the desk, run `bench migrate` → it stays disabled → AC-8
- [ ] `grep -c 'msgctxt "language picker"' frappe_books/locale/sw.po` → 1, with its own msgstr; every new string of this milestone has a Swahili msgstr → AC-4, AC-17

## Value sourcing
- [ ] Language list: equals `select name from tabLanguage where enabled=1` plus the user's disabled current one, regional codes (pt-BR, sr-CS, zh-TW) included → AC-2, AC-3
- [ ] Name shown: each option shows `language_name` untranslated (Français stays Français in Swahili) → AC-2
- [ ] Current language: set `User.language` to `fr` in the desk → after reload the picker marks Français; clear it → falls back to System Settings `en` → AC-1
- [ ] Draft badge: only codes in `DRAFT_LANGUAGES` (`sw`) show it → AC-4
- [ ] Whether an option can be picked: a disabled current language is shown but disabled; calling `set_my_language` with it is refused → AC-3, AC-5
- [ ] Who is changed: the request body has only `language`; adding `user` changes nothing but the caller → AC-5
- [ ] Reload lands on the current URL (try a deep list route with filters) → AC-1
- [ ] Other tabs: only /books tabs in the same browser reload; another browser stays → AC-6
- [ ] Unsaved work: an untouched new form does not ask; an edited one, a saved form with edits, and a POS cart with items do → AC-1a
- [ ] Value stored: picking English stores `en`, never empty → AC-1
- [ ] Translated strings: a site Translation row for "Language" in `sw` beats `sw.po` after reload → AC-10 (pending, milestone 3)
- [ ] Numbers and dates: change Books System Settings `locale` → formats follow it in both languages → AC-9
- [ ] Text direction: follows boot `layout_direction`, unchanged by the pick → AC-9
- [ ] Month names in the picker, a list date and a chart axis follow the user's language (Kiswahili shows "Mac"), not the site `locale`; the week still starts on Sunday → AC-18, AC-9 (pending, build step 5a)
- [ ] frappe-ui fixed strings from `window.__` → AC-11 (pending, milestone 2)
- [ ] Prints follow the printing user's language unless a print language is set → AC-13 (pending, milestone 3)
- [ ] Push in each recipient's `User.language` → AC-13 (pending, milestone 3)
- [ ] Review sheet `where` from the walk's record → AC-15 (pending, milestone 4)

## Build step 4: setup wizard Language select
_The test site is set up already; to see the wizard, use a fresh site, or answer the Books Accounting Settings read with `setup_complete: 0` as `tests/ui/setup-wizard-language.spec.ts` does._
- [ ] Open the wizard as the owner (a hosted sign up owner holds Books Manager and System Manager), on desktop and at phone width → a Language select sits first (phones: on step 1), on the user's current language, else English → AC-12
- [ ] Open the select → the same languages as the app menu, by their own names, Kiswahili as "Kiswahili · Draft"; a disabled language shows only while it is the user's own → AC-2, AC-4, AC-12
- [ ] Pick Kiswahili → the wizard reloads with "Sanidi taasisi yako" as its heading; the owner's `User.language` is `sw`; System Settings `language` is still `en` → AC-5, AC-12
- [ ] Type a Company Name, then pick a language → "You have unsaved changes. Switch language and lose them?" shows; Cancel keeps the text and saves nothing → AC-1a, AC-12
- [ ] On a fresh site, finish the whole setup in Swahili → System Settings `language` is `en`; the chart accounts keep their English names (Debtors, not Wadaiwa) → AC-12
- [ ] `bench --site <site> run-tests --app frappe_books --module frappe_books.frappe_books.doctype.books_setup_wizard.test_books_setup_wizard` → 22 tests OK, including `test_setup_in_swahili_keeps_the_site_and_its_records_in_english` (needs `bench build`, which compiles `sw.mo`) → AC-12
- [ ] `cd frontend && node --test tests/language.test.mjs` → the two setup wizard option tests pass → AC-2, AC-4, AC-12
- [ ] `cd frontend && yarn test:ui tests/ui/setup-wizard-language.spec.ts` (site served, built) → 3 pass → AC-1a, AC-5, AC-12
- [ ] Value sourcing, wizard list: the select's options equal the app menu's → AC-2, AC-12
- [ ] Value sourcing, wizard default: set `User.language` to `fr`, reload → the select shows Français; clear it → English → AC-12
- [ ] Value sourcing, setup language: `complete_frappe_setup` still passes `"language": "English"` (`frappe_books/setup_service.py`) → AC-12

## Build step 5: frappe-ui fixed strings
- [ ] As a Kiswahili user, open a Date field's picker → the button reads "Leo", the empty field reads "Chagua tarehe"; a Datetime field's picker reads "Sasa" and "Chagua saa" → AC-11
- [ ] Open any dialog with a close button → it reads "Funga"; open a Select with no value → "Chagua chaguo"; search a Combobox for nonsense → "Hakuna matokeo" → AC-11
- [ ] Delete a record (the `dialog.confirm` path) → the buttons read in Swahili ("Futa", "Ghairi") → AC-11
- [ ] Open a dashboard chart with no data → "Hakuna data ya kuonyesha" → AC-11
- [ ] Switch back to English → every string above is English again → AC-11
- [ ] Month names and weekday letters moved to AC-18; see build step 5a
- [ ] `cd frontend && node --test tests/frappe-ui-translations.test.mjs` → 5 pass (version pin, every patched file patched, `__` rules) → AC-11
- [ ] `cd frontend && rm -rf node_modules/frappe-ui && yarn install --frozen-lockfile --check-files` → the log shows `frappe-ui@1.0.0 ✔` → AC-11
- [ ] Value sourcing, frappe-ui strings: in the browser console of a Kiswahili session, `window.__('Select date')` gives "Chagua tarehe" (from `translations/sw.csv`) and `window.__('Close')` gives "Funga" (from `sw.po`), so both files reach boot `__messages` → AC-11

## Build step 5a: month and weekday names
- [ ] As a Kiswahili user, open a Date field's picker in March → the header reads "Mac 2026", the month list reads "Jan Feb Mac Apr Mei Jun Jul Ago Sep Okt Nov Des", the first column is Sunday with its reviewed header → AC-18
- [ ] A list with a Date column (default `date_format` `MMM d, y`) shows "Mac 5, 2026"; the dashboard chart axis shows Swahili months → AC-18
- [ ] Type "Mac 5, 2026", then "Mar 5, 2026", then "2026-03-05" → each picks 5 March → AC-18
- [ ] Switch to English → the picker, list and chart read exactly as before this change → AC-18, AC-9
- [ ] With an Arabic user (if `ar` is enabled), dates keep Latin digits → AC-18, AC-9
- [ ] Print a Sales Invoice as the Kiswahili user → its dates show the same Swahili month names as the screen → AC-18, AC-13
- [ ] The picker's weekday row, as a Kiswahili user, reads the `sw.po` draft "Jpi Jtt Jnn Jtn Alh Iju Jmo" (shown uppercase by CSS), seven distinct headers; as an English user it reads "S M T W T F S" → AC-18
- [ ] As a Kiswahili user on a site whose `date_format` is numeric (for example `dd-MM-yyyy`), the dashboard AccountBalances "as of" date and a list date show day, month and year in the site's order, never luxon's own Swahili order → AC-9
- [ ] As a Kiswahili user, open POS with a shift opened today → "Shift opened" shows the time on the same 12 or 24 hour clock as for an English user in the same browser → AC-9
- [ ] On a phone, the dashboard chart axis reads "Mac" as a Kiswahili user and "Mar" as an English user (a phone's date field is the browser's own input, so its picker follows the browser) → AC-18

### Commands
- [ ] `cd frontend && node --test tests/date-names.test.mjs` → 6 pass (Swahili and English names, weekday row Sunday first, the three typed forms give 2026-03-05, Latin digits for `ar`, an unknown tag falls back to English) → AC-18, AC-9
- [ ] `cd frontend && node --test tests/frappe-ui-translations.test.mjs` → 7 pass, including "the calendar reads month and weekday names at render time" → AC-18
- [ ] `cd frontend && yarn test:ui tests/ui/date-names.spec.ts` → 3 pass (Kiswahili picker, English picker, phone chart axis); the spec puts Administrator's language and the site `date_format` back afterwards → AC-18
- [ ] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_translation_extractors` → pass, including `test_context_calls_become_messages_with_their_context` → AC-18, AC-17
- [ ] `grep -c 'weekday initial' frappe_books/locale/main.pot frappe_books/locale/sw.po` → 7 in each, every `sw.po` one with a non empty `msgstr` → AC-17, AC-18

### Value sourcing
- [ ] Month names: in a Kiswahili session's console, `new Intl.DateTimeFormat('sw-u-nu-latn', { month: 'short' }).format(new Date(Date.UTC(2026, 2, 15)))` gives "Mac", and the picker header and a list date agree with it; change the browser language to French and reload → still "Mac", not "mars" (names come from boot `lang`, never the browser) → AC-18
- [ ] Weekday headers: in that console, `window.__('S', null, 'weekday initial: Sunday')` gives "Jpi" and `window.__('S', null, 'weekday initial: Saturday')` gives "Jmo" (boot `__messages`, keyed `text:context`) → AC-18
- [ ] First day of the week: with the browser set to a Monday first locale, the grid still starts on Sunday for both languages → AC-18
- [ ] Prints: covered by the walk (build step 6), since print month names come from the server's `format_date` in `frappe.local.lang` → AC-18, AC-13

## Build steps 6 and 7: the Swahili walk and the review sheet
- [ ] `yarn build` and `bench build` (compiles `sw.mo`), then `BOOKS_FILTER_TEST_BENCH=<bench> BOOKS_FILTER_TEST_SITE=<site> yarn test:ui tests/ui/translation-walk.spec.ts` → 6 passed (Manager, User, Cashier on desktop and phone) → AC-14, AC-10, AC-13, AC-17
- [ ] Without the two variables the walk is skipped, not passed: the report says 6 skipped → AC-14 (runs in CI, which sets both)
- [ ] Break one string on purpose (empty the Swahili for "Save" in `sw.po`, recompile, reload): the walk fails naming "Save" and the route → AC-14
- [ ] The walk's refused saves: a new Journal Entry saved empty shows "Thamani inakosekana kwa …" (the form's check), and a new Item named "ZZT Walk Item" shows "Bidhaa ZZT Walk Item tayari ipo." (the server's `_()`, with the DocType named in Swahili) → AC-10, AC-14
- [ ] Prints: as a Kiswahili user open `/books/print/SalesInvoice/<seeded invoice>` and the seeded POS sale's print; headers ("Bidhaa", "Idadi"), totals and "Asante! Karibu tena." read in Swahili, item and customer names stay as stored → AC-13
- [ ] Report titles and field descriptions: Balance Sheet reads "Mizania" in the header and the phone report switcher; the Loyalty Program form's expiry field shows its Swahili description → AC-10
- [ ] A full run rewrites `frontend/tests/ui/fixtures/translation-where.json`; a run filtered with `-g` leaves it untouched → AC-15
- [ ] `bench --site <site> execute frappe_books.translation_review.export_sheet --kwargs "{'path': '/tmp/sheet.csv'}"` → returns the row count; columns `file,source,context,draft,where,fix,note`; "Save" has `where` filled from the walk → AC-15
- [ ] Apply that sheet unchanged → `{"changed": 0}` and `git diff` shows nothing → AC-15
- [ ] Fill two `fix` cells (one `sw.po` row, one `sw.csv` row) and apply → `{"changed": 2}`, each file changed only on that string → AC-15
- [ ] Give one fix a different placeholder ("Kr." for "Cr. {0}") and apply → refused, naming the row, and neither file changes → AC-15
- [ ] `bench --site <site> run-tests --module frappe_books.tests.test_translation_files` and `--module frappe_books.tests.test_translation_review` → all pass → AC-10, AC-15, AC-17

## Acceptance-criteria coverage
- AC-1 … picker steps, Commands 1 to 3, Value sourcing current, stored, reload
- AC-1a … the three unsaved work steps, pos-layout command
- AC-2 … picker list step, list and name rows
- AC-3 … desk disable step, pickability row
- AC-4 … badge in the picker steps, `msgctxt` command
- AC-5 … role steps, locked site step and its lock test command, who is changed row
- AC-6 … second tab steps, other tabs row
- AC-7 … offline and double tap steps
- AC-8 … migrate, fresh site and disable commands
- AC-9 … price and date step, format and direction rows
- AC-11 … the build step 5 section
- AC-18 … the build step 5a section, its Commands and Value sourcing steps
- AC-12 … the build step 4 section
- AC-17 … `sw.po` command (this milestone's strings)
- AC-10, AC-13, AC-14 … the build steps 6 and 7 section (the walk, the refused saves, prints)
- AC-15 … the build steps 6 and 7 section (export, apply, refusal)
- AC-16 … pending (the native review, build step 8)
