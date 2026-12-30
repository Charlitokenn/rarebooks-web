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

## Rationale

Everything downstream already reads `item_discounted_total`, so putting the share there is the smallest change that keeps tax and returns right. Option 2 looks cheaper, but previews run on every cart change and would mix the two kinds of discount within seconds. Option 3 breaks tax.

Never combining discounts was the engineer's choice over applying them on top. It protects margin and makes the maximum simple, since a sale carries one kind of cashier discount. The price is that a shop with a standing pricing rule on a common item can rarely use sale discounts.

Two smaller calls:
- **A fixed amount that no longer fits the cart comes off** (AC-15). The runner up was to refuse the cart change, which would stop a cashier from removing an item.
- **An amount that goes above the maximum because the cart shrank stays on**, and the save refuses it. Permission checks already run at save, and the message tells the cashier what to change.
