# 0049. POS tab in the phone bottom navigation

**Date**: 2026-12-29
**Status**: In Progress

## Summary

On a phone, shops that use POS (the counter sale screen) get a POS tab in the bottom navigation, in the place where Purchases sits today. Shops without POS, and users who may not use it, keep the Purchases tab. Purchases stays one menu away for everyone. This is a small change to the phone layout only, with no server or data change.

## Context

The phone layout (`MobileDesk.vue`) shows five bottom tabs: Dashboard, Sales, Purchases, Reports and Search. POS is only in the menu sheet, so a cashier opens the menu and finds it below most of the other groups each time. POS is the screen a selling shop opens most on a phone.

The side menu already decides who sees POS (`getPOSSidebar` in `sidebarConfig.ts`): `enable_point_of_sale` must be on in Books Inventory Settings, and the user must be able to create a Books POS Opening Shift. System Manager, Books Manager, Books User and Books Cashier have that right by default.

The tabs are picked by filtering the side menu's groups, so they appear in side menu order. There, POS comes after Reports and Inventory. Adding `pos` to the current filter would put it in the wrong place.

## Requirements

**User stories**:
- As a cashier on a phone, I want POS in the bottom tabs so that I can start selling with one tap.
- As an owner who doesn't use POS, I want my Purchases tab to stay where it is.

**Acceptance criteria**:
- **AC-1**: On a phone, when the side menu offers POS to the user, the bottom tabs are Dashboard, Sales, POS, Reports and Search, in that order. There is no Purchases tab. The POS tab uses the side menu's label and icon, and a tap opens `/pos`.
- **AC-2**: When POS is off, the tabs are Dashboard, Sales, Purchases, Reports and Search, as today.
- **AC-3**: When POS is on but the user can't create a POS Opening Shift, the third tab is Purchases.
- **AC-4**: When the side menu offers the user neither POS nor Purchases, the third place is left out, and the other tabs keep their order. Any other group the user can't see is left out the same way, as today.
- **AC-5**: When the POS tab shows, no tab is lit on a purchases page (such as `/list/PurchaseInvoice`). When the Purchases tab shows, it is lit there, as today.
- **AC-6**: The phone menu sheet and the desktop sidebar keep their groups and order, and still list both POS and Purchases to those who can see them.
- **AC-7**: POS still opens full screen with the bottom tabs hidden. Leaving it with an open shift still goes to the Sales Invoices list, and Back on the Open POS shift dialog still returns to the page before.
- **AC-8**: After POS is turned on or off, the tabs are right the next time RareBooks loads. The reload that Settings offers after a save is enough.

## Options considered

### Option 1: Ordered places, the third one with a fallback (chosen)

List the tab places in order. The third place takes `pos` if the side menu offers it, else `purchases`.

**Pros**: the side menu stays the only place that decides who sees POS. The order is explicit.
**Cons**: tab order is now written in its own list, apart from the side menu.

### Option 2: Add POS as a sixth tab

**Pros**: nobody loses a tab.
**Cons**: six labels are tight on a narrow phone, more so in Kiswahili, and the request was to replace Purchases.

### Option 3: Move POS above Reports in the side menu and keep the filter

**Pros**: the smallest edit to the tabs.
**Cons**: it changes the desktop sidebar and the menu sheet too, for a phone only need.

## Decision

**Chosen option**: Option 1: ordered places, the third one with a fallback.

The third bottom tab shows POS when the side menu offers POS to the user, and Purchases otherwise.

**Implementation skills**: `vue-best-practices` (`vuejs-ai/skills`, `.agents/skills/vue-best-practices/`) · `playwright-best-practices` (`currents-dev/playwright-best-practices-skill`, `.agents/skills/playwright-best-practices/`)

## Rationale

The side menu already has the right rule for POS, covering both the setting and the user's right. Reading its result means the tab and the menu can't disagree, and nobody gets a tab that leads to an error. The runner up, a sixth tab, keeps Purchases close but makes every tab smaller for a page that a counter shop opens far less often than POS.

