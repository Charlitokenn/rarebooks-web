# Review, v16-dashboard-features + site-revamp (spec 0032), 2026-12-06

**Reviewed by**: Sonnet 5.5 (author on Opus 5.5)
**Scope**: about 45 files across two repos (rarebooks-site `2fd8646..` plus working tree; rarebooks-web `ef4f668`, `d1ea4db`), branch vs base
**Verdict**: Changes requested

## Summary
Two new docs pages (Location Tracking, Notifications), a rewrite of the POS profile and shift sections, ten one line links, a local only screenshot script, the docsPathMap entries and an F1 fix. Quality is high and the docs voice, anchors, head snapshot and guards are consistent. `npm test` (117 pass) and `npm run check` (0 errors) pass. One factual claim on the Notifications page contradicts the shipped code, plus a few smaller accuracy gaps.

## Major
### 🟠 Low stock is not withheld from the submitter, `rarebooks-site/src/content/docs/settings/notifications.mdx:36`
**Problem**: The page says the user who submits "a payment or a stock document" does not get its **Payment received** or **Low stock** notification. In `frappe_books/notifications/events.py`, only `_push_payment` calls `notify(build, exclude_user=frappe.session.user)`. `_push_low_stock` calls `notify(...)` with no exclusion, and the daily summary excludes no one (spec 0026 AC-15 says "no one excluded").
**Why it matters**: A manager who ships the last bag of cement does get the Low stock push on their own devices. The page tells them otherwise, which is exactly the "docs match shipped behavior" requirement of spec 0032.
**Suggested fix**: Say only the user who submits a payment is skipped for Payment received; Low stock and the daily reminder go to every Books Manager and System Manager.

## Minor
### 🟡 Subscription wording says the trial is "about to end", `notifications.mdx:45` (and the page description, `notifications.mdx:3`)
The first subscription push (`prompt` phase, title "Your books turn read only soon") fires after the trial has ended; the others are renewal due, payment overdue and read only. "Before your subscription ends" and "when your trial ... is about to end" are slightly off. Reword to "when your trial has ended and read only is near, when renewal is due, when a payment is overdue, and when RareBooks turns read only".

### 🟡 Location limits also narrow the POS profiles a user can pick, `point-of-sale.mdx:56-60`
`pos_profiles._at_allowed_locations` drops profiles whose Inventory is outside the user's allowed locations, managers included. The "Who can use which profile" list says a Books Manager can use every profile and a listed user only their profiles, with no mention of this. Add one bullet (or a line on the Location Tracking page under "Limit Users to Locations").

### 🟡 Low stock: the "saving the item" trigger is undocumented, `notifications.mdx:43`, `items.mdx` Reorder Level
Per spec 0026 AC-6 and `item_saved`, saving an item with a changed reorder level or tracking re-checks at once, so setting a level above current stock sends a push on save. The page says it fires only "when the stock drops". Add a sentence, since a manager will see this the first time they set a level.

### 🟡 Who can turn pushes on versus who receives them, `notifications.mdx:24,36`
`DEVICE_ROLES` lets Books User and Books Cashier register a device, but only Books Manager and System Manager ever receive pushes. A cashier who turns them on is told "Notifications are on" and gets nothing. State that only managers receive them, near the turn on steps.

### 🟡 No automated check ties the notification claims to the code, `tests/docs/spec-0032.test.ts`
The new tests are label and link checks (good), but nothing guards claims like the recipients rule above. This is how the Major slipped through. Acceptable for docs; a manual check against `events.py` titles is the remedy.

## Nits
- ⚪ `rarebooks-web/frontend/tests/docs_pages.json`, the `purchase-invoice` anchors array was reflowed onto one line, an unrelated format change in a spec 0032 commit.
- ⚪ `point-of-sale.mdx:80`, alt text says "three profiles"; spec AC-9 and the script show two (Kilima Counter, Branch Counter). Verify against the PNG (the seed may add the default counter).
- ⚪ `scripts/docs-screenshots.mjs`, `signInManager` skips before signing in when the user was not made; harmless, but AC-10 says sign in first, check push after. Behavior still keeps the causes apart.

## Strengths
- The local only guard in `docs-screenshots.mjs` is strict (`localhost` or `*.localhost` host match, tested against lookalike hosts) and never prints the password; the skip rules (417, 401, push off) follow AC-10 and the script is idempotent.
- POS rewrite removes every sentence the spec names, anchors and links all resolve (the anchor test covers the touched pages), no scripts were added to docs pages, and the head snapshot gains only the two new URLs.
- Location page accurately matches `locations.py` (default chain, "Add a second location..." message, one default per user, shift block on removal, `__none__` only for unlimited users).
- Unrelated deletions (Button.tsx, Hero.tsx, toaster, toggle, use-debounced-callback) leave no dangling imports; `astro check` reports 0 errors. The F1 fix is narrow and tested.

## Test coverage
rarebooks-site: 15 new node:test cases cover page titles, bold labels, links, anchors, images (size and alt), the removed POS sentences, the snapshot and the script guards; all pass. rarebooks-web: `docs-links.test.mjs` is extended for the three new map entries; `shortcuts.test.mjs` covers F1 in a dialog and an input. Uncovered: the factual claims (recipients, timings), by nature of docs.
