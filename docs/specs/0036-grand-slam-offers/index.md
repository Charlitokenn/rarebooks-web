# 0036. Grand slam offers on the marketing site

**Date**: 2026-12-09
**Status**: Reverted (2026-12-12)

> **Reverted.** The build was undone in `rarebooks-site` by commit `4263b45`, which reverts `f95e9dc`. rarebooks.cc is back to the copy it had before this spec (one plan, the spec 0019 hero and pricing teaser, the spec 0020 setup offers, no Refunds section in the terms). The spec is kept as a record; to bring the offers back, revert `4263b45` or start a new spec.

## Summary

This spec turns the one plan on rarebooks.cc into two named offers. Tanzanian visitors get **Funga Daftari**: a year of RareBooks with the shop set up for free when the owner pays for the year by day 21, plus a refund if the shelf still doesn't match the screen. Everyone else gets **The Weekend Switch**: the yearly plan with the history import and setup included, plus a 60 day money back guarantee. The homepage hero, a new offer band, the pricing page and the terms page change. The plan, the prices and the checkout stay as they are. Only the words change, along with the services you deliver by hand and a refund promise you honour by hand.

## Requirements

**User stories**:
- As a Tanzanian shop owner on notebooks, I want to see exactly what I get for TZS 300,000 and what happens if it doesn't work, so that paying for a year feels safe.
- As a shop owner abroad leaving QuickBooks or spreadsheets, I want my history moved for me and a way out if RareBooks isn't right, so that switching is low risk.
- As the founder, I want every promise on the site to be one I really deliver, and the refund rules written in the terms, so that the offer builds trust instead of breaking it.

**Acceptance criteria**:
- **AC-1**: A Tanzanian visitor (`isTanzania(locals.countryCode)`) sees the homepage hero from *Page copy, Tanzania*: title, lead and price line, word for word, with the values from AC-6 filled in. These stay as spec 0019 has them:
  - the hero overline, the screenshot and its alt text, the demo button and the Start free trial button
  - the trust row, the feature rows and the closing call to action band (HomeCta)
- **AC-2**: Every other visitor, unknown country included, sees the hero from *Page copy, abroad*, word for word.
- **AC-3**: On the homepage the offer band replaces the pricing teaser (`HomePricingTeaser`), in the same place in the order and with the same anchor `id="pricing"`, so `/#pricing` still lands on it. For a Tanzanian visitor it shows, in order: the overline, the title and the lead; the stack of six items; the Quick Start line under items 2 to 4; the Duka Linalingana guarantee box; the capacity line; a primary Start free trial button (`data-cta-location="pricing"`), a See full pricing link to `/pricing` (`data-cta-location="pricing_more"`), and a secondary Talk to us button that opens the chat (`mailto:` support, `data-open-chat`, `data-cta-location="pricing_setup"`, kept from the teaser for spec 0022 AC-3). The existing location names are kept so the PostHog `cta_location` history carries on.
- **AC-4**: For every other visitor the offer band shows the abroad overline, title and lead, its four item stack, the line under items 2 to 4, the Switch Back Free guarantee box, and the same three buttons as AC-3. It has no capacity line.
- **AC-5**: A signed in visitor sees `welcomeLabel` ("Open your site") on the offer band's primary button, linking where every other signed in primary button links (spec 0019 AC-12). The See full pricing link doesn't change.
- **AC-6**: Every number in the offer, hero, FAQ and Refunds copy comes from `src/constants/` through `fill`, never typed into a string. That covers:
  - the yearly TZS price
  - the price per day: the yearly TZS price divided by 365, rounded half up to a whole shilling (822 today)
  - the Quick Start price
  - the value of 3 months: the yearly TZS price times 3 divided by 12, rounded half up (75,000 today)
  - the free trial days
  - the guarantee days (60), the balance fix days (30), the stock fix days (7) and the refund removal days (14)
  - the shops set up a month (10)
  - the first and second call days (3 and 14) and the refund payout days (14)
  - the reward numbers (15 of 21 days, 3 months)

  Changing a constant changes every page that shows it.
