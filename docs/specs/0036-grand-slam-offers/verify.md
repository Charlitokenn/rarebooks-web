# Verify: grand slam offers on the marketing site · spec 0036 · updated 2026-12-09
_Steps derived from spec 0036 acceptance criteria. `/check verify` runs these; `/test` locks the durable ones._

Code lives in `rarebooks-site`. Run the commands from that folder.

## Promises to confirm before merge (AC-12)

You confirm each one yourself, because each is work you deliver by hand. Tick it only once you know you can keep it. If you can't, reword or remove it in the spec first, then in `src/constants/offers.ts`, `home.ts`, `pricingPage.ts` or `terms.ts` (the same rule as spec 0020 AC-11).

**Tanzania (Funga Daftari)**
- [ ] A ClickPesa yearly payment made during the trial (day 21 or earlier) is accepted, and the year starts when the trial ends (spec 0005) → AC-12
- [ ] Setup is done by day 3: items, prices, opening stock and the cashier → AC-12
- [ ] The Madeni transfer: every customer who owes the shop, with their balance → AC-12
- [ ] The day 3 call (first sales) and the day 14 call (first report) happen → AC-12
- [ ] Any balance that doesn't match the notebook is fixed free for 30 days after a free setup → AC-12
- [ ] The 3 month reward goes to every Tanzania yearly payer who records sales on 15 of their first 21 days and shares a WhatsApp status, added by hand on the control site (it extends `paid_until`) after you check both → AC-12
- [ ] You can set up 10 shops a month, and a payer is told the week their setup starts when the month is full → AC-12
- [ ] The Duka Linalingana refund: paid back by mobile money within 14 days of agreeing it → AC-12

**Abroad (The Weekend Switch)**
- [ ] The history import from QuickBooks, Sage, Tally or spreadsheets → AC-12
- [ ] The POS and barcode setup (items, price lists, cashier) → AC-12
- [ ] The month end review call → AC-12
- [ ] A typical import is done within a weekend of getting the files. If you can't confirm this, change the name to "The Easy Switch" (`abroadName` in `src/constants/offers.ts`) and the abroad hero title to `Switch your shop's books the *easy* way` (`src/constants/home.ts`) → AC-12
- [ ] The Switch Back Free refund: paid back through PayPal within 14 days of agreeing it → AC-12

**After any refund (both)**
- [ ] By hand on the control site: end the plan so the site turns read only that day, email the owner the records download, and remove the site 14 days later → AC-11, AC-12

## UI / manual

A real browser trips Clerk's handshake when the dev server has no valid Clerk secret key. If that happens, fetch the page HTML with a `cf-ipcountry` header (`curl -H "cf-ipcountry: TZ" http://localhost:4321/`) and load it into the browser with a `<base href>` added, as `/develop` did.

- [ ] Open `/` as a TZ visitor → hero title "Funga daftari. Know your shop from your phone in 3 days.", the lead and the price line "… about TZS 822 a day …" word for word; overline, screenshot, demo button, trust row, features and closing band unchanged → AC-1
- [ ] Open `/` as a US visitor and with no country header → the abroad hero word for word, "Yearly comes with a 60 day money back guarantee." → AC-2
- [ ] On `/` (TZ), the band at `/#pricing` shows Funga Daftari: overline, title, lead, six items, the Quick Start footnote under item 4, the Duka Linalingana box, the capacity line, then Start free trial, See full pricing, Talk to us → AC-3
- [ ] On `/` (US), the band shows The Weekend Switch with four items, its footnote, the Switch Back Free box, no capacity line, and the same three buttons → AC-4
- [ ] Signed in, the band's first button reads "Open your site" and goes to `/welcome`; See full pricing is unchanged → AC-5
- [ ] Prices show only on item 1 (both), and item 6 "worth TZS 75,000" (TZ); the footnote names TZS 75,000; no "total value" anywhere → AC-7
- [ ] Talk to us opens the chat (or email without it); each button sends its `cta_location` (`pricing`, `pricing_more`, `pricing_setup`) → AC-3
- [ ] `/pricing` (TZ): the plan card shows "Shop setup free when you pay by day 21, with a 60 day guarantee"; the setup band is "Everything in Funga Daftari" with the same offer; then "Have years of notebooks?" and the Digitize card (Ask us, reworded note and four features); no Quick start card; no extra trial button → AC-8
- [ ] `/pricing` (US): the Yearly card extra reads "History import and setup free during your trial, with a 60 day money back guarantee"; Monthly unchanged; "Everything in the yearly plan" with The Weekend Switch; no Free data import card, no Digitize card → AC-9
- [ ] The TZ pricing page never shows PayPal, USD or $; the US one never shows TZS or mobile money → AC-9
- [ ] Pricing FAQ: "Is there a money back guarantee?" right after "Can I cancel?", with the country's answer and a working link to `/terms` → AC-10
- [ ] Homepage FAQ "Can I bring my existing records?" and trial step 2 "Get set up" show the new text for each country → AC-10
- [ ] `/terms` shows a Refunds heading between "Plans and renewal" and "Your data", with the five bullets and a `mailto:` support link; the date at the top is 2026-12-09 → AC-11
- [ ] At 375 pixels wide, `/`, `/pricing` and `/terms` have no sideways scroll, and item prices sit under their text → AC-13
- [ ] The pricing page title, meta description, canonical and social card, and the homepage title, canonical and social card, are unchanged → AC-14

