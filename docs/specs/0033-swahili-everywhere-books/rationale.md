# 0033. Swahili everywhere on /books: rationale

The decision record for [index.md](index.md). `/develop` builds from the index; this file explains why.

## Context

/books already translates at runtime. The page boots with Frappe's session boot, whose `__messages` is `get_all_translations(lang)` for the user's language, and `src/web/translations.ts` feeds that map to the `t` tag. `frappe_books/locale/` holds `.po` files for 20 languages, and a machine drafted `sw.po` (1,768 of 1,942 strings) was committed locally in 29fb314. What is missing is everything around the strings: a way for a user to choose a language inside /books, Swahili being selectable at all, and the strings /books shows that are not ours.

Four facts from Frappe 16.60.1 shape the problem. Frappe ships no Swahili (`frappe/locale` has no `sw.po`), and its `languages.csv` creates the `sw` Language row disabled. Frappe merges translations by msgid across installed apps in install order, frappe first, so any app can supply Swahili for a core string. `bench build` compiles every app's `.po` into `.mo`, and `bench migrate` only inserts missing Language rows, never resetting `enabled`. And only System Manager can write User rows, so a Books Cashier cannot change their own `User.language` through the normal API.

/books has two more constraints of its own. The Settings dialog opens only for users who can write Accounting Settings, and doesn't fit phones, while most cashiers work on phones. And frappe-ui 1.0.0 has no translation hook, so components like DatePicker print fixed English.

Without a decision, Swahili stays a file nobody can switch to, and a half done switch (Books strings in Swahili, core errors and date pickers in English) would look broken to the shops it is meant for. The feature also has a human dependency: the draft is machine made, and the scope requires a native speaker's review.

## Options considered

### Option 1: Ship everything in frappe_books, user picks in the app menu

Books strings stay in `locale/sw.po`; the Frappe core strings /books shows go in `translations/sw.csv`, which Frappe also merges and which pot regeneration never touches. `sw` is enabled by `after_install` and a patch. A whitelisted method writes the caller's own `User.language`; the app menu lists enabled languages and reloads after a save. A runtime walk finds what is still English.