- **AC-7**: Item 1 of each stack shows the plan price. Apart from that, a price shows only where you really sell the thing on its own: the Quick Start price on the line under items 2 to 4, and the value of the 3 free months on item 6 (Tanzania). No other item shows a price, and neither version shows a "total value" figure.
- **AC-8**: On `/pricing` for a Tanzanian visitor:
  - the plan card keeps its name, price and button, and gains the `extra` line from *Page copy*
  - the setup section becomes the Funga Daftari section, with the same stack, Quick Start line, guarantee box and capacity line as the homepage band, from one shared component
  - below the offer, in the same section, a small heading and lead from *Page copy*, then the Digitize your notebooks card as a paid upgrade (still "Ask us", its chat button unchanged), with the reworded `priceNote` and features from *Page copy*
  - the Quick start card is removed
  - the section keeps `id="setup"`, `tone="tint"` and stays in `PricingSetup.astro`, in the same band order (plans, setup, included, FAQ, call to action)
  - the section has no extra trial button (the plan card above already has one)
- **AC-9**: On `/pricing` for every other visitor:
  - the yearly card's `extra` line becomes the one in *Page copy*
  - the monthly card doesn't change
  - the Free data import card is replaced by The Weekend Switch section: the same stack and guarantee box as the homepage band, from the same shared component, in the same `PricingSetup` section, with no Digitize card and no extra button
  - the Tanzania copy never contains "PayPal", "USD" or `$`, and the abroad copy never contains "TZS" or "mobile money"
- **AC-10**: The FAQs change as *Page copy* says:
  - the pricing FAQ gains a "Is there a money back guarantee?" question with a Tanzania answer and an abroad answer, placed after "Can I cancel?"
  - the homepage FAQ answer to "Can I bring my existing records?" is replaced for both versions
  - the homepage trial band's step 2 text ("Get set up") is replaced for both versions, so it no longer offers free setup to everyone
  - every other FAQ item and trial step stays word for word
- **AC-11**: `/terms` has a new **Refunds** section, between "Plans and renewal" and "Your data", word for word from *Terms copy*. It covers:
  - both guarantees, each tied to how the year was paid (ClickPesa or Lipa Namba, or PayPal)
  - the 60 day window from the day of payment, and the stock count condition
  - how to claim (email or the site chat) and how the money is paid back
  - what happens to the site after a refund
  - what is not covered

  The text lives in a constant (`termsRefunds` in `src/constants/`) that `terms.astro` renders and a test reads, and `AppConfig.legal.updated` is bumped to the build date.
