# 0032. Rationale

## Context

The RareBooks docs on rarebooks.cc (the Starlight pages in `rarebooks-site`) are the help every /books screen links to through `docsPathMap` (spec 0015). Specs 0030 and 0031 each carried a docs AC and shipped their page. Three features before them did not: push notifications (0026), per user POS profiles (0028) and location tracking (0029). Spec 0029 even left its docs item unticked.

The gaps are of two kinds. Location tracking and push notifications have no docs at all, so the Location form and the Notifications tab open a fallback page. The Point of Sale page is worse than missing: it still says each user has their own shift and that a user can have only one open shift, which per user profiles changed. A shop setting up two counters from those docs would set them up wrong.

The docs are public, prerendered and guarded: every URL, title and canonical is held by a snapshot test (spec 0024), and `docs_pages.json` in rarebooks-web must match the sibling checkout. Existing docs images were added by hand, and the only capture script (`home-screenshots.mjs`) works against two local demo sites seeded with one location and one POS profile, not enough to show a picker.

## Options considered

### Option 1: One docs catch up spec, new settings pages, scripted screenshots

One new spec covering all three features: new `settings/location-tracking.mdx` and `settings/notifications.mdx`, a rewrite of the POS profile and shift parts, short links from related pages, and a script that sets up a second location and profile on a local demo site and captures four shots.

**Pros**:
- The shipped specs stay closed; one place tracks the whole catch up.
- Both new pages sit next to the Settings tab or form that opens them, so the link map is direct.
- Screenshots can be taken again when the UI changes.

**Cons**:
- A capture script is more work than hand shots, and it changes the local demo site.
- One spec spans two repos.

### Option 2: Reopen each feature spec with a docs AC

Add a docs AC to 0026, 0028 and 0029, as 0030 and 0031 did.

**Pros**:
- Each feature's spec holds its own docs, the pattern the newest specs use.

**Cons**:
- Reopens three Accepted specs and their scope rows for text only work.

### Option 3: Spread the content across existing pages, text only

No new pages; each existing page gets a section, and no screenshots.

**Pros**:
- Fastest, and no new URLs to snapshot.

**Cons**:
- Location tracking touches ten pages; no single place explains it, and the Location form and Notifications tab have nowhere specific to link.

## Rationale

The real failure here is the POS page actively telling shops the wrong thing, and two screens linking to a fallback. A dedicated page per feature, under Settings where the switch lives, fixes both and gives `docsPathMap` a target. Keeping it in one new spec avoids reopening three finished features for text work. The engineer chose new screenshots over text only; scripting them on a local demo site keeps the rule from `home-screenshots.mjs` that shots never come from a customer site, and lets them be taken again. The USD shots site matches the currency of the current docs images, and placeholder Firebase values render the Notifications tab without putting a real key near a docs tool.
