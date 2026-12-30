# 0050. POS discounts: line button and sheet, sale discount, and maximums

**Date**: 2026-12-29, updated 2026-12-30 (maximum discount amount)
**Status**: In Progress

## Summary

Cashiers can already discount one item in the POS cart, but the field is hidden behind a tap that nothing points to. This spec adds a visible discount button on each cart line, one discount sheet that works the same on the phone and on the web, and a new discount on the whole sale. It also adds two optional limits for cashiers: a maximum percent on each discount, and a maximum amount on all the discounts of one sale. When a cart goes above a limit, the POS says so and blocks Pay. The server splits a sale discount across the items, so tax, returns, reports and receipts stay right without rules of their own.

The context, the options considered and the reasoning are in [rationale.md](rationale.md). The steps to check it are in [verify.md](verify.md).

Slices 1 to 4 are built. Slice 5, the maximum amount and the cart warning, is new and not built yet.

## Requirements

**User stories**:
- As a cashier, I want to see where to give a discount, so that I don't hold up a customer looking for it.
- As a cashier, I want to take something off the whole bill in one step.
- As an owner, I want a limit on what cashiers can give away.
- As an owner, I want that limit as an amount of money too, so that 10% off a very large sale can't cost me more than I agreed to.

**Words used here**: a **line discount** is typed by a cashier on one cart row. A **sale discount** is typed once for the whole sale. A **rule discount** is anything a pricing rule or coupon gives: a rate, a percent, an amount or a free item. A **cashier discount** is a line or sale discount, never a rule discount.

**Acceptance criteria, line discounts**:
- **AC-1**: When discounts are allowed (`enable_discounting` and `can_edit_discount` are both on), each cart line that can take a discount shows an **Add discount** button, on the phone and in both web layouts (Classic and Modern). Once given, it shows the discount instead, such as "10% off" or "5,000 off". It does not show on a free item, a row any pricing rule applies to, a submitted sale or a return.
- **AC-2**: The button opens the discount sheet: a bottom sheet on the phone (with Rate, as today) and a dialog on the web. It offers **%** or **Amount**, quick picks of None, 5%, 10%, 15% and 20%, and shows the discount and the line's amount after it. The amount is off the whole line, not each unit, and its label says so. Quick picks show for % only. **Remove discount** shows in both modes once a discount is on.
- **AC-3**: A discount holds a percent or an amount, never both. Switching between % and Amount changes nothing until a value is entered; that value then replaces the old one. None and **Remove discount** clear it.

**Acceptance criteria, sale discount**:
- **AC-4**: When discounts are allowed and the cart of a POS sale (not a return) has items, the cart shows **Add sale discount**, on the phone and on the web. It opens the same sheet for the whole sale. Once given, the control shows the discount and the amount off, and opens the sheet again to change or remove it. A draft sale that already has one always shows the control with **Remove discount**, even when discounts are no longer allowed.
- **AC-5**: A percent follows the cart as it changes. An amount stays the same, unless AC-15 or AC-22 takes it off.
- **AC-6**: The server splits the sale discount across the rows in proportion to their amounts. The shares add up to exactly the discount, and no share is larger than its row.
- **AC-7**: The sale discount follows the tax rule line discounts use: it comes off before tax, unless the sale has Apply Discount After Tax on. Goods of 100,000 with 18% tax and 5,000 off come to 95,000 + 17,100 = 112,100.
- **AC-8**: Receipts, the payment screen and the Sales Invoice form show line and sale discounts together in the one Discount line they already have. No print format changes.
- **AC-9**: Ledger entries, the GST report and the best sellers chart count the sale discount as they count line discounts.
- **AC-10**: A return, in full or in part, gives back the price after the sale discount. A full return in one go gives back exactly what was billed. Several part returns may differ by rounding, within the tolerance returns already have.
- **AC-11**: Loyalty points can be redeemed on a sale with a sale discount. They come off after it, and points are earned on the total after it, as today.
- **AC-12**: Only a POS sale can have a sale discount. The Sales Invoice form shows it read only when there is one, and the server refuses it on any other invoice.