- **AC-12**: Every new promise is confirmed in `verify.md` before merge. A promise you can't confirm is reworded or removed, first in this spec and then in the code (the same rule as spec 0020 AC-11). Tanzania:
  - a ClickPesa yearly payment made during the trial (day 21 or earlier) is accepted and starts the year when the trial ends (spec 0005)
  - setup by day 3, the Madeni transfer, and the day 3 and day 14 calls
  - the 30 day balance fix on a free setup
  - the 3 month reward for every Tanzania yearly payer who meets its condition, added by hand on the control site after you check the sales days and the WhatsApp status
  - the 10 shops a month capacity, and what a payer is told when the month is full
  - both refund promises, their payout routes, and the by hand read only and removal after a refund

  Abroad:
  - the history import, the POS and barcode setup, and the month end call
  - that a typical import is done within a weekend of getting the files, before the word "Weekend" ships in the abroad name and hero. If you can't confirm it, the name becomes "The Easy Switch" and the hero title `Switch your shop's books the *easy* way`.
- **AC-13**: The new and changed sections render in the mk design system (`MkSection`, `MkCard`, `MkCheckList`, `MkHeading`, `MkButton`, tokens only), add no client script, and work at phone width with no sideways scroll. The contrast and load speed tests (`tests/marketing/contrast.test.ts`, `load-speed.test.ts`) still pass, and the homepage still renders on every request with no edge cache (spec 0019).
- **AC-14**: The pricing page meta description (`pricingCopy.*.description`) and the homepage title, canonical address and social card don't change.

## Decision

**Chosen option**: Option 2: one shared offer model in `src/constants/`, with one `MkOffer` component used by the homepage band and the pricing page.

Each offer's copy and numbers live once in a new `src/constants/offers.ts`. The number fields come from `pricing.ts` and `index.ts`, and the values the copy shows (price per day, the 3 month value) are worked out in `src/lib/marketing/`. A new `src/components/marketing/MkOffer.astro` renders the stack, the line under the setup items, the guarantee box and the optional capacity line. The homepage and `/pricing` both use it, so the two pages can't drift apart.

**Implementation skills**: `tailwindcss` (installed skill, Tailwind 4 conventions behind the mk tokens). `workers-best-practices` (`cloudflare/skills`, `.agents/skills/workers-best-practices/`): only as far as the pages keep `prerender = false` and add no new binding.

## Rationale

Reasoning and options: see [rationale.md](rationale.md).

## Feature design

**Data model sketch** (no database, no D1 table, no control site field; typed constants only):

`src/constants/pricing.ts`, numbers added next to the strings that exist:
- `hostedPlan.priceTZSYearly: number` = 300000. It is required and must agree with `priceTZS.yearly`, and a test checks the two match.
- `quickStartTZS: number` = 75000. The `localServices` Quick Start entry is removed (AC-8), and this constant keeps its price.
- `localServices` keeps only the Digitize entry, with its `priceNote` and features reworded (*Page copy*).
- `abroadServices` is removed, along with its export from `AppConfig`.

`src/constants/index.ts`, `AppConfig.offer` (new):
- `guaranteeDays: 60`
- `balanceFixDays: 30`
- `stockFixDays: 7`
- `refundPayoutDays: 14`
- `refundRemovalDays: 14`
- `setupsPerMonth: 10` (Tanzania only)
- `firstCallDay: 3`
- `reportCallDay: 14`
- `consistency: { salesDays: 15, ofDays: 21, rewardMonths: 3 }`

Also `AppConfig.legal.updated` is bumped to the build date.

`src/constants/offers.ts` (new), shaped like `home.ts`, with `{ local: OfferCopy; abroad: OfferCopy }`:
- `OfferCopy`:
  - `name: string`, `overline: string`, `title: string`, `lead: string` (the homepage band's heading. `/pricing` uses its own setup title and lead)
  - `items: { name: string; text: string; price?: string }[]`
  - `setupNote: string`, shown as a footnote right after item 4 (Tanzania) or item 4 (abroad, the last item). It stays in place at phone width.
  - `guarantee: { name: string; text: string }`
  - `capacity?: string` (Tanzania only)
  - `primary: string` ("Start free trial"), `more: string` ("See full pricing"), `talk: string` ("Talk to us")
- Every string may hold `{placeholders}` that `fill` resolves, and `*word*` marks one MkHighlight word in a title.

`src/constants/terms.ts` (new): `termsRefunds: string[]`, one string per bullet in *Terms copy*, with placeholders.

`src/constants/home.ts`:
- `HomeCopy.pricing` is removed (the teaser is gone). Its `primary` and `more` move to `OfferCopy`.
- The trial step 2 text and the FAQ answer change per *Page copy*.

`src/constants/pricingPage.ts`:
- `PricingCopy.setup` gains an optional `digitize?: { title: string; lead: string }` (Tanzania only).
- `faq()` takes a third argument, the guarantee answer, and inserts `{ question: "Is there a money back guarantee?", answer }` after "Can I cancel?", so each version has 6 items. Answers stay trusted HTML we write (the existing `set:html` rule).

`src/lib/marketing/` (values and filling):
- `formatTZS(n: number): string`: whole shillings with en-US thousands commas.
- `perDay(yearly: number): number`: `Math.round(yearly / 365)`, half up for positive numbers.
- `monthsValue(yearly: number, months: number): number`: `Math.round(yearly * months / 12)`.

  These take plain numbers, so tests call them with 299800 and 300002.
- `homeValues` stops reading `localServices[1].price`. `HomeSources` becomes `{ hostedPlan, quickStartTZS, trial, offer, emails }`, and it returns every key the hero, offer band, FAQ and trial band use: `freeDays, payFromDay, readOnlyFromDay, removedOnDay, tzsYear, usdYear, usdMonth, usdSaving, quickStart, tzsPerDay, threeMonths, guaranteeDays, balanceFixDays, setupsPerMonth, firstCallDay, reportCallDay, salesDays, ofDays, rewardMonths, supportEmail, docsHomePath`.
- `pricingValues` gains the same offer keys, and `refundValues` feeds the terms. `fill` still throws on an unknown key, which is how a missing key gets caught.
- `fillOffer(copy: OfferCopy, values): OfferCopy` fills every string, and the title keeps its `*word*` for `splitHighlight`.
- `PricingView.setup` becomes `{ title, lead, offer: OfferCopy (filled), digitize?: { title, lead, card: ServiceOffer } }`. The signed in view stays equal to the signed out view for this section (the existing `deepEqual` test).

**State transitions**: none on the site. A refund is a by hand operator action (see *Consequences*).

**Interface surface** (pages and components; no API route changes):

| Surface | Change | Inputs | Output | Auth |
|---|---|---|---|---|
| `src/pages/index.astro` | Swap `HomePricingTeaser` (file deleted) for `HomeOffer` | `offers[local ? "local" : "abroad"]`, `isSignedIn(locals)` | the offer band, `id="pricing"` | public |
| `src/components/marketing/home/HomeOffer.astro` (new) | Props `{ copy: OfferCopy; signedIn: boolean }`. Fills the copy with `homeValues(AppConfig)` and renders the overline, the heading with its highlight, the lead, then `MkOffer`, then the three buttons (AC-3) | as props | `MkSection id="pricing"` | public |
| `src/components/marketing/MkOffer.astro` (new) | Props `{ offer: OfferCopy }` (already filled). Owns only the stack, the setup footnote, the guarantee box and the capacity line. No heading, no buttons. The stack is its own `<ul>`: each item shows a check icon, the bold name, the text, and its price at the right (stacked under the text below 768 pixels). It is not `MkCheckList`, which takes plain strings | filled `OfferCopy` | markup only, no script | n/a |
| `src/components/marketing/home/HomeHero.astro` | Use `homeValues(AppConfig)` in place of its own four key object, and `fill` the lead as well as the price line | `copy.hero` | hero | public |
| `src/components/marketing/pricing/PricingSetup.astro` | Kept, `id="setup"`. Renders the setup title and lead, then `MkOffer`, then (Tanzania) the digitize heading, lead and the Digitize card with its chat button | `PricingView["setup"]` | section | public |
| `src/constants/home.ts`, `pricingPage.ts`, `offers.ts`, `terms.ts` | Copy as in *Page copy* and *Terms copy* | n/a | copy | n/a |
| `src/pages/terms.astro` | New Refunds `<h2>` section rendering `termsRefunds`, filled, as a list. The support email is a `mailto:` link, as the page already does | `AppConfig` | copy | public |

Buttons:
- The homepage band keeps the teaser's location names: `pricing` (Start free trial), `pricing_more` (See full pricing) and `pricing_setup` (Talk to us, `mailto:` plus `data-open-chat`). The `trial_interest` handler in `Layout.astro` and spec 0022's load speed test keep working, and the PostHog history carries on.
- The pricing offer sections add no button.
- The Digitize card button keeps `data-cta-location="pricing_page_setup"` and `data-open-chat`.

**Value sourcing**:

| Action | Value shown | Source |
|---|---|---|
| Hero and offer band (TZ) | `{tzsYear}` | `hostedPlan.priceTZS.yearly` (exists), which a test checks equals `formatTZS(priceTZSYearly)` |
| Offer (TZ) item 4 | `{firstCallDay}`, `{reportCallDay}` | `AppConfig.offer` |
| Guarantee (TZ), terms | `{stockFixDays}` | `AppConfig.offer.stockFixDays` |
| Terms | `{refundPayoutDays}`, `{refundRemovalDays}` | `AppConfig.offer` |
| Hero (TZ) | `{tzsPerDay}` | derived: `priceTZSYearly / 365`, rounded half up to a whole shilling, formatted with a thousands comma |
| Offer (TZ) item 6 | `{threeMonths}` | derived: `priceTZSYearly * rewardMonths / 12`, rounded half up, formatted |
| Offer (TZ) setup note | `{quickStart}` | `quickStartTZS`, formatted as `TZS 75,000` |
| Everywhere | `{freeDays}` | `AppConfig.trial.freeDays` (exists) |
| Guarantee boxes, FAQ, terms | `{guaranteeDays}` | `AppConfig.offer.guaranteeDays` |
| Offer (TZ) item 5 | `{balanceFixDays}` | `AppConfig.offer.balanceFixDays` |
| Offer (TZ) item 6 | `{salesDays}`, `{ofDays}`, `{rewardMonths}` | `AppConfig.offer.consistency` |
| Offer (TZ) capacity | `{setupsPerMonth}` | `AppConfig.offer.setupsPerMonth` |
| Abroad hero, offer | `{usdYear}`, `{usdMonth}` | `hostedPlan.priceUSD` (exists) |
| Terms | `{supportEmail}` | `AppConfig.emails.supportEmail` (exists) |
| Which version | local or abroad | `isTanzania(locals.countryCode ?? "US")` (exists, spec 0019 AC-3) |
| Button label | Start free trial or Open your site | `isSignedIn(locals)` and `welcomeLabel` (exist) |

**Key invariants**:
- No offer number is typed into a copy string (AC-6). A unit test:
  - fills every string and fails on any `{` or `}` left over
  - checks that the unfilled strings contain none of the constant values as a whole word: `300,000`, `75,000`, `822`, `399`, `39`, `21`, `60`, `30`, `15`, `10`, `14`, `7`
  - doesn't check the digit `3` (it appears in words such as "3 days" that come from `firstCallDay` once filled)
- `priceTZSYearly` agrees with `priceTZS.yearly` (a unit test checks it).
- No price on an item without a real standalone price, and no total value line (AC-7).
- The homepage band and the pricing sections render from the same `OfferCopy` through the same component.

**Security model**: public pages, no new input, no new secret, no personal data. The refund is claimed through the existing support email and the chat (spec 0009 and spec 0022 AC-3). No payment data touches this site.

**Configuration required**: none (no new binding, secret or environment variable).

### Page copy, Tanzania (`local`)

Hero (`homeCopy.local.hero`; the overline, screenshot alt and buttons are unchanged):
- title: `Funga daftari. Know your *shop* from your phone in {firstCallDay} days.`
- lead: `We type in your items, your stock and who owes you, so you're selling on RareBooks by day {firstCallDay}. If your shelf doesn't match your screen after {guaranteeDays} days, you get your money back.`
- priceLine: `Free for {freeDays} days, then TZS {tzsYear} a year, about TZS {tzsPerDay} a day. Setup is free when you pay for the year by day {freeDays}.`

Trial band step 2, "Get set up" (`homeCopy.local.trial`): `Do it yourself, or pay for the year by day {freeDays} and we set up your shop free: your items, opening stock and the customers who owe you.`

Offer (`offers.local`):
- name: `Funga Daftari`
- overline: `Funga Daftari`
- title: `Close the notebook for *good*`
- lead: `A year of RareBooks, with your shop set up for you.`
- items:
  1. **RareBooks for a year**: `Point of sale, stock, invoices, credit and reports, for every user and every device.` price `TZS {tzsYear}`
  2. **Shop setup done for you**: `We enter your items, prices, opening stock and your cashier.`
  3. **Madeni transfer**: `We enter every customer who owes you, with their balance.`
  4. **Two calls with us**: `Your first sales with us on day {firstCallDay}, then your first report on day {reportCallDay}.`
  5. **Balance match promise**: `Any balance that doesn't match your notebook, we fix free for {balanceFixDays} days.`
  6. **Consistency reward**: `Record sales on {salesDays} of your first {ofDays} days and share a WhatsApp status, and we add {rewardMonths} months to your year.` price `worth TZS {threeMonths}`
