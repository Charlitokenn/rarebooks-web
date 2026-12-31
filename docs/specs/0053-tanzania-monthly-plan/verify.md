# Verify: Tanzania monthly plan · spec 0053 · updated 2026-12-31

_Steps derived from the acceptance criteria of spec 0053. `/check verify` runs these; `/test` locks the durable ones._

Start with a control site and two hosted shops linked to it, one with the country Tanzania and one abroad. On the control site, Books Lipa Namba Settings has a number, a name and a payment image with no amount on it. Give the Tanzanian shop's record an owner email.

## UI / manual

Prices
- [ ] Open Books Plan after `bench migrate` → one Lipa Namba Monthly plan at TZS 40,000 and one Yearly at TZS 400,000, both enabled, and no ClickPesa plan → AC-1, AC-18
- [ ] Open the Tanzanian shop's Subscription page → Monthly TZS 40,000 and Yearly TZS 400,000 side by side, Yearly says "Save TZS 80,000", Monthly is picked → AC-5
- [ ] Set `monthly_price_tzs` to 35,000 on that shop's Books Hosted Site, wait for its one hour plans cache to end, open the page again → Monthly shows TZS 35,000, another shop still shows TZS 40,000 → AC-2, AC-3, AC-4
- [ ] Set the price back to 0 → the default price returns. Type a price below zero → the save is refused → AC-2
- [ ] Change a price as someone who isn't a Billing Manager → refused. As a Billing Manager → the change is in the version history → AC-2

The Subscription page
- [ ] Pick Yearly, then Monthly → the amount beside the number follows. Copy copies the number → AC-5
- [ ] Pick a plan with the keyboard only, at 375 and at 1280 pixels wide → it works, with no sideways scroll → AC-21
- [ ] Switch to Swahili → every text in the panel is in Swahili → AC-21
- [ ] Stop the control site and open the page → the last prices show, with no error → AC-6
- [ ] The same on a shop that never fetched a price → "Ask us for the amount." and the error with Retry inside the panel → AC-6
- [ ] Open the page on the shop abroad → its PayPal plans as before, no panel. On a shop with no country → "Finish setup first." → AC-5
- [ ] Call `start_checkout` on the Tanzanian shop → refused with "Pay by Lipa Namba on the Subscription page." → AC-7

Recording and confirming
- [ ] Record a Monthly payment of 3 months → expected amount TZS 120,000. Choose Yearly → 12 months and TZS 400,000. Back to Monthly → 1 month → AC-8
- [ ] Confirm the expected amount → the shop unlocks, the receipt shows the months, `auto_renews` is 0 → AC-12
- [ ] Confirm a different amount with no reason → refused. With a reason → confirmed, and the record keeps the reason, both amounts and who confirmed → AC-9
- [ ] Confirm one month paid during the trial → it starts the day after the trial ends → AC-10
- [ ] Confirm one month paid 3 days after `paid_until`, then on another shop 10 days after → the first carries on from the old end, the second starts the day it paid → AC-10
- [ ] Confirm one month that starts on 31 January → paid until 28 February, and the next month ends on 31 March → AC-11

Time and reminders
- [ ] Put a monthly shop 8 days before `paid_until`, then 7 → the renew notice shows only at 7. A yearly shop shows it at 14 → AC-13, AC-15
- [ ] With "Send reminder emails" off, run the hourly job → no email. Turn it on → one email when the notice starts and one the day after `paid_until`, in the shop's language, never twice → AC-14
- [ ] Record a payment as `Reported` and run the job → no reminder email → AC-14
- [ ] Record a payment on a shop due for removal → the drop is refused with "the site has a Lipa Namba payment waiting for confirmation" → AC-16

The marketing site
- [ ] Open the homepage and `/pricing` from Tanzania → TZS 40,000 a month leads, "or TZS 400,000 a year, 2 months free", the Monthly card is first and highlighted → AC-20
- [ ] Open the same pages from another country → USD prices, Yearly first, as before → AC-20
- [ ] Read a compare page, the pricing FAQ, terms and privacy → they match, and none says 300,000 or ClickPesa → AC-17, AC-20

## Value sources

- [ ] A test plan on a shop with its own price → the test plan's own amount wins → AC-3
- [ ] A USD plan on a shop with a TZS price → the plan's amount, unchanged → AC-3
- [ ] A shop with `billing_period` Yearly → Yearly is picked first. With no period → Monthly → AC-5
- [ ] A shop whose yearly price is not below 12 months → no "Save" line → AC-5
- [ ] Change a plan's price after a payment is recorded → the record keeps its price until you change its period or months → AC-8
- [ ] A payment made at 23:30 in Dar es Salaam, with the server in UTC → the period uses the shop's day → AC-10
- [ ] A shop in another time zone → its reminder goes out from 08:00 there → AC-14
- [ ] Look at the live payment image before the release → no amount is printed on it → migration plan, step 1

## Commands

- [ ] Control site: `bench --site <site> run-tests --app rarebooks_control` → passes → AC-1 to AC-3, AC-8 to AC-19
- [ ] Control site: `bench --site <site> run-ui-tests rarebooks_control --headless` → passes → AC-8, AC-9
- [ ] Customer site: `bench --site <site> run-tests --app frappe_books` → passes → AC-4 to AC-7, AC-13, AC-18
- [ ] Customer site, in `frontend/`: `yarn test && yarn test:ui` → passes → AC-5, AC-6, AC-21
- [ ] Marketing site: `npm test && npm run check` → passes → AC-20
- [ ] Run each migration patch's `execute()` a second time → no payment, plan or price changes → AC-18
- [ ] In each repo: `git grep -il clickpesa -- ':!docs' ':!CHANGELOG.md'` → only migration patches and their tests → AC-17
- [ ] `cmp` the three `signing_vectors.json` files → the same byte for byte → AC-19

## Acceptance criteria coverage

- AC-1 to AC-4: prices · AC-5 to AC-7: the Subscription page · AC-8 to AC-12: recording and confirming · AC-13 to AC-16: time and reminders · AC-17 to AC-19: commands · AC-20: the marketing site · AC-21: the Subscription page
