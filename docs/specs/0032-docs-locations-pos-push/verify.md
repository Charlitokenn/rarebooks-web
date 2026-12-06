# Verify: user docs for location tracking, POS profiles and push · spec 0032 · updated 2026-12-06 (all steps passed)
_Steps derived from spec 0032 acceptance criteria. `/check verify` runs these; `/test` locks the durable ones._

## UI / manual
- [x] On the local USD demo site with one location, turn on **Track income and expenses by location** in Settings > General → the message matches the Location Tracking page ("Add a second location..."); with two locations it saves → AC-1
- [x] With tracking on, check the P&L and General Ledger **Location** filter (All locations, each location, No location), the General Ledger Location column, the Location column on the Sales Invoice, Purchase Invoice and Expense lists, and the dashboard picker → each matches the page → AC-1
- [x] As a user listed on one location, open the Balance Sheet and Trial Balance → refused, and no Account balances card, as the page says → AC-1
- [x] Open each of the ten pages AC-2 names → each has a working link to `/settings/location-tracking/` → AC-2
- [x] On a two profile site, open POS as a manager → the **Choose a POS profile** dialog shows each profile's location and shift state, the header shows the profile name and **Switch profile**, one shift per profile, held sales filtered by profile, a return needs the current profile's open shift, and the shift lists filter by **POS Profile** → each matches the Point of Sale page → AC-3, AC-4
- [x] Read the whole Point of Sale page → no sentence says each user has their own shift, or contradicts spec 0028; a POS sale's location comes from its profile, with a link to Location Tracking → AC-4, AC-5
- [x] With placeholder push keys, open the app menu → **Turn on notifications** in the Help group, the toasts, **Turn off notifications**, and the Settings **Notifications** tab with four switches match the Notifications page → AC-6
- [x] Open an item with **Track Inventory** → **Reorder level** shows as the Items page says; the phone page links to Notifications → AC-7
- [x] Open Documentation from the Location form, a POS Profile and the Settings Notifications tab → each opens its own page on rarebooks.cc, never a fallback → AC-11

## Commands
- [x] `BOOKS_SHOTS_PASSWORD=... npm run screenshots:docs` on a freshly seeded `shots-usd.localhost` → makes Branch, Branch Counter and the user, turns tracking on, writes four PNGs; a second run creates nothing new → AC-8, AC-9
- [x] Same command without the `books_fcm_*` placeholders → three PNGs and a "Skipped" message for the Notifications shot → AC-10
- [x] `BOOKS_SHOTS_PASSWORD=x BOOKS_SHOTS_USD_URL=https://demo-us.rarebooks.cc npm run screenshots:docs` → refuses before signing in → AC-8
- [x] `file public/images/docs/*-v4.png` for the four new shots → each is 1600 x 1000, and each page's alt text says what it shows → AC-9
- [x] `cd frontend && node --test tests/docs-links.test.mjs tests/mapped-docs.test.mjs` (rarebooks-web, sibling rarebooks-site checked out) → all pass → AC-11
- [x] `npm run build && node scripts/docs-head-snapshot.mjs` (rarebooks-site) → the diff against `tests/docs/docs-head-snapshot.json` is empty; the committed diff only added the two new pages → AC-12
- [x] `npm test` and `npm run check` (rarebooks-site) → tests pass; check passes (the 11 older errors were cleared in rarebooks-site 5f8eef4 on 2026-12-05) → AC-12
- [x] `grep -n "Docs page for location tracking" docs/specs/0029-location-tracking-income-expenses/index.md` → ticked, pointing to spec 0032 → AC-13

- [x] With the three `books_fcm_*` placeholders set, `BOOKS_SHOTS_PASSWORD=... npm run screenshots:docs` on the local site → prints "Made the user docs.manager@example.test." on the first run and writes all four PNGs; the Notifications shot shows "Docs Manager" in the sidebar and the four switches → AC-8, AC-9, AC-10
- [x] Run it again → no "Made" or "Gave" lines, the same four PNGs → AC-8
- [x] Remove the placeholders and restart → three PNGs and "Skipped ...: push is not set up on this site." (the manager signs in first) → AC-10
- [x] Give `docs.manager@example.test` another password on the local site, run again → three PNGs and "Skipped ...: could not sign in as docs.manager@example.test (it may have another password)." → AC-10
- [x] Remove the Books Manager role from that user, run again → "Gave docs.manager@example.test the Books Manager role and turned it on." and its password is unchanged → AC-8