- setupNote (footnote after item 4): `Items 2 to 4 are our Quick Start, sold on its own for {quickStart}. They're free when you pay for the year by day {freeDays} of your trial.`
- guarantee name: `The Duka Linalingana guarantee`
- guarantee text: `Count your stock within {guaranteeDays} days of paying. If your stock on screen doesn't match your shelf and we can't fix it within {stockFixDays} days, we refund your year in full. Your records stay yours as CSV files.`
- capacity: `We set up {setupsPerMonth} shops a month, in the order they pay. If this month is full, we tell you the week your setup starts.`
- primary: `Start free trial` · more: `See full pricing` · talk: `Talk to us`

Pricing page (`pricingCopy.local`):
- plan card `extra`: `Shop setup free when you pay by day {freeDays}, with a {guaranteeDays} day guarantee`
- setup section title: `Everything in Funga *Daftari*` · lead: `What you get when you pay for the year.`
- `setup.digitize` title: `Have years of notebooks?` · lead: `We can type in your past records too. Priced by how many you have.`
- Digitize card (`localServices[0]`): name, price ("Ask us"), blurb and button unchanged. `priceNote`: `Priced by how many records you have`. Features:
  - `Past sales, purchases and expenses`
  - `Who owes you and who you owe`
  - `Stock matched to a stock count`
  - `Your first month end report reviewed with you`

  The "fixed free for 30 days" and "quick start fee counts toward it" lines are dropped.