**Acceptance criteria, one kind of discount at a time**:
- **AC-13**: A sale discount can't be combined with a line discount or a rule discount. While a line or rule discount is on the sale, **Add sale discount** is disabled and says why. While a sale discount is on, the lines show no **Add discount** button, and the phone's line sheet says why.
- **AC-14**: When a rule or coupon starts to apply to a sale that has a sale discount, the sale discount comes off and the POS says why.
- **AC-15**: When the cart shrinks so that a fixed sale discount is more than what is left, it comes off and the POS says why. When the cart becomes empty, any sale discount comes off with no message, so it can't reach the next customer.
- **AC-16**: A save or submit never drops a discount silently. It refuses the sale with a clear message, for example when a held sale is submitted on a day a new rule applies.
- **AC-22**: When a sale's currency changes, for example with its customer, a fixed sale discount comes off and the POS says why. A percent stays.
- **AC-23**: Paying never submits a sale whose total or discount changed at the last moment. The checkout stops, shows the new total, and lets the cashier pay again.
- **AC-24**: Only the POS takes a sale discount off by itself. A POS sale opened in the Sales Invoice form keeps its discount, and a save there that breaks a rule is refused.
- **AC-25**: Cancelling the coupon dialog brings back the sale discount that a coupon tried there took off.

**Acceptance criteria, maximum**:
- **AC-17**: POS Settings and each POS profile have a **Maximum Discount %**, 0 by default, which means no limit. The profile in use decides, 0 included. Its description says that a profile uses its own value.
- **AC-18**: The server refuses a line or sale discount above the maximum, on the same sales it already holds to POS limits. An amount is compared with the maximum percent of its line or sale, rounded like money. Rule discounts and returns are exempt.
- **AC-19**: The sheet hides quick picks above the maximum, and shows the maximum. It shows a message at the field for a value above it or above 100%, and does not apply that value. (From slice 5, a value that lowers the current discount is applied, AC-30.)

**Acceptance criteria, maximum amount**:
- **AC-26**: POS Settings and each POS profile have a **Maximum Discount Amount** in the company's currency, 0 by default, which means no limit. It can't be negative. The profile in use decides, 0 included, and the description says that a profile uses its own value and that the limit is for one whole sale.
- **AC-27**: The server adds up all cashier discounts on a sale, as the amounts really taken off, and refuses the sale when they come to more than the maximum amount. It covers the same sales as AC-18, a manager's POS sales included. Rule discounts don't count. Returns and online orders are exempt.
- **AC-28**: Maximum Discount % and Maximum Discount Amount both apply, so the lower one wins. When a sale is above both, every message names the one that allows less. A limit of 0 is off and leaves the other one working.
- **AC-29**: On a sale in another currency, the maximum amount is converted with the sale's exchange rate and rounded like money. A limit that rounds to 0 there still allows nothing. It does not become "no limit".
- **AC-30**: While a maximum amount is set, the sheet shows the most this line or sale can still get, after the other discounts on the sale. It hides quick picks above that, and shows a message at the field for a percent or amount above it and does not apply it. A value that takes off less than the current discount is always applied, even when the sale stays above a limit, percent limit included.
- **AC-31**: When an unpaid POS cart is above either limit, for example a percent whose amount grew with the cart, or a fixed amount left after items were removed, the discount stays. The cart shows a warning that says how much is allowed, and Pay is blocked from every button and shortcut. Hold is refused with the same words. Removing or lowering the discount clears it. If the sale is still too high after it is lowered, the warning stays with the new figures. A line that holds a cashier discount keeps its discount button when a pricing rule starts to apply to it, with **Remove discount** only. A submitted sale can always be paid, whatever the limits are now.
- **AC-32**: A held sale that is above a limit when it is opened shows the warning at once. If a sale turns out to be above a limit only while it is being paid, the checkout stops before anything is submitted, takes the payments off again, and shows the reason. That reason comes before the message about a changed total (AC-23).
- **AC-33**: The new text is translated at runtime, with Swahili included, and the POS docs in `rarebooks-site` explain the maximum amount, how the two limits work together, and the blocked Pay.

**Acceptance criteria, everywhere**:
- **AC-20**: With no new setting changed and no sale discount given, every total, posting and permission check is the same as today.
- **AC-21**: All new text is translated at runtime, with Swahili included, and the POS docs in `rarebooks-site` explain the two switches, the button, the sale discount and the maximum.