## Value sourcing
- [x] Settings tab names on the pages ("General", "Notifications") match `useSettings.ts` tab titles
- [x] Menu labels and toasts match `appMenu.ts` and `pushNotifications.ts` as built
- [x] Push titles on the Notifications page ("Payment received", "Low stock: {item}", "Low stock items: {count}", the subscription titles) match `notifications/events.py`
- [x] The daily reminder time (about 08:00, site time zone) matches spec 0026 AC-15: set the site zone to a non UTC zone and check the job's hour
- [x] The capture site address falls back to `http://shots-usd.localhost:8000` when `BOOKS_SHOTS_USD_URL` is unset
- [x] The password is never printed or written: run with a wrong password and check the output and the repo for it
- [x] Screenshot file names follow `books-docs-<page>-<n>-<subject>-v4.png`
- [x] Each `docsPathMap` target is a key of `docs_pages.json`

## Acceptance-criteria coverage
- AC-1 UI steps 1 to 3 · AC-2 UI step 4 · AC-3 UI step 5 · AC-4 UI steps 5 and 6 · AC-5 UI step 6 · AC-6 UI step 7 · AC-7 UI step 8 · AC-8 commands 1 and 3 · AC-9 commands 1 and 4 · AC-10 command 2 · AC-11 UI step 9 and command 5 · AC-12 commands 6 and 7 · AC-13 command 8

## Run notes, 2026-12-05 (demo-us, read only)
- The four shots were taken on demo-us as `johnson.kipps@test.com` (Books Manager), not with `npm run screenshots:docs`: that script refuses hosted sites (AC-8), and demo-us already has two locations, three profiles and tracking on. Every write request was blocked during the run. The alt text names Second Location and the three profiles the shots show.
- Partly checked, left open: AC-1 (the label is on the General tab and the message matches `locations.py`, but the save with one location and the limited user refusal need writes); AC-3 and AC-4 (the picker, **Switch profile** and the **POS Profile** shift list filter match; the header profile name, held sales and returns were not run); AC-6 (the menu item sits in the Help group and the tab has four switches; turning push on would register a device).
- AC-11 in the app waits for a deploy: demo-us still runs a build without the new `docsPathMap` entries, so the Location form and a POS Profile open `/masters/master-data/`.
- AC-8 data steps and AC-10 still need a run of the script on a local seeded site.
- Outside this spec: the POS order summary on demo-us shows the raw field name `net_total · 0 items`.

## Run notes, 2026-12-05 (demo-us, with writes allowed)
- AC-1 limited user: Johnson was listed on Second Location through the form (Save asks "Save Second Location?"), then saw no **Account balances** card, no **No location** in the dashboard or P&L filters, and Balance Sheet and Trial Balance refused (HTTP 403, back to the dashboard). Removing him showed "johnson.kipps@test.com can now see every location." Second Location's Users table is empty again.
- AC-1 one location message: not shown live. Deleting Second Location to trigger it was refused by the session's safety rules; the text matches `locations.py`.
- AC-3 and AC-4: choosing a profile puts its name and shift date in the header; Profile 2 with no shift asks to **Open POS shift**; two held test sales under Profile 1 showed there and not under Default counter, then were deleted (SINV-1531 and SINV-1532). Returns were not run: **Enable Invoice Returns** is off on demo-us.
- AC-6: with real push, **Turn on notifications** showed "Notifications are on for this device." and the menu switched to **Turn off notifications**, which showed "Notifications are off for this device." and removed the test device; Johnson's two existing devices were untouched. With the browser blocking notifications, the blocked message matched the page. Needs a persistent (not incognito) Chromium profile; in incognito Chrome has no Push API.
- The `net_total` label noted above only shows while the POS page loads; it reads **Net Total** after. Not a finding.