- new FAQ, after "Can I cancel?": question `Is there a money back guarantee?` · answer: `Yes. Count your stock within {guaranteeDays} days of paying. If your stock on screen doesn't match your shelf and we can't fix it within {stockFixDays} days, we refund your year in full by mobile money. Email {supportEmail} or message us to ask. The full rules are in our <a href="/terms">terms</a>.`

Homepage FAQ, "Can I bring my existing records?" (local): `Yes. Pay for the year by day {freeDays} and we enter your items, opening stock and the customers who owe you, free (on its own it's {quickStart}). We can also type in your old notebooks; ask us for a price.`

### Page copy, abroad

Hero (`homeCopy.abroad.hero`; the overline, screenshot alt and buttons are unchanged):
- title: `Switch your shop's books in a *weekend*` (or the AC-12 fallback)
- lead: `Accounting, stock and point of sale in one place, for your whole team at one flat price. Take the yearly plan during your trial and we move your history over for you.`
- priceLine: `Free for {freeDays} days, then USD {usdYear} a year or USD {usdMonth} a month. Yearly comes with a {guaranteeDays} day money back guarantee.`

Trial band step 2, "Get set up" (`homeCopy.abroad.trial`): `Do it yourself, or take the yearly plan during your trial and we import your data from QuickBooks, Sage, Tally or your spreadsheets and set up your point of sale.`