Purchases pages light no tab, because that is how Inventory and Setup pages behave already. A tab that changes while you move around would be harder to trust.

## Feature design

**Data model sketch**: none. No schema, setting or stored value changes.

**API surface**: none. No endpoint is added or called.

**Tab pick**: a small pure function (plain input and output, no router) in `frontend/src/mobile/`, so node tests can cover it. It takes the phone's side menu groups and returns the groups to show:

| Place | Group names, first one present wins |
|---|---|
| 1 | `dashboard` |
| 2 | `sales` |
| 3 | `pos`, then `purchases` |
| 4 | `reports` |

A place with no match is left out. `MobileTabs.vue` adds Search at the end, as today.

**Value sourcing**:
| Action | Value produced or displayed | Source |
|---|---|---|
| Show tabs | Whether POS or Purchases is offered | the groups from `usePhoneSidebar()`, already filtered by `getSidebarConfig()` |
| Show tabs | Label, icon and route of each tab | the same group (`label`, `icon`, `route`) |
| Light a tab | The active tab | `active.value?.group.name` from `usePhoneSidebar()`, unchanged |

**Key invariants**:
- `MobileTabs.vue` and the new function never read `enable_point_of_sale` or a permission themselves.
- The order of `getCompleteSidebar()` does not change.
- The `/pos` route keeps `meta.pushed`, which hides the tabs so the cart bar has the space.
- The rule follows the phone layout, so it is the same in the installed app (PWA) and in a phone browser.

**Security model**: no change. The tab is only a link, and the server still checks every POS call.

**Critical test scenarios**:
- Node, POS and Purchases both offered: Dashboard, Sales, POS, Reports in that order, verifies **AC-1**
- Node, through `getSidebarConfig()` with POS off, then with POS on and no create right: Purchases is third, verifies **AC-2**, **AC-3**
- Node, neither offered: the place is left out, verifies **AC-4**
- Browser, POS on: tap POS from the Dashboard, `/pos` opens with no tabs; Back on the shift dialog returns; the menu sheet lists both; a purchases page lights no tab, verifies **AC-1**, **AC-5**, **AC-6**, **AC-7**
- Browser, POS off: the existing tab test, with POS set off explicitly, verifies **AC-2**, **AC-5**

## Build plan

1. Add the tab pick function and use it in `MobileTabs.vue` in place of the `TAB_GROUPS` filter, satisfies **AC-1**, **AC-2**, **AC-3**, **AC-4**, **AC-5**, **AC-8**
2. Add the node tests above, satisfies **AC-1**, **AC-2**, **AC-3**, **AC-4**
3. Update `tests/ui/mobile-shell.spec.ts`. Its first test taps Purchases, so it only passes while the test site has POS off. Set POS on or off explicitly in each case by answering the settings request in the browser, not by changing the site, and add the POS on case, satisfies **AC-1**, **AC-2**, **AC-5**, **AC-6**, **AC-7**
4. Check on a real site at phone width: turn POS on, accept the reload and see the tab; open a shift, leave POS and land on Sales Invoices; turn POS off and see Purchases return, satisfies **AC-7**, **AC-8**
5. Update the user docs in `rarebooks-site`: the tab table in `getting-started/using-rarebooks-on-a-phone.mdx` (the third tab is POS when POS is on, else Purchases, and where to find Purchases then), and a line in "Use POS on a Phone" in `transactions/point-of-sale.mdx`, satisfies **AC-1**, **AC-2**

## Consequences

**Positive**:
- POS is one tap away on a phone for the shops that sell with it.
- Shops without POS see no change.

**Negative / tradeoffs**:
- In a shop with POS on, everyone who can use POS loses the Purchases tab. That includes a manager who mostly records purchases. They need three taps (menu, Purchases, the page) and see no lit tab there.
- Two users of the same shop can see different third tabs, which support should know.

**Neutral**:
- Docs screenshots that show the bottom tabs stay correct for a shop with POS off.
