# Review, v16-dashboard-features, 2026-12-29

**Reviewed by**: a different model from the one that wrote the code
**Scope**: 10 files, feature 50 (spec 0049) only. 8 in rarebooks-web from 7b4f869c, 2 docs pages in rarebooks-site commit 59b828c
**Verdict**: Approve with nits

## Summary
The third bottom tab on phones is now POS when the side menu offers it, else Purchases. The change is small and clean, and it keeps the side menu as the only place that decides who sees POS. I found no broken acceptance criterion. There is one minor edge case where the tabs can differ from the menu before a reload, and one docs nit.

## Minor
### 🟡 The tabs can show a POS setting that is not saved or not reloaded yet, `frontend/src/mobile/MobileTabs.vue:35`
**Problem**: `tabs` is read once each time `MobileTabs` mounts. The component mounts again whenever a page footer or a pushed page goes away (`MobileDesk.vue`, `v-if="showTabs"`). The menu sheet is mounted only once, so it keeps its first list until a reload. The POS entry reads the live `InventorySettings` object, which the Settings screen edits in place. This gives two paths.

1. The user turns POS on or off in Settings and does not save. Then they leave through the menu. The footer goes away on deactivate (`MobileFooter.vue`), so the tabs mount again. `Settings.vue:144` reloads the dirty values from the server, but that takes a request. The tabs mount before it returns and keep the unsaved value until they mount again.
2. The user saves and answers No to the reload. The tabs show the new choice and the menu sheet still shows the old one.

I traced this in the code. I did not run it.

**Why it matters**: A tab can offer POS when the shop has it off, or hide it when the shop has it on. The tab and the menu can also disagree, which the spec says cannot happen. For a manager who changes settings, the old tabs stayed the same, so this is new. AC-8 still holds, because it only promises correct tabs after the next load.

**Suggested fix**: Have the tabs and the menu sheet read one shared list of phone groups that is built when Books loads. Or accept the edge case and say so in the spec.

## Nits
- ⚪ `rarebooks-site/src/content/docs/getting-started/using-rarebooks-on-a-phone.mdx:39` and `:43`, a Books Cashier cannot read purchase invoices. With POS off, their Purchases tab does not open that list, and with POS on, the menu has no Purchase Invoices for them. The first wording was there before. Consider "opens your purchases pages" or name who can see purchase invoices.

## Strengths
- `tabGroups.ts` is a small pure function. The order is easy to read and a missing group is handled without special cases.
- The tab never reads the POS setting or rights itself. It only reads what the side menu returns, as the spec asks.
- The node tests go through the real `getSidebarConfig()`, so they test the real rule for setting and rights.
- The browser tests set POS on or off in the browser and leave the test site alone. The old test that passed only with POS off is fixed.

## Test coverage
I ran `node --test tests/phone-tabs.test.mjs`. All 4 tests passed. They cover AC-1 to AC-4 and check that the pick does not change the side menu list (AC-6). I read the browser tests for AC-1 to AC-3 and AC-5 to AC-8 but could not run them, because no Books site is running. The two paths in the minor finding have no test. The AC-8 tests only answer Yes to the reload.

The author reports that the desktop test "top expenses shows the full total spending under its title" fails, and that it also failed before this feature. I did not check this.