Offer (`offers.abroad`):
- name: `The Weekend Switch` (or the AC-12 fallback)
- overline: same as the name
- title: `Move your whole shop, *history* included`
- lead: `The yearly plan, with the hard parts of switching done for you.`
- items:
  1. **RareBooks for a year**: `Accounting, stock and point of sale, with unlimited users and devices.` price `USD {usdYear}`
  2. **History moved for you**: `We import your data from QuickBooks, Sage, Tally or your spreadsheets.`
  3. **POS and barcode setup**: `We set up your items, price lists and cashier.`
  4. **Clean books check**: `We review your first month end with you on a call.`
- setupNote (footnote after item 4): `Items 2 to 4 come free with the yearly plan when you take it during your {freeDays} day trial.`
- guarantee name: `The Switch Back Free guarantee`
- guarantee text: `If RareBooks isn't right for you within {guaranteeDays} days of paying for the year, we refund you in full and hand you every record as CSV files, ready to import anywhere.`
- capacity: none
- primary: `Start free trial` · more: `See full pricing` · talk: `Talk to us`

Pricing page (`pricingCopy.abroad`):
- yearly card `extra`: `History import and setup free during your trial, with a {guaranteeDays} day money back guarantee`
- setup section title: `Everything in the yearly *plan*` · lead: `What you get when you take the yearly plan during your trial.`
- no `setup.digitize`
- new FAQ, after "Can I cancel?": question `Is there a money back guarantee?` · answer: `Yes, on the yearly plan. If RareBooks isn't right for you within {guaranteeDays} days of paying, email {supportEmail} or message us, and we refund you in full through PayPal. Monthly plans can be cancelled at any time instead. The full rules are in our <a href="/terms">terms</a>.`

