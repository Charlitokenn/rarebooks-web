# Verify: POS discounts · spec 0050 · updated 2026-12-30

_Steps derived from the acceptance criteria and the Value sourcing table of spec 0050. `/check verify` runs these; `/test` locks the durable ones._

Start with a local site: POS and **Enable Discount Accounting** on, **Can Change Discount** on in the POS profile in use, an open shift, one item with 18% tax and one without. Reload the POS after each settings change. Run each UI step at desktop width and at phone width unless it says otherwise.

## UI / manual

- [x] Add an item with both switches on, then with **Can Change Discount** off, then on a site where **Enable Discount Accounting** was never turned on (it can't be turned off again) → the line and sale buttons show only with both on → AC-1, AC-4
- [x] Web: repeat with **POS UI** set to Classic and to Modern → both show **Add discount** on the line → AC-1
- [x] Give a line 10%, then an amount of 2 → the button reads "10% off", then "2.00 off"; the first value is gone → AC-1, AC-3
- [x] Quantity 3, line amount off 2 → 2 comes off the whole line, not 6, and "Amount after discount" is the line's amount less 2 → AC-2
- [x] Switch between **%** and **Amount** without typing → nothing changes. Click **None**, then try **Remove discount** → the discount clears → AC-3
- [x] Let a pricing rule price a row, add a free item, open a return → no **Add discount** on any of them → AC-1
- [x] Sell items of 60,000 and 40,000, both with 18% tax, with a sale discount of 5,000 → net 100,000, tax 17,100, grand total 112,100 on the cart, the sheet and the payment screen → AC-4, AC-7, AC-8
- [x] The same sale with **Apply Discount After Tax** on, 10% off → tax stays 18,000, discount 11,800, grand total 106,200 → AC-7
- [x] Give 10%, then change a quantity → the amount off follows the cart. Give an amount, then change a quantity → the amount stays → AC-5
- [x] Pay the taxed sale and open its receipt → one Discount line with the full discount, and no other change → AC-8
- [x] Open that sale in the Sales Invoice form → Sale Discount Type and its value show read only; a sale without one shows neither → AC-8, AC-12
- [x] Return one of its two items → the refund is that item's price less its share, tax included. Return a whole sale → the refund is exactly what was billed → AC-10
- [x] Redeem loyalty points on a sale with a sale discount → points come off after it, and new points are earned on the total after it → AC-11
- [x] Give a line discount → **Add sale discount** is disabled and says "Remove the item discounts first." Give a sale discount instead → the lines have no **Add discount**, and the phone's line sheet says why → AC-13
- [x] Let a pricing rule apply → the disabled button names the rule, not item discounts, though the rule also filled the row's discount → AC-13
- [x] Give a sale discount, then raise the quantity until a pricing rule applies → it comes off with a message → AC-14
- [x] Give a fixed sale discount, then remove items until it is more than what is left → it comes off with a message. Remove the last item, or click **Clear cart** → no message, and the next sale starts without it → AC-15
- [x] Take a sale discount off yourself → no message → AC-14, AC-15
- [x] Hold a sale with a sale discount, add a rule that applies to it, open the held sale and pay → it is never submitted at a total the cashier did not see → AC-16, AC-23
- [x] Give a fixed sale discount, then pick a customer with another currency → it comes off with a message. Repeat with a percent → it stays → AC-22
- [x] Give a sale discount, apply a coupon in its dialog, click **Cancel** → the sale discount is back → AC-25
- [x] Turn off **Can Change Discount** with a held sale that has a sale discount, then open it → the control shows, and offers only **Remove discount** → AC-4
- [x] Set **Maximum Discount %** to 12.5 in the profile → the sheet says so and offers only None, 5% and 10% → AC-17, AC-19
- [x] With that maximum, type 13%, then an amount above 12.5% → a message at the field names the highest amount, and the total does not change → AC-19
- [x] POS Settings maximum 5, profile maximum 0 → a 50% discount is allowed under the profile, and refused on the default counter → AC-17, AC-18
- [x] Switch the user to Swahili → every new label, message and setting is in Swahili and fits on the phone → AC-21
- [x] Read the Point of Sale and Discount Accounting docs pages → they cover the two switches, the button, the sale discount and the maximum → AC-21

## Value sources

One step for each row of the Value sourcing table that the steps above don't already vary.

- [x] Line button, whether discounts are allowed: sell under two profiles, one with **Can Change Discount** on and one off, with POS Settings set the other way → the profile in use decides → AC-1
- [x] Line button, whether a rule prices the row: use a rule that sets a rate, not a discount → the button still hides → AC-1
- [x] Line button text: give 7.5% and an amount in a currency with no decimals → the text shows what was typed, in the sale's currency → AC-1
- [x] Line sheet, discount and amount after it: a taxed line with **Apply Discount After Tax** on → the two add up to the taxed amount, as on the saved row → AC-2
- [x] Sale control, type and value: give a discount, hold the sale, reload the page, open it → the same type and value show → AC-4
- [x] Sale control and sheet, amount off: 33.33% off three equal rows → the amount shown equals **Discount** on the saved invoice, to the cent → AC-4, AC-6
- [x] Sale sheet, grand total: a taxed sale with redeemed points → the sheet, the pay button and the saved invoice agree → AC-4, AC-11
- [x] Highest amount in the field message: maximum 12.5% on a line of 333.33 → 41.67 is allowed and 41.68 refused, at the field and by the server → AC-18, AC-19
- [x] Maximum: change it in POS Settings while a profile is in use → the sheet does not change → AC-17
- [x] Reason on the disabled button: a rule and a line discount on the same sale → the rule is named first → AC-13
- [x] Message when it comes off: click **Remove discount**, then let a rule apply → no message, as nothing was there to take off → AC-14
- [x] Receipt and payment screen, Discount: compare both with **Discount** on the saved invoice → equal → AC-8

## Commands

Run these from the bench, and the frontend ones from `frontend/`.

- [x] `bench --site <site> run-tests --module frappe_books.tests.test_sale_discount` → 25 tests pass → AC-5 to AC-12, AC-16 to AC-18, AC-20, AC-24
- [x] `bench --site <site> run-tests --app frappe_books` → no failure that is not also there before this feature → AC-20
- [x] `yarn test` → all pass → AC-3, AC-13 to AC-15, AC-19, AC-22, AC-23, AC-25
- [x] `yarn test:ui pos-discounts mobile-pos pos-layout pos-profiles` → all pass → AC-1 to AC-4, AC-13 to AC-15, AC-19, AC-25
- [x] As a user who can't change POS Settings, `PUT` a sales invoice that is not POS with a line discount above the maximum → refused → AC-18
- [x] `PUT` a draft sales invoice that is not POS with `sale_discount_type` set → refused → AC-12
- [x] `PUT` a POS draft with a made up `sale_discount_share` on a row → the server replaces it → AC-6
- [x] Save a POS draft that has a sale discount from the Sales Invoice form after a rule starts to apply → refused with a message, and the discount is still there → AC-24
- [x] Submit a sale with a sale discount → the ledger debits the discount account with it; the GST report and best sellers count the amounts after it → AC-9

## Acceptance criteria coverage

AC-1 to AC-5, AC-7, AC-8, AC-10 to AC-17, AC-19, AC-21 to AC-23 and AC-25 have UI steps. AC-6, AC-9, AC-18, AC-20 and AC-24 are covered by the commands and the value source steps.
