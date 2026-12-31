# 0053. Rationale: Tanzania monthly plan, prices per site, and ClickPesa removed

The build spec is in [index.md](index.md).

## Context

Tanzanian shops can only pay for a whole year today. The marketing site asks TZS 300,000 at once, which is a lot for a small shop just off a free trial. You want a monthly price of TZS 40,000 that you can change for everyone or for one shop.

ClickPesa was built as the main way to pay in TZS (spec 0008), but no live shop ever used it and it won't be used again. M-Pesa Lipa Namba was added as a backup for when ClickPesa failed (specs 0034 and 0035). In the code, the word "ClickPesa" has come to mean two things: the payment provider, and "this is a Tanzanian site". The offered plan, the price, the panel and the payment record all hang on it, so deleting the provider alone would leave Tanzanian sites with nothing to pay for.

Paying by the month also strains rules made for a year. A renew notice of 14 days is half a month. Free days for paying late add up to about 84 a year. A forgotten renewal comes 12 times more often, and nothing renews on its own.

Payment data here is a transaction ID, an amount and a time. No card data or PIN is handled, so card rules (PCI DSS) don't apply. The version history and payment events are the audit trail and must stay.

## Options considered

### Option 1: Lipa Namba as a real provider, with optional prices on the site

Books Plan gets Monthly and Yearly rows for Lipa Namba. Each hosted site can carry its own two prices.

**Pros**:
- Uses the plan list, the signed `get_state` answer and the confirm step that already exist.
- One edit changes everyone, one field changes one shop, and both are in the version history.

**Cons**:
- Touches three repos, and needs a careful order of release.
- An own price has no end date, so a promotion must be cleared by hand.

### Option 2: Price groups

Named groups such as Standard and Early shops, each with prices, and every site in one group.

**Pros**:
- Better when many shops share a few prices.

**Cons**:
- A new DocType and a required link on every site, for a need you don't have yet. One special shop needs a group of its own.

### Option 3: Keep the ClickPesa name inside, remove only the calls to it

Delete the provider module and webhook, and leave "ClickPesa" as the internal name for Tanzanian plans.

**Pros**:
- The smallest change, with no data to move.

**Cons**:
- You asked for complete removal, and the name would mislead everyone who reads the code or a payment record.

### Option 4: Replace ClickPesa with another gateway now

**Pros**:
- Payments confirm themselves, which suits monthly billing best.

**Cons**:
- Needs a provider choice, a contract and a second integration before any shop can pay monthly. You chose to do this later.

## Rationale

Option 1 fits because the parts already exist. The control site already sends each site its plans, so sending a different amount to one site changes nothing in the contract between them. Since no real ClickPesa payment exists, a direct switch is safe, and running old and new side by side would only add work.

The choices made on the way:

- **Prices belong to the currency, not to the provider.** The fields are named `..._tzs` and `pricing.py` keys on TZS, so a later gateway uses the same prices. That, with one shared `apply_paid_period`, is all the preparation a gateway needs. No unused hooks are built.
- **0 means the default price, not free.** Frappe stores an empty whole number as 0, and a free site already has its own switch (`exempt`).
- **Late payments count from the old end during grace, and from the payment day after it.** A shop had full access in grace, so it pays for those days. It had no use of its books while locked, so it doesn't pay for those. The statement time decides, because your delay in confirming isn't the shop's fault. The same rule covers yearly, so there is only one to explain and test.
- **Clamped months don't lose days.** The old formula turned 31 January plus 1 month into 27 February, which is 28 days for a full price. The new one gives 28 February and then lines up with the calendar month.
- **A different amount needs a reason, not an edit.** The expected amount stays as it was worked out, so the record always shows what was asked, what came in and why you accepted it.
- **The email comes from the control site, the push from the shop's own site.** The control site already sends receipts and removal emails and knows the owner's address. The push already follows the clock, so moving the notice day is enough. The runner up was sending both from the shop's site, but a hosted site may have no working email.
- **Removal waits for a payment under review.** With automatic checkout, a check on recent checkouts was enough. Now a shop can have paid while its record still waits for you, and removing it would destroy a paying shop's data. If the removal had already started, the record moves it back a step, because otherwise the payment would block the removal while the removal blocked the payment.
- **The control site is released first.** An older customer site copes with a control site that has no ClickPesa plan, since that is the backup case it was built for. The other order would show Tanzanian shops no current price at all.
