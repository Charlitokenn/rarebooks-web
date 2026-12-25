# 0044. Store checkout: rationale

Decision record for [index.md](index.md). /develop builds from index.md; this file explains why.

## Context

> ⚠️ Premise note: Specs 0041 and 0043 make this feature the moment the store goes public. Staff can't see online orders in /books until feature 45, so a public store would take orders nobody can work. The engineer agreed to keep the preview flag until spec 0045 ships.

The store has a listing, item pages and a cart, but a buyer can't order. The scope asks for guest orders with no account, every price worked out again on the server, no way for two buyers to get the last unit, a buyer who becomes a Customer, no second order from a repeated form, and limits on bots.

Stock in Books is a sum over ledger rows by location. The store promises delivery from the total across locations, but pickup from one point. A shop also sells at the counter all day, so anything online that blocks the counter costs real money. Buyers use cheap phones on weak networks, where a lost answer after a saved order is normal, and many share one carrier IP, so IP limits alone say little.

MariaDB fixes what a transaction sees at its first plain read. A request that reads, waits for a lock and reads again still sees the old stock. MariaDB 11.8 can also refuse such a locking read with error 1020, which Books has met in POS.

Orders hold buyers' names, phones and addresses, so what a guest link shows, who among staff can read them, and how they are deleted all matter. No payment data is handled: buyers pay the shop directly.

## Options considered

### Option 1: New Books Online Order, holds worked out from open orders

A plain record with copied values. Availability subtracts the rows of open orders that are paid or not lapsed.

**Pros**:
- Nothing reaches the ledger until staff act.
- Copied prices keep the buyer's agreement safe from later changes.
- A lapsed hold frees itself; there is no second record to keep in step.

**Cons**:
- A new DocType, series and permissions, and spec 0045 must turn it into an invoice.
- Every availability read joins open orders.

### Option 2: Sales Quote with a separate hold record

Orders are quotes, which already become invoices, and a hold table keeps quantities.

**Pros**:
- Reuses a document staff know and its mapper.

**Cons**:
- Quotes have no phone, address, payment choice or paid mark, and real quotes would mix with web orders.
- Quotes reprice through pricing rules.
- Holds and orders are two records that can disagree.

### Option 3: Draft Sales Invoice per order

Each order is an unsubmitted invoice.

**Pros**:
- The shortest path from order to sale.

**Cons**:
- Saving a draft reprices it, so the agreed total can move.
- Bot orders fill the invoice list and use up invoice numbers.
- Guest code would write an accounting document.

## Rationale

The agreement with the buyer decides it. Only a record of its own can hold the exact prices, taxes, pickup point and payment text the buyer saw, and stay out of the accounts until staff act. Working holds out from orders removes the drift between a hold and its order, and makes release a matter of time instead of a job that must run.

**One lock per shop, not item locks.** Stock postings lock item rows. Checkout could lock the same rows, but then a slow order would delay a POS sale, and the double submit, phone cap and customer match would each need their own guard. Since holds bind the store only, checkout never has to exclude the counter. One lock that only checkout takes covers all four cases. The DocType row is used because it always exists and is written only by a migration, while a single's rows are deleted and written again on each save. Runner up: locking the item rows.

The order of the lock and the first read was tried on a scratch MariaDB 10.11 with `innodb_snapshot_isolation` on, using two connections. With the lock first, the waiting request saw the new order. With one plain read before the lock, it did not, and no error was raised. `FOR UPDATE WAIT` was tried there too: it gave up on time with error 1205. CI runs 11.8, so the test in index.md repeats this there.

**The pickup rule.** With 2 units at D and 5 at S, a delivery order for 4 is held at D. Counting S alone would still offer 5 there, though only 3 are left in the shop. Taking the smaller of the location's and the shop's remaining stock closes that gap.

**Comparing the whole order, not only the total.** `build_cart` lowers quantities and leaves lines out. Two changes could cancel out in the total and still send the buyer something else.

**A key made by the browser.** The server can't tell a retry from a second order by its contents, because a buyer may really want the same thing twice. The key is kept through a reload, since that is what people do after an error.

**Customer at placement, matched by phone.** The scope asks for it, and spec 0045 gets a customer on every order. Phone is the one thing a buyer always gives and that a shop recognises. The match is one way: the buyer learns nothing from it, and the customer's record never changes.

**Length check for phones.** `is_possible_number` checks the length only. The stricter check depends on number ranges that go out of date, and would turn away a real buyer on a new prefix.

**Built in limits.** The hold time and the cap of 3 bound what one phone number can block. Turnstile would need every shop's own domain registered and an outside script on a page meant to be light. It is the runner up if abuse shows up. A cap on open orders for the whole shop was turned down: a script that fills it would block every real buyer, which is worse than held stock. Bulk cancel in spec 0045 is the answer instead.

**Agreed prices over pricing rules.** Applying rules in the cart would reopen a finished feature with free items and coupons. Changing a price after the buyer agreed breaks the store's main promise.

**Number starts at 1.** Other series start at 1001. The engineer chose `WEB-0001`.

The engineer chose each of these in the design conversation. They added a second phone number to the recommended fields, and chose to follow the current store look.

**What the cross check changed.** A second model read the draft. It confirmed the lock order and the hold rule, and found gaps now closed in index.md: the buyer's own hold hiding their order after a lost answer, an old key returning an old order, silent changes on the checkout page, the lowercase country code, buyer details in Error Log and Deleted Document, a customer saved without an order, long lock waits, and unnamed texts.