Homepage FAQ, "Can I bring my existing records?" (abroad): `Yes. Take the yearly plan during your trial and we import your data from QuickBooks, Sage, Tally or your spreadsheets, free, and set up your point of sale for you.`

### Terms copy (`termsRefunds`, rendered as `<h2>Refunds</h2>` and a list after "Plans and renewal")

1. `Yearly plans paid with ClickPesa or Lipa Namba (the Duka Linalingana guarantee): if you count your stock within {guaranteeDays} days of your payment, and your stock on screen doesn't match your shelf and we can't fix it within {stockFixDays} days of you telling us, we refund the year in full.`
2. `Yearly plans paid with PayPal (the Switch Back Free guarantee): if you ask within {guaranteeDays} days of your payment, we refund the year in full, for any reason.`
3. `To ask, email {supportEmail} or message us through the chat on our site, within {guaranteeDays} days of the payment. We pay the refund back the way you paid (mobile money or PayPal) within {refundPayoutDays} days of agreeing it.`
4. `A refund ends your plan. Your site turns read only the same day, we email the owner a download of all the site's records, and we remove the site {refundRemovalDays} days later.`
5. `Monthly plans, and services you paid for separately (such as typing in past notebooks), are not covered by these guarantees.`

**Critical test scenarios**:
- Happy path: TZ and abroad homepages render the hero, the offer band, the trial step and the FAQ word for word with the filled values (`tests/marketing/home.test.ts`). The old `homeCopy.*.pricing` asserts are replaced by `offers` asserts, and `homeValues` is called with the new `HomeSources`. Verifies **AC-1** to **AC-4**, **AC-10**.
- Band anchor and buttons: the `pricing.test.ts` check that read `HomePricingTeaser.astro` now reads `HomeOffer.astro` for `id="pricing"` and `pricing_more`. The `load-speed.test.ts` check reads `HomeOffer.astro` for `mailto:`, `data-open-chat` and `data-cta-location="pricing_setup"`. Verifies **AC-3**, **AC-13**.
- Derived values: `tzsPerDay` is 822 for 300000 (821.9 rounds up) and 821 for 299800 (821.4 rounds down). `threeMonths` is 75,000 for 300000, and rounds half up at a .5 boundary (300002 gives 75,001). Verifies **AC-6**.
- No leftovers: every `OfferCopy` string, filled, has no `{` or `}`. Verifies **AC-6**.
- Prices: only the items listed in AC-7 carry a `price`, and no string says "total value". Verifies **AC-7**.
- Signed in: the band's primary button reads "Open your site". Verifies **AC-5**.
- Pricing (`tests/marketing/pricing.test.ts`). Verifies **AC-8**, **AC-9**, **AC-10**:
  - TZ shows the offer and the Digitize card, with no Quick start card
  - abroad shows the offer, with no Free data import card and no `digitize`
  - each FAQ has 6 items, with the guarantee question after "Can I cancel?"
  - the signed in and signed out `setup` views stay equal
  - the TZ view has no "PayPal", "USD" or `$`, and the abroad view no "TZS" or "mobile money"
  - `pricing.astro` still renders `<PricingSetup`
- Constants: `formatTZS(priceTZSYearly)` equals `priceTZS.yearly`, and the unfilled copy contains none of the constant values as a whole word (Key invariants). Verifies **AC-6**.
- Terms: `termsRefunds` fills with no leftover placeholder, `terms.astro` renders it under a Refunds heading between "Plans and renewal" and "Your data", and `legal.updated` is the build date. Verifies **AC-11**.
- Phone width and contrast: the existing contrast and load speed tests pass, and a phone width check finds no sideways scroll. Verifies **AC-13**.

## Build plan

Tracer Bullet: the thin thread is the Tanzania homepage, end to end from constants to a deployed page, then it thickens to abroad, pricing and terms.

