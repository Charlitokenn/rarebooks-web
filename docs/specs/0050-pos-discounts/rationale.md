# Rationale: 0050. POS discounts

The decision record behind [index.md](index.md). You don't need it to build or check the feature.

## Context

The phone app and the web app are one Vue app with two layouts, over the same server code. Today:

- A line discount shows only when `enable_discounting` (Accounting Settings) is on, and can be edited only when `can_edit_discount` (the POS profile, else POS Settings) is on. The server checks both.
- On the web, the two discount fields sit inside an opened cart row. On the phone, the only field is Discount %, in a sheet that opens when you tap the item's name. The phone has no fixed amount, and its cart line does not show that a discount was given. A real shop with both settings on could not find it.
- There is no discount on the whole sale, and no limit below 100%.
- Every total comes from `calculate_invoice` in `frappe_books/accounting/invoice.py`. The Discount line, the ledger posting, the GST report, the best sellers chart and the receipt all follow each row's `item_discounted_total`.
- Pricing rules and coupons (a coupon turns on a pricing rule) are applied again on every preview and save. Rules apply without the cashier doing anything.
- A POS preview takes off a coupon that no longer applies, while a save refuses it. The POS then tells the cashier.

Added on 2026-12-30, once slices 1 to 4 were built: the maximum was a percent only. A percent is a weak limit on a very large sale, where 10% can be more money than the owner agreed to. The built limit was also checked only at save, so a cart that changed after the discount was given could be refused as the customer paid.

## Options considered

### Option 1: Keep the typed discount on the invoice, and store each row's share apart (chosen)

The invoice holds what the cashier typed. The server works out a share per row, and takes it off the row's discounted total.

**Pros**: tax, posting, reports and receipts follow with no change. Removing the discount leaves nothing behind.
**Cons**: new fields on two doctypes, and a split that must be rounded with care.

### Option 2: Write the split into the rows' own discount fields

**Pros**: no row field, and no change to the totals.
**Cons**: the next preview can't tell a split from a discount the cashier typed. That breaks changing it, removing it and the rule against combining.

### Option 3: One amount off the grand total, not split

**Pros**: the simplest sum.
**Cons**: tax would be charged on money the customer never paid. Part returns, the GST report and item sales would each need a rule of their own.

### The maximum amount (added 2026-12-30)

**What it measures**
- **The whole sale, all cashier discounts added up (chosen).** One figure the owner can reason about, however the cashier spreads the discounts.
- Each discount alone. Simpler to check, but ten small line discounts would pass where one large one is refused.

**With the percent**
- **Both apply, the lower wins (chosen).** The percent guards small sales and the amount guards large ones.
- One or the other, picked by a switch. One more setting, and it gives up one of the two guards.

**When the cart goes above a limit after the discount was given**
- **Keep the discount, warn, and block Pay (chosen).** The cashier decides what to do, and knows before the customer pays.
- Lower it to the limit by itself. Smooth, but the price changes without anyone choosing it.
- Take it off, as when an amount is more than the sale. The cashier would lose a discount that may be nearly right.

**Where the warning comes from**
- **The server sends the reason with each preview (chosen).** One rule and one text for the cart and the save.
- The client works it out. It would be a moment faster, but the client can't tell what a pricing rule changes on a row, so it could block Pay for a discount a rule gave, or miss one the cashier gave.

## Rationale

Everything downstream already reads `item_discounted_total`, so putting the share there is the smallest change that keeps tax and returns right. Option 2 looks cheaper, but previews run on every cart change and would mix the two kinds of discount within seconds. Option 3 breaks tax.

Never combining discounts was the engineer's choice over applying them on top. It protects margin and makes the maximum simple, since a sale carries one kind of cashier discount. The price is that a shop with a standing pricing rule on a common item can rarely use sale discounts.

Two smaller calls:
- **A fixed amount that no longer fits the cart comes off** (AC-15). The runner up was to refuse the cart change, which would stop a cashier from removing an item.
- **A discount that goes above a maximum because the cart changed stays on.** At first only the save refused it. Since the update of 2026-12-30, the cart warns and Pay is blocked, for the percent and the amount alike. The save still refuses it, as the last word.

Two calls I made for the update, open to change:
- **The values the POS needs are virtual fields**, not stored ones. A stored value would be out of date on a held sale after the owner changes the limit. The invoice already has virtual fields that work this way.
- **The sheet still does a small sum of its own** to find what is left for a line, because it must answer while the cashier types. If it is ever wrong, the server's warning follows with the next preview.

A cross check by another model led to these, which you accepted: a lower discount is always applied, a line that a rule lands on keeps its Remove button, every message names the lower limit, and the limit message comes first at checkout.
