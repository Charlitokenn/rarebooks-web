# 0045. Online orders in Books: rationale

Decision record for [index.md](index.md). /develop builds from index.md; this file explains why.

## Context

Spec 0044 lets a guest place an order, but staff can only read it in Desk. The store stays hidden until they can work it.

Three facts about Books shape the design. A submitted payment can't be matched to an invoice later: its references are set before it is submitted. A shipment refuses to take stock below zero. And saving or submitting a sales invoice works out its prices again, from pricing rules, the item's tax, the customer's currency and POS limits, while the buyer was promised one exact total.

Orders are worked by several people, often on phones with weak signal, so the same order will be tapped twice. Counter sales ignore holds on purpose, so some orders will be short. Deliveries are sold from the stock of all locations together, so a delivery can be short at its own location from the start.

Buyers pay the shop directly, so Books only knows about money when staff say so. Orders hold names, phones and addresses.

## Options considered

### Option 1: Post everything at fulfil

Mark as paid records facts on the order. Fulfil posts invoice, shipment and payment in one transaction.

**Pros**:
- One moment to get right, and cancelling before it has nothing to undo.
- Uses today's invoice, shipment and payment code.

**Cons**:
- Prepaid money is missing from the accounts until fulfil.

### Option 2: Invoice and payment when paid, shipment at fulfil

**Pros**:
- Account balances are right the day the money comes in.

**Cons**:
- Income shows before goods leave.
- Cancelling a paid order must reverse an invoice and a payment, and the two halves can drift apart.

### Option 3: An advance payment when paid, matched at fulfil

**Pros**:
- The cleanest accounting: money at once, income at fulfil.

**Cons**:
- Books can't match a submitted payment to a later invoice. That is a feature of its own, for every payment.

### Option 4: Open a prefilled invoice for staff to submit

A "Create invoice" button like the one on quotes.

**Pros**:
- The least new code, and staff know the screen.

**Cons**:
- A draft reprices on each save, and staff could edit what the buyer agreed to.
- Payment and shipment become separate steps, so an order can end half done.

## Rationale

Exactly once and the agreed total decide it. With one posting moment, one lock and one status check cover both. Options 2 and 4 spread a sale over several steps that can be repeated or left half done, and Option 3 first needs a new accounting feature. The cost, late account balances, is limited by dating the payment to the day it came in, so the bank account matches the bank statement once the order is fulfilled.

**Methods that take a name.** The form layer normally sends its whole copy of a document. An order holds money the browser must not decide, so each action reads the order itself under a lock.

**A flag and a link on the invoice.** The link is what people and reports see, and its unique index is the last guard against a second sale. It can't be what turns repricing off, since any API caller could send it to get past POS price limits. A Python flag that only fulfil sets does that, and the invoice refuses the link without it. Runner up: a stored check on the invoice.

**The link lives on the invoice only.** With links both ways, neither record could ever be deleted.

**The shop lock for coming back.** While its hold runs, an order's stock is already counted. Once the hold ended, another buyer may have been promised the unit, so bringing the order back is the same question as placing one and needs the same lock. Fulfil always takes it, since the hold can end while it waits. Runner up: only the order row lock, which leaves a gap where the last unit is promised twice.

**Refuse when the tax changed.** Rates change once in years. Storing each order's rates would add a table for that one case, and could post a rate that is no longer legal.

**An hourly job that only tidies.** Holds already end by themselves, so a late or missed run costs nothing. "Hold ended" covers the gap.

**Order pushes run in a job.** Finding who may see an order takes time, and checkout holds the shop's lock. The shared push guard also logs local values, which would include the buyer's details.

**Payment push when marked paid.** Without this rule, a prepaid order would push "Payment received" days late. It names the order, not the customer, whose name can hold a phone number.

**Actions say what staff saw.** A lock alone stops two sales, not a decision made on an old screen. Sending the paid state is enough, since it is the only thing that changes what staff are asked.

**Ship from.** The engineer first chose to always move stock first. That contradicted spec 0040 AC-17, and deliveries are sold from all locations, so they chose to keep 0040: staff pick the location for a delivery, never for a pickup.

The engineer chose these in the design conversation: unpaid fulfil as staff see fit, no part fulfilment, late payment only with stock left, refunds by hand, undo until fulfilled, one tap to keep longer, Users and Managers for every action, no buyer details in a push, one payment for the full total, no Ready step, all three contact buttons, loyalty points as on any sale, English buyer messages, no sidebar count, and stores already switched on going live with the update.

A second model cross checked the draft on 2026-12-25. The engineer approved all 15 recommended fixes: among them the paid state check, the push texts, one rule for where an order ships from, the history block, and the wider deploy check.