## Value sourcing (one step per source)

Change each constant locally, reload, check, then change it back.

- [ ] `hostedPlan.priceTZS.yearly` and `priceTZSYearly` → hero, band item 1, pricing card. Set both to "299,800" and 299800: the per day value reads 821 (rounds down) and the reward reads "worth TZS 74,950" → AC-6
- [ ] `AppConfig.offer.guaranteeDays` → set 45: it shows 45 on both heroes, both guarantee boxes, both pricing FAQ answers, both plan extras and the terms → AC-6
- [ ] `AppConfig.offer.stockFixDays` → set 5: the TZ guarantee box, the TZ pricing FAQ and the terms change → AC-6
- [ ] `AppConfig.offer.balanceFixDays` → TZ item 5 → AC-6
- [ ] `AppConfig.offer.firstCallDay` and `reportCallDay` → TZ hero title and lead, TZ item 4 → AC-6
- [ ] `AppConfig.offer.consistency` → TZ item 6, its 3 month value follows `rewardMonths` → AC-6
- [ ] `AppConfig.offer.setupsPerMonth` → TZ capacity line → AC-6
- [ ] `AppConfig.offer.refundPayoutDays` and `refundRemovalDays` → terms bullets 3 and 4 → AC-6
- [ ] `quickStartTZS` → TZ footnote and TZ homepage FAQ → AC-6
- [ ] `AppConfig.trial.freeDays` → every "day 21" and "21 day" in heroes, bands, footnotes, trial step and FAQs → AC-6
- [ ] `hostedPlan.priceUSD` → abroad hero and item 1 → AC-6
- [ ] `AppConfig.emails.supportEmail` → pricing FAQ answers and the terms link → AC-6
- [ ] Country: `TZ` gives the local version; `KE`, `US` and no header give the abroad version → AC-1, AC-2

## Commands
- [ ] `npm test` → all pass, including `tests/marketing/offers.test.ts`, `home.test.ts`, `pricing.test.ts`, `contrast.test.ts` and `load-speed.test.ts` → AC-1 to AC-11, AC-13
- [ ] `npm run check` → 0 errors → AC-13
- [ ] `npm run build` → completes → AC-13

## Acceptance-criteria coverage
- AC-1, AC-2: hero steps, `offers.test.ts` and `home.test.ts` hero tests · AC-3, AC-4: band steps, `offers.test.ts` · AC-5: signed in step, `offers.test.ts` band source check · AC-6: Value sourcing steps, `offers.test.ts` rounding, agreement and no typed number tests · AC-7: price step, `offers.test.ts` · AC-8, AC-9: pricing steps, `pricing.test.ts` · AC-10: FAQ steps, `pricing.test.ts`, `home.test.ts` · AC-11: terms step, `offers.test.ts` · AC-12: promises above (yours to confirm) · AC-13: phone width step, contrast and load speed tests · AC-14: head step, `pricing.test.ts`