**Pros**:
- Works on every site with no manual step, through the normal deploy (`bench build`, `bench migrate`).
- Every role can reach the picker on any device.
- Our app's install order means our Swahili beats Frappe's (a site's own Translation rows still beat both).

**Cons**:
- We maintain Swahili for core strings, and a Frappe reword reverts one to English until the walk catches it.
- frappe-ui needs a maintained patch.

### Option 2: Core strings in `sw.po` alongside the Books strings

Same as Option 1, but one file.

**Pros**:
- One file for the reviewer and one tool.

**Cons**:
- Core msgids aren't in frappe_books' `main.pot`, so the next update from the pot marks them obsolete and they stop compiling. Someone would have to remember to re-add them every time.

### Option 3: Translation records in each site's database

A patch inserts Frappe Translation rows for the core strings.

**Pros**:
- Editable in the desk, per site, with no deploy.

**Cons**:
- A patch runs once, so later fixes need new patches, and sites drift apart as people edit them.
- The strings aren't in version control next to the code that shows them.

### Option 4: Contribute Swahili upstream to Frappe and wait

**Pros**:
- No core strings to maintain ourselves in the long run.

**Cons**:
- We don't control when, or whether, it lands, and /books stays half English until then. It doesn't cover frappe-ui either.

## Rationale

The engineer chose Option 1, and it fits the forces. The merge order and the build and migrate behaviour mean a file in our app is the only home that reaches every site, survives every migrate, and needs no one to open the desk. Keeping core strings in `sw.csv` rather than `sw.po` (Option 2) removes the one way the routine pot update would quietly delete them. Option 3 trades version control for desk editing nobody asked for, and Option 4 can follow later as a Follow-up without blocking anything.

The picker goes in the app menu because that is the only place every role reaches on a phone today. Settings would have meant opening a Manager screen to cashiers and fixing its phone layout first. Saving through a method that loads and saves the caller's own User, rather than setting the column directly, keeps Frappe's own `on_update` work (cache clear, per user locale defaults) and keeps the rule "only your own language" on the server. A full reload, rather than switching live, is what makes every label right: many labels are translated when their module loads, and only a fresh boot replaces them.

English stays the site default, with Swahili and every other enabled language selectable, because nobody's screen should change without them choosing it. A runtime walk is the completeness check rather than hand picking from Frappe's 9,032 core msgids, since only the strings /books actually shows matter and only a walk sees strings built at run time. The review goes through a sheet because a reviewer in Tanzania can open a CSV in any spreadsheet tool, and a script can check placeholders before anything is written back.

## Month and weekday names (update 2026-12-07)

The first version of AC-9 said month and weekday names "follow the site `locale` as today". The code shows that was never true:

- frappe-ui 1.0.0 hardcodes them. `months` in `DatePicker/utils.ts` is a fixed English list ("Jan" to "Dec") and `WEEKDAYS` in `CalendarPanel.vue` is `['S', 'M', 'T', 'W', 'T', 'F', 'S']`. No locale reaches them.
- Luxon 2.5.2 is never given a locale, so every `MMM` in /books (the default Books `date_format` `MMM d, y`, chart axes `MMM yy`, AccountBalances `DATE_MED`) takes the browser's language, not Books `locale`.
- Prints already differ: Frappe's `format_date` formats with babel in `frappe.local.lang`, the printing user's language.

So a Swahili user saw English months in the picker, browser language months in lists, and Swahili months on prints, and the walk (AC-14) would have flagged the picker header.

**Options for whose language.** The user's language (chosen), the site `locale` through Intl, or leave the browser. The site `locale` defaults to `en-IN` and also sets number formats, so a Swahili month there means moving the whole site to a Swahili locale, which changes numbers for every user and contradicts "each user picks their own". The browser is not something a user sets in /books. The user's language also matches prints.

**Options for how.** Intl for months with `__()` for weekday headers (chosen), `__()` for both, Intl for both, or dayjs's own locale files. Checked on Node's ICU: `Intl.DateTimeFormat('sw', { month: 'short' })` gives "Jan Feb Mac Apr Mei Jun Jul Ago Sep Okt Nov Des", which matches dayjs's `sw` `monthsShort` and luxon's `setLocale('sw')`. Weekdays do not work through Intl: `weekday: 'narrow'` gives "S M T W T F S" (identical to English) and `'short'` gives full words ("Jumapili"). dayjs `sw` has `weekdaysMin` "J2 J3 J4 J5 Al Ij J1", but nobody has reviewed it, and the file also sets `weekStart: 1`. Seven reviewed `__()` strings are the smallest honest answer.

**Week start.** Intl `sw-TZ` and dayjs `sw` both start the week on Monday. Keeping Sunday holds AC-9 (a language changes words, not formats) and stops a locale from shifting the grid under a header that still starts on Sunday.

**Typed dates.** frappe-ui tries a strict parse with the display format, then `dayjs(raw)`. With the `books` dayjs locale holding Swahili `monthsShort`, the strict parse accepts "Mac"; the loose fallback (the JS Date parser) still accepts "Mar"; numbers parse as before. Users who type English keep working.

**Reach.** DatePicker only was rejected because a Swahili user would see "Mac" in the picker and "Mar" in the field beside it.

## Evidence from the bench (Frappe 16.60.1)

- `frappe/translate.py` `get_translations_from_apps`: for each installed app in order, merges `translations/<lang>.csv`, then the compiled `.mo`. `sites/apps.txt` order is frappe, frappe_books, rarebooks_control.
- `frappe/core/doctype/language/language.py` `sync_languages`: inserts only rows that don't exist. `languages.csv` row `sw,Kiswahili,0`; 18 languages are enabled by default (ar, bs, de, en, es, fa, fr, hr, my, nb, pt-BR, sr, sr-CS, sv, th, tr, zh, zh-TW).
- `frappe/commands/utils.py` `build`: calls `compile_translations` for each app.
- `frappe/core/doctype/user/user.py` `on_update`: calls `frappe.clear_cache(user=...)`, and on a language change copies the Language row's format fields into per user defaults (blank for `sw`). `user.json` grants write to System Manager only.
- `frappe/desk/page/setup_wizard/setup_wizard.py`: setup writes System Settings `language`, not the user's.
- `frontend/fyo/utils/format.ts` `getNumberFormatter`: locale from Books System Settings `locale`.
- `frappe_books/pwa/service_worker.js`: navigations are network first, so a reload always gets a fresh boot.
- `frappe_books/notifications/sending.py`: push already groups recipients by `User.language`.
- frappe-ui 1.0.0 source: `__(` appears only in `utils/markdown.ts`; DatePicker, Select, Combobox and Dialog carry fixed English. `DatePicker/utils.ts` `months` and `CalendarPanel.vue` `WEEKDAYS` are fixed English lists; the pickers format and parse through frappe-ui's exported `dayjs` (`utils/dayjs.ts`, `useDateCoercion` in `DatePicker/composables.ts`).
- `frappe/utils/data.py` `format_date`: `babel.dates.format_date(..., locale=frappe.local.lang)`, so prints name months in the printing user's language.
- `frontend/node_modules/luxon` 2.5.2: no `Settings.defaultLocale` is set anywhere in `frontend/src` or `frontend/fyo`, and nothing calls `fromFormat`.