## Decision

**Chosen option**: Option 1. The typed sale discount lives on the invoice, and the server stores each row's share.

The discount button, one shared discount editor and the maximum are built on top of it. Decisions the engineer made: percent or amount, never combined with other discounts, rules win over a sale discount, loyalty points allowed, POS only, fixed quick picks, one Discount line on the receipt. For the maximum amount: it covers the whole sale, works beside the percent with the lower one winning, is set in the company's currency and converted, and covers the same sales as the percent. A cart above either limit gets a warning and a blocked Pay, and keeps its discount.

The server alone decides whether a sale is above a limit. It sends the POS the same words its save would refuse with, so the cart and the save can't disagree.

**Implementation skills**: `code-style`, `frappe-code-review` (`frappe/skills`, `.agents/skills/`) · `vue-best-practices` (`vuejs-ai/skills`, `.agents/skills/vue-best-practices/`) · `playwright-best-practices` (`currents-dev/playwright-best-practices-skill`, `.agents/skills/playwright-best-practices/`)

## Feature design

**Data model** (all additive, no patch; one `bench migrate` for slices 1 to 4, and one more for slice 5):

| DocType | Field | Type | Notes |
|---|---|---|---|
| Books Sales Invoice | `sale_discount_type` | Select: empty, `Percent`, `Amount` | Label Sale Discount Type. Empty means none. Read only in forms |
| Books Sales Invoice | `sale_discount_percent` | Float, default 0 | Used with `Percent`, else set to 0. Read only in forms |
| Books Sales Invoice | `sale_discount_amount` | Currency | Used with `Amount`, else set to 0. In the invoice's currency. Read only in forms |
| Books Sales Invoice Item | `sale_discount_share` | Currency, read only | Always set by the server, never read from the client. Positive on sales and returns |
| Books Pos Settings, Books Pos Profile | `max_discount_percent` | Float, default 0 | Label Maximum Discount %. 0 to 100, checked in both controllers |
| Books Pos Settings, Books Pos Profile | `max_discount_amount` | Currency, default 0, `non_negative` | Slice 5. Label Maximum Discount Amount. Company currency, so no `options`, as on Books Pricing Rule `discount_amount`. Both controllers refuse a negative value |
| Books Sales Invoice | `cashier_discount_total` | Currency, virtual, read only, hidden | Slice 5. All cashier discounts on the sale, in its currency |
| Books Sales Invoice | `cashier_discount_limit` | Currency, virtual, read only, hidden | Slice 5. The maximum amount converted to the sale's currency. Means nothing while `has_cashier_discount_limit` is off |
| Books Sales Invoice | `has_cashier_discount_limit` | Check, virtual, read only, hidden | Slice 5. Whether a maximum amount is set, so a limit that rounds to 0 is not read as no limit |
| Books Sales Invoice | `discount_limit_message` | Small Text, virtual, read only, hidden | Slice 5. Why the sale is above a limit, translated, else empty |
| Books Sales Invoice Item | `cashier_discount` | Currency, virtual, read only, hidden | Slice 5. What the line's own cashier discount takes off, without a sale discount's share. 0 when a rule sets the discount |

The three invoice fields show on the form only when `sale_discount_type` is set (`depends_on`). They are read only in the DocType, which stops form edits but not writes, so the server checks below are what enforce the rules. They are left out of the import file fields.

The virtual fields are controller properties, like `total_discount` and the row's `transfer_rate`, so they come with every preview and every load, and nothing is stored. They are left out of the import file fields too. The four on the invoice answer 0 or empty unless it is a draft POS sale that is held to POS limits (`is_held_to_pos_limits`). That test lives in the properties only, never in the shared function below, because a submit is no longer a draft when it is checked. All of them never throw, because an error there would stop the sale from opening.

**Calculation** (in `calculate_invoice`, after prices, rules and coupons):