1. Add the number constants (`priceTZSYearly`, `quickStartTZS`, `AppConfig.offer`) and the helpers (`formatTZS`, `perDay`, `monthsValue`, `fillOffer`). Switch `homeValues` to the new `HomeSources` and drop the `localServices[1]` lookup, with unit tests for the rounding, the price agreement and the "no typed number" check. Satisfies **AC-6**.
2. Thread:
   - `offers.ts` with the Tanzania copy, `MkOffer.astro` and `HomeOffer.astro` replacing `HomePricingTeaser` (deleted) with `id="pricing"` and the three buttons
   - `HomeHero` on `homeValues` with the new Tanzania hero
   - `HomeCopy.pricing` removed, the signed in swap, and the home, pricing anchor and load speed test updates for TZ

   Deploy to a preview. Satisfies **AC-1**, **AC-3**, **AC-5**, **AC-7**.
3. The abroad copy in `offers.ts` and the abroad hero, with the home test for abroad. Satisfies **AC-2**, **AC-4**.
4. `/pricing`, with the pricing test updates. Satisfies **AC-8**, **AC-9**, **AC-10**, **AC-14**:
   - the card `extra` lines
   - the new `PricingView.setup` shape, with `PricingSetup` rendering `MkOffer` plus (TZ) the digitize heading and the reworded Digitize card
   - the Quick start entry and `abroadServices` removed
   - `faq()` with the guarantee item
5. The homepage FAQ answers and the trial band step 2. Satisfies **AC-10**.
6. `termsRefunds`, the `/terms` Refunds section and the `legal.updated` bump, with a test. Satisfies **AC-11**.
7. Phone width, contrast and load speed pass, no new script. Satisfies **AC-13**.
8. `verify.md`: record your confirmation of every promise listed in AC-12 before merge. Satisfies **AC-12**.

## Consequences

**Positive**:
- The price now sits next to what the owner gets and a way out, not a feature list.
- One offer model feeds both pages, so the homepage and `/pricing` can't drift apart.
- No backend change: the checkout, plans and control site stay as they are.

**Negative / tradeoffs**:
- New by hand work. Every Tanzania yearly payer by day 21 now gets a free setup (TZS 75,000 of your time), and every abroad yearly payer gets an import, a POS setup and a call. Capacity is the limit: 10 setups a month is a promise you have to keep.
- Refunds are by hand. The control site has no refund flow. An operator refunds in ClickPesa, by M-Pesa or in PayPal, then by hand on the control site:
  - ends the plan, so the site turns read only that day
  - sends the records download
  - removes the site 14 days later

  Until that's automated, a missed step leaves a refunded site active, or removes it on the wrong day.
- The 3 month reward is added by hand on the control site, after you check the sales days and the WhatsApp status. A ClickPesa year doesn't renew on its own, so the 3 months extend the `paid_until` date.
- Nothing tracks the day 21 deadline, the 3 month reward or the capacity in code. You check them by hand, as with the free import today.
- The guarantees point to `/terms`, which is still a draft (`legal.approved: false`, not indexed, not linked from the footer). Promising a refund whose rules live on an unapproved page is a risk.
- The copy that specs 0019 (hero, FAQ, teaser) and 0020 (setup cards, plan extras, FAQ) own changes here. Those specs' *Page copy* sections are out of date for the changed strings.

**Neutral**:
- `HomePricingTeaser`, `HomeCopy.pricing`, the Quick start entry in `localServices` and `abroadServices` are removed.
- The `price` field of the Quick start `ServiceOffer` moves to `quickStartTZS`.

## Follow-up

- [ ] Add a one line note to the *Page copy* sections of spec 0019 and spec 0020: "Hero, FAQ, setup cards and plan extras changed by spec 0036".
- [ ] Get the terms approved (`legal.approved: true`, with the legal name filled in) before this goes live. A lawyer should read the Refunds section.
- [ ] A control site action to record a refund and end the plan (a later spec), so a refunded site can't stay active.
- [ ] Ask 5 to 10 shop owners how much stock or cash goes missing each month, then consider adding a loss anchor (left out on purpose for now).
- [ ] Optional: a quarterly TZS price for owners who can't pay TZS 300,000 at once (needs new Books Plan rows on the control site).
