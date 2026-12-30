# Frappe Books

Frappe Books is small-business accounting, inventory and point of sale on Frappe Framework, used through the /books app.

## Invoicing

**Invoice kind**:
Whether an invoice is a sale, a purchase or a quote, which decides its party role, ledger account type, item account and posting side.
_Avoid_: transaction type

**Return**:
A credit note or debit note that takes back at most what its original invoice sold or bought of each item and batch, and only serial numbers no earlier return took back.
_Avoid_: refund invoice, reversal

**Settlement**:
Applying payments to an invoice's outstanding amount, where a return counts as negative.
_Avoid_: reconciliation, allocation

**Due**:
The positive amount still to pay on an invoice, or still to refund on a return.
_Avoid_: balance, outstanding (for the unsigned amount)

## Inventory

**Stock transfer**:
A Shipment or Purchase Receipt: the document that moves an invoice's stock out of or into a location.
_Avoid_: delivery note, goods receipt

**Automatic transfer**:
The stock transfer an invoice makes when it is submitted, for the stock no transfer it bills has moved.

**Stock unit**:
The unit an item's stock is counted in; a row may sell or buy it in another, its transfer unit.
_Avoid_: base unit, UOM

**Invoice–transfer link**:
An invoice and the stock transfer that moves its stock, either the one it bills or the one made automatically when it is submitted.

**Stock posting**:
A transfer's stock ledger entries, their FIFO costs and the general ledger entries for them, including the later entries they restate.
_Avoid_: stock entry

## Point of sale

**POS shift**:
The period a cashier works the counter, opened with counted cash and closed with counted cash.
_Avoid_: session, register

**Cash method**:
A payment method of the Cash type; the counted drawer covers all of them.

**Cart**:
The rows of a POS sale and the rules for changing them: one quantity unit, the stock check and the serial numbers each row needs.
_Avoid_: order, selected items

**Line discount**:
A discount a cashier types on one cart row, as a percent or an amount off the whole line. A discount that a pricing rule or coupon gives is not one.
_Avoid_: item discount (in code and docs), row discount

**Sale discount**:
A discount a cashier types once for the whole POS sale. The server splits it over the rows, and it never combines with line discounts, pricing rules or coupons.
_Avoid_: invoice discount, cart discount, order discount

**Cashier discount**:
What a cashier takes off a POS sale with line discounts or a sale discount, as the money really taken off. What a pricing rule or coupon gives is not one. The maximum discount limits cover only these.
_Avoid_: manual discount, staff discount

**Tender**:
What the cashier takes for a POS sale: payment method, amount, reference and clearance date.
_Avoid_: payment details

**POS checkout**:
Paying for a POS sale with its tender and submitting it, or paying the rest of a submitted sale.
_Avoid_: transaction

## Online store

**Online store**:
The shop's public website at its own address, where guests browse published items and place online orders without an account; staff keep using /books.
_Avoid_: webshop, e-commerce site, storefront

**Published item**:
An item a Books Manager has marked to show on the online store; only items that are sold, without batch or serial tracking, can be published.
_Avoid_: live item

**Listed item**:
A published item the online store shows right now: still sold and without batch or serial tracking, checked again each time the list is read.

**Store open**:
The online store is turned on and the site is not locked; a locked site counts as closed whatever the switch says.

**Pickup point**:
A place the shop names for buyers to collect an online order, with its own address and the location its stock comes from.
_Avoid_: branch, store location

**Store cart**:
The buyer's list of items and quantities in their browser before checkout; not the POS Cart.
_Avoid_: basket, bag

**Online order**:
What a guest places through the store checkout; staff mark it paid, fulfil it into a sale, or cancel it in /books.
_Avoid_: web order, store sale, order (on its own)

**Items sold notification**:
The push Managers get for one item of a POS sale or a fulfilled online order: how many were sold, how many are left, what was paid and the discount.
_Avoid_: sale notification, item alert

**Hold**:
Stock an online order keeps aside at its location until it is fulfilled, cancelled or released.
_Avoid_: reservation, allocation

## Documents

**Preview**:
The server filling a document's values from its unsaved copy, without saving it.
_Avoid_: calculate, dry run

**Mapped document**:
A new, unsaved document that a server mapper builds from a saved document of another doctype, like a payment from an invoice.
_Avoid_: converted document, copy

**Field state**:
Whether a field is hidden, read only or required on a document right now.

**Missing field**:
A required field that is empty, which the form marks and the save refuses.
_Avoid_: mandatory error