1. Work out each row's `amount`, line discount, and with Apply Discount After Tax on, its tax.
2. Each row's **base** is what is left of it: `amount` less the line discount before tax, or the taxed total less the line discount after tax.
3. The **discount total** is `rounded(base total × percent / 100)`, or the typed amount, held to the base total so a kept discount can't make a total negative. With a base total of 0 it is 0, every share is 0, and step 4 is skipped.
4. Split it in row order with running totals: a row's share is `rounded(discount total × running base / base total)` less the same figure for the row before. This always adds up exactly and never gives a row more than its base.
5. Take the share off the row together with its line discount, then work out tax and totals as today.

Bases, totals and shares are worked out and stored as positive figures. The row's own sign is put back when the share is taken off, as `_item_discount` does.

Quotes and purchases share this code and have no such fields, so they are read with `.get` and nothing changes for them.

**Returns**: `map_return` does not copy the three invoice fields. A return's discount total is `rounded(return base total × original share total / original base total)`, split the same way. Both original figures come from the original's saved rows. The original has no line discount next to a sale discount, so one ratio is right for every row. When the original base total is 0, the return has no share. The server works it out again on every save of a return.

**When it comes off**: the check runs inside `calculate_invoice`, after the bases are known and before the split. It has its own switch, apart from `drop_invalid_coupons`, because a coupon preview turns that one off.

- `preview` gets a new argument, `drop_sale_discount`, False by default. It reaches the check through `calculate`.
- The `SalesInvoice` model sends it as True on every preview while the sale is open in the POS, `check_coupons` ones included. `POS.vue` marks the sale when it opens it and clears the mark when it lets it go. The mark is never saved. The form does not set it.
- A save never drops.

| Case | Preview from the POS | Any other preview | Save or submit |
|---|---|---|---|
| A rule or coupon applies (`is_pricing_rule_applied`) | Drop | Keep | Refuse |
| The amount is above the base total | Drop | Keep | Refuse |
| The cart is empty | Drop, no message | Keep | Refused already (an invoice needs items) |
| A line discount is also on | Keep | Keep | Refuse |
| Above the maximum percent or the maximum amount | Keep, with the warning | Keep | Refuse |
| Discounts not allowed, or not a POS sale | Keep | Keep | Refuse |

Drop means the server empties the three fields. `applyPreview` then empties them in the cart.

**Currency change** (AC-22): only the client sees the change, so `POS.vue` watches the open sale's `currency`. When it changes and the type is Amount, it removes the discount and shows the message.

**Checkout** (AC-23): `submitSale` in `posCheckout.ts` notes `grand_total` and `sale_discount_type`, adds the payments, and waits for a preview before it saves. If either value changed, it takes the payments off again and stops with a message. From slice 5 it checks `discount_limit_message` first, and stops with that text when it is not empty (AC-32). The payments come off either way. A preview runs a moment after each change, so a cashier can be quick enough to open the payment screen before the warning shows. A submit sets the sale's date to now, so a rule that started since a held sale's date shows only then. The server refuses that submit, and the cashier removes the discount.

**Coupon dialog** (AC-25): `CouponCodeModal` already remembers the coupons it opened with. It remembers the three sale discount fields too, and Cancel puts both back.

**Server checks at save** (`validate`, skipped for a return):
- `is_pos` is set. The type is one of the three. The percent is above 0 and up to 100, or the amount is above 0. A type with no value is cleared rather than refused, in previews too.
- `enable_discounting` is on: `_has_manual_discount` also counts a sale discount.
- `can_edit_discount` is on, then the maximum: both in `validate_pos_permissions`, with the profile from `invoice_profile`. The maximum is checked for line discounts there too.
- For an amount, the maximum is `rounded(base × max / 100)`, where the base is the line's undiscounted amount or the sale's base total. "Undiscounted" is `amount`, or `item_taxed_total` with Apply Discount After Tax on.
- An amount above its base total is refused.

**The two limits** (slice 5): one server function takes a calculated invoice and returns the reason it is above a limit, or nothing. `validate_pos_permissions` throws that reason, and `discount_limit_message` returns it. It replaces `_validate_max_discount`.

