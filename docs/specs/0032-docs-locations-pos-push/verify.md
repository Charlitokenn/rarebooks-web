# Verify: user docs for location tracking, POS profiles and push · spec 0032 · updated 2026-12-04
_Steps derived from spec 0032 acceptance criteria. `/check verify` runs these; `/test` locks the durable ones._

## UI / manual
- [ ] On the local USD demo site with one location, turn on **Track income and expenses by location** in Settings > General → the message matches the Location Tracking page ("Add a second location..."); with two locations it saves → AC-1
- [ ] With tracking on, check the P&L and General Ledger **Location** filter (All locations, each location, No location), the General Ledger Location column, the Location column on the Sales Invoice, Purchase Invoice and Expense lists, and the dashboard picker → each matches the page → AC-1
- [ ] As a user listed on one location, open the Balance Sheet and Trial Balance → refused, and no Account balances card, as the page says → AC-1
- [ ] Open each of the ten pages AC-2 names → each has a working link to `/settings/location-tracking/` → AC-2
- [ ] On a two profile site, open POS as a manager → the **Choose a POS profile** dialog shows each profile's location and shift state, the header shows the profile name and **Switch profile**, one shift per profile, held sales filtered by profile, a return needs the current profile's open shift, and the shift lists filter by **POS Profile** → each matches the Point of Sale page → AC-3, AC-4
- [ ] Read the whole Point of Sale page → no sentence says each user has their own shift, or contradicts spec 0028; a POS sale's location comes from its profile, with a link to Location Tracking → AC-4, AC-5
- [ ] With placeholder push keys, open the app menu → **Turn on notifications** in the Help group, the toasts, **Turn off notifications**, and the Settings **Notifications** tab with four switches match the Notifications page → AC-6
- [ ] Open an item with **Track Inventory** → **Reorder level** shows as the Items page says; the phone page links to Notifications → AC-7
- [ ] Open Documentation from the Location form, a POS Profile and the Settings Notifications tab → each opens its own page on rarebooks.cc, never a fallback → AC-11

## Commands
- [ ] `BOOKS_SHOTS_PASSWORD=... npm run screenshots:docs` on a freshly seeded `shots-usd.localhost` → makes Branch, Branch Counter and the user, turns tracking on, writes four PNGs; a second run creates nothing new → AC-8, AC-9
- [ ] Same command without the `books_fcm_*` placeholders → three PNGs and a "Skipped" message for the Notifications shot → AC-10
- [ ] `BOOKS_SHOTS_PASSWORD=x BOOKS_SHOTS_USD_URL=https://demo-us.rarebooks.cc npm run screenshots:docs` → refuses before signing in → AC-8
- [ ] `file public/images/docs/*-v4.png` for the four new shots → each is 1600 x 1000, and each page's alt text says what it shows → AC-9
- [ ] `cd frontend && node --test tests/docs-links.test.mjs tests/mapped-docs.test.mjs` (rarebooks-web, sibling rarebooks-site checked out) → all pass → AC-11
- [ ] `npm run build && node scripts/docs-head-snapshot.mjs` (rarebooks-site) → the diff against `tests/docs/docs-head-snapshot.json` is empty; the committed diff only added the two new pages → AC-12
- [ ] `npm test` and `npm run check` (rarebooks-site) → tests pass; check passes (11 errors outside this spec remained on 2026-12-04) → AC-12
- [ ] `grep -n "Docs page for location tracking" docs/specs/0029-location-tracking-income-expenses/index.md` → ticked, pointing to spec 0032 → AC-13

## Value sourcing
- [ ] Settings tab names on the pages ("General", "Notifications") match `useSettings.ts` tab titles
- [ ] Menu labels and toasts match `appMenu.ts` and `pushNotifications.ts` as built
- [ ] Push titles on the Notifications page ("Payment received", "Low stock: {item}", "Low stock items: {count}", the subscription titles) match `notifications/events.py`
- [ ] The daily reminder time (about 08:00, site time zone) matches spec 0026 AC-15: set the site zone to a non UTC zone and check the job's hour
- [ ] The capture site address falls back to `http://shots-usd.localhost:8000` when `BOOKS_SHOTS_USD_URL` is unset
- [ ] The password is never printed or written: run with a wrong password and check the output and the repo for it
- [ ] Screenshot file names follow `books-docs-<page>-<n>-<subject>-v4.png`
- [ ] Each `docsPathMap` target is a key of `docs_pages.json`

## Acceptance-criteria coverage
- AC-1 UI steps 1 to 3 · AC-2 UI step 4 · AC-3 UI step 5 · AC-4 UI steps 5 and 6 · AC-5 UI step 6 · AC-6 UI step 7 · AC-7 UI step 8 · AC-8 commands 1 and 3 · AC-9 commands 1 and 4 · AC-10 command 2 · AC-11 UI step 9 and command 5 · AC-12 commands 6 and 7 · AC-13 command 8