## Run notes, 2026-12-05 (second verify)
- Commands again: `npm run check` 0 errors, build passes, `npm test` 101 of 101, snapshot unchanged, the guard refuses demo-us, the four PNGs are 1600 x 1000, the frontend docs tests 19 of 19. Live: both new pages, the POS page and all four images return 200; all 11 pages link to Location Tracking; alt text matches the shots.
- AC-4 return, FAIL on the page text: on demo-us (Profile 1, its shift open) **Return** and **Create return** work and the header keeps Profile 1, but the cart shows quantity 1 with a negative amount ($ -5.99) and a **Refund** button. `point-of-sale.mdx` line 115 says "The cart shows its items with negative quantities." Fix the sentence with `/develop`.
- Enable Invoice Returns was turned on for this check and cannot be turned off again ("Enable Invoice Returns cannot be disabled once enabled."), so returns stay on for demo-us. No return was saved.
- AC-11 still waits for a deploy: the Location form, a POS Profile and the Notifications tab all open `/masters/master-data/` on demo-us.

## Run notes, 2026-12-05 (third verify, local shots-usd.localhost)
- Local site: `yarn build` of this branch, served with `frappe serve`, Administrator password reset on this local site only (approved). Site commands again: `npm run check` 0 errors, `npm test` 101 of 101, build passes, `docs-head-snapshot.mjs` output identical to the committed snapshot.
- AC-1 one location: with only Stores, turning on **Track income and expenses by location** and clicking **Save** showed "Validation error: Add a second location before tracking income and expenses by location.", the sentence on the page. After the script added Branch, tracking turned on.
- AC-4 return text: rarebooks-site 7e62329 changed line 115 to "The cart shows its items with negative amounts, and the pay button shows the refund.", which matches what the second run saw on demo-us (quantity 1, $ -5.99, **Refund**).
- AC-3 and AC-4 live, as Administrator: `/books/pos` showed the picker "Kilima Counter, Stores, Shift open | Branch Counter, Branch, No open shift"; choosing Branch Counter put its name in the header with **Switch profile** and asked to **Open POS shift**. UI step 5 stays open: no run has seen a return refused when the current profile has no open shift (every return so far had its shift open), and turning on **Enable Invoice Returns** can't be undone, so it was not done on the capture site.
- AC-11 with the local build: F1 on the Location form (Stores) opens `https://rarebooks.cc/settings/location-tracking/`, on the POS Profile form (Kilima Counter) `https://rarebooks.cc/transactions/point-of-sale/`. The phone Settings page, General tab, opens `/settings/settings/` from the menu. Notifications tab: blocked. Administrator never gets push (`EXCLUDED_USERS`), and setting a local password for the seeded Books Manager was refused by the session's safety rules. FAIL on desktop: in the Settings dialog F1 opened nothing on any tab (`window.__opened` stayed null, with focus on the page and inside the panel), and the dialog overlay covers the app menu, so Documentation can't be reached from desktop Settings at all. demo-us did open a page from Settings earlier (the wrong one), so this differs; it touches spec 0015 AC-7. Run `/debug`.
- AC-8 met, AC-9 FAIL (shot 2's `ready()`): run 1 printed "Made the location Branch.", "Made the POS profile Branch Counter.", "Made the user docs.shots@example.test.", "Listed docs.shots@example.test on Branch.", "Turned location tracking on.", wrote the dashboard shot (1600 x 1000), then failed: "books-docs-location-tracking-2-location-users-v4.png failed at /books/edit/Location/Branch: locator.waitFor: Timeout 15000ms exceeded." The form does show the user, but inside an input (`getByText` count 0, an `INPUT` with value `docs.shots@example.test`), so `ready()` for that shot can never pass. Run 2 made nothing new (2 locations, 2 profiles, 1 Location User row, 1 user) and stopped at the same shot. The data steps and the rerun meet AC-8; the locator is a `/debug` fix for AC-9. Commands step 1 stays open because it bundles both.
- AC-10 FAIL, a spec conflict for `/architect`: the script signs in as Administrator, and `can_use_push` always refuses Administrator, so `boot.books.push` is false and the Notifications shot is always skipped, even with the three `books_fcm_*` placeholders set (checked after a restart: push false, no "Daily low stock reminder" on the page). AC-8 pins Administrator and AC-10 promises the shot with placeholders; both can't hold, so who signs in for that shot is a spec decision. The skip message itself was not reached because the script stops at shot 2.
- The committed PNGs in rarebooks-site were restored with `git checkout -- public/images/docs/` after each run. The local site keeps Branch, Branch Counter, the demo user, tracking on and the placeholder push keys.
- Daily reminder hour, partly: the site zone is America/Adak; `site_now` gave 12:58 -10:00 while UTC was 22:58, and `_summary_due` returned 2026-12-05, so the job reads the site hour. The refusal before 08:00 was not observed (no way to move the clock read only). Left open.

## Run notes, 2026-12-06 (fourth verify, after the /debug fixes)
- Local `shots-usd.localhost` with a fresh `yarn build` of d1ea4db (F1 through dialogs) and rarebooks-site 5fc1f76 (the script waits for the Branch user in its input).
- AC-11 on desktop now passes for every reachable screen: F1 on the Location form opens `/settings/location-tracking/`, on a POS Profile `/transactions/point-of-sale/`, in the Settings dialog Inventory tab `/inventory/inventory-settings/` and POS Settings tab `/transactions/point-of-sale/`. The Notifications tab is still blocked: Administrator never gets push, and no other local user could be signed in.
- AC-8 and AC-9, run with the placeholders set: exit 0, three PNGs at 1600 x 1000 (dashboard picker, Branch users, POS profile picker), no "Made" lines (nothing new created), Notifications skipped.
- Command step 2, run with the three `books_fcm_*` keys removed and the server restarted: exit 0, the same three PNGs, and "Skipped books-docs-notifications-1-settings-tab-v4.png: push is not set up on this site...". Passes.
- Command step 1 stays open: four PNGs never come out, because the script signs in as Administrator and push is always off for Administrator. Spec conflict between AC-8 and AC-10, for `/architect`. The skip message also blames missing keys even when they are set.
- AC-3 and AC-4 live again: the picker lists "Kilima Counter, Stores, Shift open | Branch Counter, Branch, No open shift"; choosing Branch Counter shows its name, **Switch profile** and **Open POS shift**. The return refusal with no open shift is still not observed.
- `npm test` in rarebooks-site 101 of 101. The committed PNGs were restored after each run. The placeholder push keys added in the third run were removed again; the local site keeps the known Administrator password, tracking on, Branch, Branch Counter and the demo user.
- For review: Escape did not close the desktop Settings dialog in this run (a `[role=dialog]` was still there 600 ms later). The F1 change can't cause it (it only matches F keys), but it's worth a look.

## Run notes, 2026-12-06 (fifth verify, PASS)
- Local `shots-usd.localhost`, rarebooks-site b7a3403, rarebooks-web d1ea4db build. `npm test` 101 of 101, `npm run check` 0 errors, the frontend docs link and shortcut tests 23 of 23.
- Command step 1 and AC-9: with the placeholders, one run wrote all four PNGs at 1600 x 1000 with no "Made" lines (the /develop run before it printed "Made the user docs.manager@example.test." and also wrote four).
- AC-10 skip paths: another password on the manager gave "could not sign in as docs.manager@example.test (it may have another password)."; with its role removed the next run printed "Gave docs.manager@example.test the Books Manager role and turned it on." and still could not sign in (password untouched); with the password back and the keys removed, the manager signed in and the skip said "push is not set up on this site." Every run exit 0 with the other three shots.
- AC-11: signed in as docs.manager, F1 on the desktop Notifications tab and Documentation from the phone menu both open `https://rarebooks.cc/settings/notifications/`.
- AC-4 return: with **Enable Invoice Returns** turned on for the local capture site (approved; it can't be turned off again there), choosing Branch Counter with no open shift shows the **Open POS shift** dialog over the whole POS; **Back** leaves the POS, so no return can start until the shift is open. Matches "The profile must have an open shift."
- Daily reminder hour: with the clock faked in process (nothing written), site zone America/Adak, 17:30 UTC (07:30 site time) is not due and 18:30 UTC (08:30) is due for 2026-12-06.
- The committed PNGs were restored after every run. The local site now has returns on, docs.manager@example.test with BOOKS_SHOTS_PASSWORD, and no push keys.