1. The **cashier total** is the sum of `row_discount` over the rows that are not free and whose rule does not set the discount (`is_rule_priced(row, "discount")`). `row_discount` already includes the sale discount's share. It is the discount itself, before tax unless Apply Discount After Tax is on, and not the tax the customer saves with it.
2. The **amount limit** is `in_invoice_currency(invoice, max_discount_amount)`. Whether the limit is on is decided from the setting, before the conversion.
3. Lines are checked against the percent first, one by one, then the sale discount, then the cashier total against the amount limit. The first line or sale discount above the percent is the one reported.
4. When that discount is also above the amount limit, the reason names the limit that allows less. For a line, compare the maximum percent of the line with what the amount limit leaves for it after the other discounts. So a cashier who follows the message is not stopped again for the same discount.
5. Money in the messages is formatted in the sale's currency (`fmt_money` with `invoice.currency`).

A percent is still compared with the maximum percent as a percent, and an amount as an amount, as in slice 3. The amount limit always compares money.

**API surface**: no new endpoint, and one new argument on `preview` (above). In slice 5, a preview and a load also return the virtual fields. A value the client sends for them has no effect. The POS sends the fields with the invoice it already previews and saves (`preview`, `/api/v2` document writes). These calls need the rights they need today.

**Value sourcing**:

| Action | Value produced or displayed | Source |
|---|---|---|
| Show the line button | Whether discounts are allowed | `AccountingSettings.enable_discounting` and `getPOSPermissions().canEditDiscount` |
| Show the line button | Whether a rule prices the row | the row's `pricing_rule` and `is_free_item`. Any rule on the row hides the button, as the client can't tell what the rule changes. From slice 5, a ruled row whose `cashier_discount` is above 0 keeps it, for Remove only |
| Show the line button | "10% off", "5,000 off" | the row's `set_item_discount_amount`, `item_discount_percent`, `item_discount_amount` |
| Line sheet | Discount and amount after it | server values: `item_discounted_total`, and for the discount, the undiscounted total less it (the rule in `row_discount`) |
| Sale control | Type and value | the three invoice fields |
| Sale control and sheet | Amount off | `total_discount` from the server. With a sale discount on there is no other discount in it |
| Sale sheet | Grand total, labelled so, as it includes tax and is less any redeemed points | `grand_total` from the server |
| Both sheets | The highest amount allowed, for the sheet's note, quick picks and field message | Client: the lowest of the base, base × maximum percent / 100 when that limit is on, and what is left of the maximum amount when that one is on (next row). The base is `amount`, or `item_taxed_total` with Apply Discount After Tax on; for the sale, the sum over its rows |
| Both sheets | What is left of the maximum amount | Line: `cashier_discount_limit` less (`cashier_discount_total` less this line's `cashier_discount`), never below 0. Sale: `cashier_discount_limit`, as a sale discount is the only one on the sale |
| Both sheets | Whether a maximum amount is set | `has_cashier_discount_limit` from the server, sent with the limit, so the two can't disagree |
| Both sheets | Whether a typed value lowers the discount | Client: the money it comes to, compared with the row's `cashier_discount`, or `cashier_discount_total` for the sale |
| Both sheets | How money is shown | the sale's currency, not the company's: the sheet formats with the sale as the document |
| Quick picks, percent field | The money a percent comes to | Client: base × percent / 100, rounded to the sale's currency (`roundToCurrency`), compared with the base and with what is left of the maximum amount. The maximum percent is compared as a percent, so rounding never refuses exactly that percent |
| Cart warning, blocked Pay, stopped checkout | The reason and the amount allowed | `discount_limit_message` from the server. Not empty means above a limit |
| Both sheets | Maximum | new `maxDiscountPercent` in `getPOSPermissions()`, from the profile in use, else POS Settings |
| Disabled sale control | The reason | `is_pricing_rule_applied` first, since a rule also fills the row's discount fields; else any row with a line discount |
| Message when it comes off | That it came off, and why | see below |
| Receipt, payment screen | Discount | `total_discount`, unchanged |

**The toast when it comes off**: previews are quiet, so the server can't send it. The POS keeps the sale discount the cashier last set or removed; Remove, None and Clear cart update that record first. When a preview empties `sale_discount_type` on the same sale while the record still holds a discount, the POS shows one toast and empties the record. A drop on an empty cart shows none.

**Messages** (all translated; `{0}` is a value):

| When | Text |
|---|---|
| Toast, a rule or coupon applied | A pricing rule or coupon now applies, so the sale discount was removed. |
| Toast, amount above what is left | The sale discount was more than the sale, so it was removed. |
| Toast, currency changed | The currency changed, so the sale discount was removed. |
| Sale control disabled, rule | A pricing rule or coupon already applies. |
| Sale control disabled, line discount | Remove the item discounts first. |
| Phone line sheet, sale discount on | Remove the sale discount to discount one item. |
| Field, percent above 100 | Discount percent cannot be greater than 100. |
| Field, amount above its base, or a percent or amount above what is left of the maximum amount | The discount cannot be more than {0}. |
| Field, above the maximum percent, when that is the lower limit | The maximum discount is {0}%. |
| Checkout stopped | The total is now {0}. Check the payment and try again. |
| Save refused, rule | A pricing rule or coupon applies to this sale. Remove the sale discount to continue. |
| Save refused, line discount | A sale discount cannot be combined with item discounts. |
| Save refused, amount | The sale discount cannot be more than the sale. |
| Cart warning and save refused, line above the percent | The discount of {0} is above the maximum of {1}%, which is {2}. |
| Cart warning and save refused, sale above the percent | The sale discount is above the maximum of {0}%, which is {1}. |
| Cart warning and save refused, above the amount | The discounts on this sale come to {0}. The maximum is {1}. |
| Sheet note, maximum amount set (in place of the percent note) | You can take off up to {0}. |
| Sheet note, nothing left | The other discounts on this sale already reach the maximum. |
| Save refused, switch off | The POS profile does not allow a sale discount. |
| Save refused, not a POS sale | Only POS sales can have a sale discount. |

**Screens**:
- One `DiscountEditor` component holds the % and Amount switch, the value, the quick picks and the maximum. The phone line sheet, the web line dialog and the sale discount dialog all use it. `POSDialog` already turns into a bottom sheet on a phone.
- A pick or a finished entry applies at once, as Rate does today, and the server's preview fills the result. The client works out no money itself, apart from the limit in the field message, and the server decides. **Done** closes the sheet.
- On the web, the button replaces the two discount fields in the opened row, so there is one way to give a discount. The keypad's discount cases go with them: the dialog uses a normal number field in both layouts.
- Phone cart: the line button sits above the row's full size tap target, and is at least 32px high. The sale control is in the totals, in place of the Discount line while a sale discount is on.
- The cart warning is one line of text above Pay: on the phone above the Hold and Pay buttons, on the web above the same buttons in Classic and Modern. It is announced to screen readers when it appears (`role="status"`), and does not rely on colour alone.
- `disablePayButton` in `POS.vue` also reads `discount_limit_message`, on a draft only. `handlePaymentAction` and the Pay shortcut follow it, so no path opens the payment screen. With both limits off, or only the percent set, the sheet looks as it does in slice 3.
- Web cart: the sale control sits with Coupon, Loyalty and Price list, and the summary keeps its Discount line.
- The new dialog is added to `modalNames`, so shortcuts and quick quantity keys pause while it is open.

**Key invariants**:
- The shares of a sale add up to its discount total, and no share is above its row's base.
- A saved sale with a sale discount has no line discount and no rule discount. Line and rule discounts on different rows still work together, as today.
- `sale_discount_share` is worked out again on every calculation. A value sent by the client has no effect.
- A line's `item_discount_*` fields never hold a share.
- On a draft POS sale, `discount_limit_message` is empty exactly when a save by the same user would pass both limits. Other invoices held to the limits are checked at save only, with the same words.

**Security model**: no new role or right. The server repeats every check the screens make, so a changed request can't pass the switch, either maximum or the POS only rule. Invoices keep their normal change history; no separate discount log is added.

**Failure modes**:
- A preview fails or the network drops: the cart keeps its last totals and shows the error, as today. The save works everything out again.
- The owner lowers a maximum while a sale is held: opening it loads it again from the server, also when this device still has it in memory (`refresh` in `selectedInvoiceName`), so it shows the warning and Pay is blocked, and the cashier can still remove or lower the discount.
- The owner turns the switch off while a sale is held: submitting it is refused with the reason, and the cashier can still remove the discount.
- Settings changed on another device: an open POS keeps its old ones until it reloads. The server still applies the new ones. The warning comes from the server, so it follows the new limits on the next change to the cart, even where the sheet still shows the old ones.

**Critical test scenarios**:
- Python: 10% and a fixed amount over three rows with awkward rounding, in TZS and in a currency with cents; shares add up, verifies **AC-5**, **AC-6**
- Python: the taxed example, before and after tax; ledger, GST and best sellers agree with the invoice, verifies **AC-7**, **AC-8**, **AC-9**
- Python: a full return, two part returns, and one item on two rows at different rates, verifies **AC-10**
- Python: points redeemed and earned on a discounted sale, verifies **AC-11**
- Python: each row of the "when it comes off" table, in preview and in save, a held sale meeting a new rule included, verifies **AC-13** to **AC-16**, **AC-24**
- Python: a coupon preview with a sale discount on keeps the coupon and drops the discount; zero price rows; a return of a sale with a base of 0, verifies **AC-6**, **AC-10**, **AC-14**
- Python: the switch off, the maximum on a line and on a sale, by percent and by amount, at and just above the limit, a profile with 0 under POS Settings with a limit, a sale that is not POS, a forged share, verifies **AC-12**, **AC-17**, **AC-18**
- Python: the existing invoice, pricing, returns and POS suites pass unchanged, verifies **AC-20**
- Node: switching % and Amount clears the other; the maximum hides quick picks; the reason for a disabled control; each toast case, and no toast when the cashier removes it; a checkout whose total changes stops with no payments left on it; a currency change; coupon Cancel, verifies **AC-3**, **AC-13** to **AC-15**, **AC-19**, **AC-22**, **AC-23**, **AC-25**
- Browser, phone and web (Classic and Modern): give, change and remove a line and a sale discount; the button is absent with each switch off, verifies **AC-1**, **AC-2**, **AC-4**
- Python: the maximum amount at and just above the limit, with one line, several lines that only add up to too much, and a sale discount by percent and by amount; before and after tax; both limits on with each one the lower, verifies **AC-27**, **AC-28**
- Python: a percent rule's row not counted, a rate rule's row with a line discount counted, a return and an online order exempt, a manager's POS sale held, a profile with 0 under POS Settings with a limit, a negative setting refused, verifies **AC-26**, **AC-27**
- Python: a sale in another currency, and a limit so small it rounds to 0 there, verifies **AC-29**
- Python: `discount_limit_message` in a preview and on loading a held sale matches what the save refuses with, in each case above; it is empty on a submitted sale after the limit drops, and that sale can be paid, verifies **AC-31**, **AC-32**
- Python: a line and a sale above both limits, with each limit the lower in turn; an ordinary invoice of a user held to the limits refused at save and at submit; a line discount that meets a rate rule still counts, verifies **AC-27**, **AC-28**, **AC-31**
- Node: what is left for a line and for a sale, quick picks hidden by it, the field message; Pay blocked by the button, `handlePaymentAction` and the shortcut; a checkout that finds the warning stops with no payments left on it, also when the total changed; a lower value is applied above the limit; exactly the maximum percent of 10.05 is allowed; a held sale reopened from memory is loaded again; a foreign sale shows its own currency, verifies **AC-30**, **AC-31**, **AC-32**
- Browser, phone and web (Classic and Modern): go above each limit by changing the cart, see the warning and the blocked Pay, remove the discount and pay, verifies **AC-31**

## Build plan

Tracer Bullet: each slice works end to end on the phone and on the web before the next starts.

**Slice 1, the line button and sheet**
1. Build `DiscountEditor`, use it in the phone line sheet and a new web line dialog, and make `setPOSRowValue` clear the unused value, satisfies **AC-2**, **AC-3**
2. Add the line button to the phone cart and to `SelectedItemRow.vue`, and remove the row's discount fields and the keypad's discount cases, satisfies **AC-1**
3. Add the node and browser tests, satisfies **AC-1**, **AC-2**, **AC-3**

**Slice 2, the sale discount**
4. Add the invoice and row fields, the split in `calculate_invoice`, and the server checks, with Python tests, satisfies **AC-5**, **AC-6**, **AC-7**, **AC-8**, **AC-9**, **AC-11**, **AC-12**, **AC-20**
5. Add `drop_sale_discount`, drop it in a POS preview and refuse it in a save, satisfies **AC-13**, **AC-14**, **AC-15**, **AC-16**, **AC-24**
6. Give a return its share, satisfies **AC-10**
7. Add the sale control and sheet on the phone and web, the disabled reason, and the toast, with node and browser tests, satisfies **AC-4**, **AC-13**, **AC-14**, **AC-15**, **AC-22**
8. Stop a checkout whose total changed, and restore the discount on coupon Cancel, with node tests, satisfies **AC-23**, **AC-25**

**Slice 3, the maximum**
9. Add `max_discount_percent` to POS Settings and POS Profile, with the server check for lines and sales, satisfies **AC-17**, **AC-18**
10. Show it in the editor, satisfies **AC-19**

**Slice 4, words and docs**
11. Add the Swahili text, and "Line discount" and "Sale discount" to `GLOSSARY.md`, satisfies **AC-21**
12. Update `transactions/point-of-sale.mdx` and `transactions/discount-accounting.mdx` in `rarebooks-site`, with new screenshots, satisfies **AC-21**
13. Check on a real site, at phone and desktop width: a taxed sale, its receipt, a part return, and a rule taking the discount off, satisfies **AC-4**, **AC-7**, **AC-8**, **AC-10**, **AC-14**

**Slice 5, the maximum amount and the cart warning**
14. Add `max_discount_amount` to POS Settings and POS Profile and show it on both screens, replace `_validate_max_discount` with the one function for both limits, and refuse the sale in a save, with Python tests, satisfies **AC-26**, **AC-27**, **AC-28**, **AC-29**
15. Add the virtual fields, the cart warning on the phone and web, the blocked Pay, the stopped checkout, the reload of a held sale, and the Remove button on a ruled line, with Python, node and browser tests, satisfies **AC-31**, **AC-32**
16. Show what is left in the sheet, hide the quick picks above it, and add the field message, with node tests, satisfies **AC-30**
17. Add the Swahili text, "Cashier discount" to `GLOSSARY.md`, and the maximum amount to `transactions/point-of-sale.mdx` and `getting-started/roles-and-permissions.mdx` in `rarebooks-site`, with new screenshots, satisfies **AC-33**
18. Check on a real site, at phone and desktop width: a cart that grows past the amount, one that shrinks past the percent, a held sale after the limit drops, and a submitted sale paid later, satisfies **AC-31**, **AC-32**

## Consequences

**Positive**:
- Cashiers can see where to give a discount, and which lines have one, before they take payment.
- Tax, returns and reports stay right, because the split lives where they already look.
- Owners get limits they can set per counter, as a percent, an amount or both.
- A cashier learns that a sale is above a limit while building the cart, not from a refused payment.

**Negative / tradeoffs**:
- A shop with a standing pricing rule on a common item can rarely give a sale discount.
- On a taxed sale, 5,000 off saves the customer more than 5,000, because tax falls too. Cashiers may be asked about it.
- An item with any pricing rule on it, a free item offer included, loses its line discount field on the web, where a cashier could type one before.
- A cashier who may change rates can get around the maximum by lowering the price. This is true of the maximum amount too.
- The maximum amount is for one sale, so a cashier can split a large sale into several to give more.
- A percent the cashier gave early in a long sale can block Pay later, once the cart has grown. The warning says what is allowed, and the cashier has to lower it by hand.
- A maximum set only in POS Settings does nothing for a counter that uses a profile. The field says so, but it can still surprise an owner.
- With POS on, the limit also covers ordinary sales invoices made by users who can't change POS Settings, as the discount switch does today.
- The shared invoice calculation changes, so a mistake there would reach every invoice. The existing suites are the guard.

**Neutral**:
- Shipments made from a POS sale don't show the sale discount. It is about billing only.
- Past sales need no change: with the new fields empty, their totals stay as they are.

## Follow-up

- [ ] Refresh the settings when the POS opens, so an installed phone app follows a change made on another device without a full restart
- [ ] A manager's approval at the counter for a discount above the maximum
- [ ] An agreed final price, where the cashier types what the customer will pay
- [ ] Hold rate changes to the maximum too, if owners find cashiers getting around it
