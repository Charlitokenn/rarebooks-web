# 0053. Tanzania monthly plan, prices per site, and ClickPesa removed

**Date**: 2026-12-31
**Status**: In Progress

## Summary

Tanzanian shops can pay by the month (TZS 40,000) or by the year (TZS 400,000). You change either price for everyone in one place, or for a single shop on its own record. ClickPesa is removed from all three repos, so M-Pesa Lipa Namba, confirmed by you in desk, becomes the normal way to pay instead of a backup. Nothing renews on its own, so owners get an email before and after a payment runs out, beside the push notifications they already have.

Spans `rarebooks_control` (prices, payments, emails), `rarebooks-web` (the Subscription page and the clock) and `rarebooks-site` (the public prices). It amends specs 0005, 0007, 0008, 0020, 0027 and 0035. PayPal sites don't change.

## Requirements

**User stories**:
- As a Tanzanian shop owner, I want to pay by the month or by the year, and see my exact amount beside the M-Pesa number, so I can choose what fits my cash.
- As a shop owner, I want a reminder before my payment runs out, so my books never turn read only by surprise.
- As a Billing Manager, I want to change the price for all shops or for one shop from desk, without a release.
- As a Billing Manager, I want to record a payment for one month, several months or a year with the right expected amount, so confirming stays quick and safe.
- As the operator, I want every trace of ClickPesa gone, so there is no unused code or key to look after.

**Acceptance criteria**:

Prices
- **AC-1** (default prices): a Books Plan with provider `Lipa Namba` is priced in TZS and is Monthly or Yearly. The migration leaves exactly one enabled plan of each period that isn't a test plan: Monthly at 40,000 and Yearly at 400,000. Editing a plan's `amount` changes the price of every site without its own price for that period.
- **AC-2** (price for one site): Books Hosted Site has two optional whole TZS fields, `monthly_price_tzs` and `yearly_price_tzs`. 0 or blank means the default price. A negative number is refused. Changing a default never changes a site's own price. Only a Billing Manager can write them, and each change is kept in the site's version history.
- **AC-3** (one price rule): `pricing.price_for(row, plan)` is the only place that works out a price. A test plan always uses its own amount. A TZS plan uses the site's own price for that period when it is above 0, else the plan's amount. A USD plan always uses the plan's amount. The plans in `get_state`, the expected amount of a payment and the reminder emails all use it.
- **AC-4** (a price change arrives): a changed price shows on the shop's Subscription page the next time it opens after its one hour plans cache ends. No email or push goes out for a price change.

Paying
- **AC-5** (Subscription page): a Tanzanian site is one whose `offered_provider` is `Lipa Namba`. It gets the panel in place of the plans list, and every other site keeps the plans list as it is today. A site with no country still sees "Finish setup first." On a Tanzanian site in a phase where it can pay (`trial`, `prompt`, `locked`, `renew_soon`, `grace`, `lapsed`), a System Manager or Books Manager sees the payment panel at once, with no Subscribe button.
  - Monthly and Yearly show side by side with their prices, as a radio group. Yearly also says "Save TZS {0}" when 12 times the monthly price is more than the yearly price.
  - The plan picked at first is the site's current `billing_period`, else Monthly.
  - Picking a plan shows its amount beside the payment image, number and Copy button. With one plan offered there is nothing to pick.
  - Below that come the instruction line and the chat button of spec 0035, unchanged.
- **AC-6** (outage): with the control site down, the panel shows the last prices the site fetched, with no error. With no price known, it shows the number and image, "Ask us for the amount." and the existing error with its Retry button, moved inside the panel. With a price known, that error doesn't show. A site with no image shows the prices and "Ask us how to pay."
- **AC-7** (checkout is PayPal only): `start_checkout` on a Tanzanian site is refused with "Pay by Lipa Namba on the Subscription page.", and never calls the control site. The control site's `create_checkout` answers 400 for any provider except PayPal.
- **AC-8** (recording a payment): a Books Lipa Namba Payment has a `billing_period` and `months`. Monthly takes 1 to 11 months, Yearly is always 12. The expected amount is the monthly price times the months, or the yearly price. Choosing Yearly sets the months to 12, and going back to Monthly sets them to 1. Until the payment is confirmed, changing the period or the months works out the plan, unit price and expected amount again at today's price. Nothing else changes them. Once it is confirmed, the period and months can't be changed.
- **AC-9** (different amount): Confirm with an amount that isn't the expected one is refused unless a written reason is given. The dialog loads the record again when it opens, compares the typed amount with the expected one, and shows both amounts and the reason field when they differ. With a reason, the payment is confirmed for the recorded period, and the reason, the amounts and who confirmed are kept for good on the payment record. (The payment event carries a copy too, but events lose their raw data after 90 days.) A reason sent with a matching amount is ignored and not stored. An amount of zero, below zero or with a fraction is always refused.
- **AC-10** (what a payment buys): a paid period is the recorded number of months, for monthly and yearly alike. It starts on the latest of these days, in the shop's time zone:
  - the day after the trial ends, when there is a trial end date
  - with an earlier payment: the day after the old `paid_until` when the shop paid on or before `paid_until` plus 7 days, else the day it paid
  - with no earlier payment: the day it paid

  The shop's time zone is the site's `time_zone`, or Dar es Salaam when that is blank. The day it paid is the time on the M-Pesa statement, so a slow confirmation never costs the shop days. `paid_until` never moves earlier.
- **AC-11** (month ends): the last paid day is the start plus the months, minus one day. When the target month has no such day, the last day of that month is used and no day is taken off, so nobody loses days. 31 January plus 1 month is paid until 28 February, and the next month then runs 1 March to 31 March.
- **AC-12** (after a confirm): the site gets `provider` `Lipa Namba`, the `billing_period`, `auto_renews` 0 and the new `paid_until`. The push, receipt and `payment_confirmed` event go out as today. The receipt shows the number of months for a monthly payment, and the event carries `months`.

Time and reminders
- **AC-13** (renew notice): on a site with provider `Lipa Namba` and period `Monthly`, `renew_soon` starts 7 days before `paid_until`. Every other site keeps 14 days. Grace (7 days) and removal (60 days after grace) stay the same for every site.
- **AC-14** (emails): the control site emails `owner_email` in the shop's language, from the first hourly run at or after 08:00 shop time:
  - when the renew notice starts (the same day as AC-13), with the end date, both prices and a link to the Subscription page
  - the day after `paid_until`, with the last day of grace, both prices and the link

  The wording is in *Reminder emails*. Only plans on offer are listed. Emails go out only while "Send reminder emails" is on in Books Lipa Namba Settings. It starts off, so you can turn it on once the customer sites are updated.

  Each goes out at most once per `paid_until`. It goes only to Active sites with provider `Lipa Namba` that aren't exempt. A run missed on that day is made up while the site is still in the same phase. No email goes out while the site has a payment waiting for confirmation (`Reported`).
- **AC-15** (push): the existing subscription push for `renew_soon`, `grace` and read only goes out on the AC-13 days, with no new push event.
- **AC-16** (never remove a shop that paid): a site with a Lipa Namba payment in `Reported` is never removed. Both checks before a drop refuse with "the site has a Lipa Namba payment waiting for confirmation". When a removal has already started (`Dropping`) but the archive was never asked for, recording the payment moves it back to `Holding`, so you can confirm the payment. Confirming then cancels the removal as it does today, and rejecting lets it go on. Once the archive was asked for it is too late: Confirm is refused as today, and the save tells you to settle it with the shop. The protection starts when you save the record, so save it as soon as the shop's message arrives.

Removing ClickPesa
- **AC-17** (code): no file outside `docs/`, `CHANGELOG.md` and the migration patches (with their tests) names ClickPesa, in any of the three repos. The provider module, webhook, reconcile jobs, order references, `PaymentUnavailable`, the marketing `payment-methods` route and its two environment types are gone.
- **AC-18** (data): the control site patch turns the ClickPesa Yearly plan into the Lipa Namba Yearly plan in place, so old Lipa Namba payments keep their plan link. Any other row naming ClickPesa is moved or deleted as *Migration plan* says. If a ClickPesa payment was ever applied, those payment rows are kept and one Error Log entry says so. Every patch is safe to run twice: a second run changes no payment, plan or price, and adds no plan.
- **AC-19** (tests keep their value): general rules that today are proved through ClickPesa (locking, handling an event once, one receipt, removed sites, retries) are proved through PayPal or Lipa Namba instead. They are ported, not deleted. The `signing_vectors.json` example uses `Lipa Namba`, is signed again, and stays the same byte for byte in all three repos.

Public site and language
- **AC-20** (marketing site): for a Tanzanian visitor the homepage leads with TZS 40,000 a month, with "or TZS 400,000 a year, {n} months free" beside it. The pricing page shows a Monthly card first, highlighted, then a Yearly card. The new sentences are in *Marketing wording*. The compare pages, structured data, FAQ, terms and privacy page match, and no page says 300,000. Quick start says its 3 free months need the yearly plan. Visitors elsewhere see no change.
- **AC-21** (language and layout): every new or changed text is translated into Swahili in `sw.po` and `sw.csv`. The panel works at 375 and 1280 pixels wide, and the plans can be picked with the keyboard.

## Decision

**Chosen option**: Option 1: make Lipa Namba a real provider with two plans, plus optional prices on the site record.

Books Plan holds the two default prices, Books Hosted Site holds any price of its own, and one pricing function reads both. Every TZS payment goes through one step, `billing.apply_paid_period`, which a future payment provider can call too.

**Implementation skills**: `frappe-app-dev` (`frappe/skills`, `.agents/skills/frappe-app-dev/`) · `vue-best-practices` (`vuejs-ai/skills`, `.agents/skills/vue-best-practices/`) · `code-style` (`frappe/skills`, `.agents/skills/code-style/`) · `frappe-code-review` (`frappe/skills`, `.agents/skills/frappe-code-review/`)

## Rationale

Reasoning and options: see [rationale.md](rationale.md).

## Feature design

### Data model

**Control site (`rarebooks_control`)**

| DocType | Change |
|---|---|
| Books Plan | `provider` options become `Lipa Namba`, `PayPal`. Lipa Namba must be TZS, Monthly or Yearly, with no PayPal plan id. One plan per provider, period and `test_only`, as today |
| Books Hosted Site | New `monthly_price_tzs` and `yearly_price_tzs` (Int, permlevel 1, default 0, described as "0 uses the plan's price"). New `renew_email_for` and `ended_email_for` (Date, read only, hidden): the `paid_until` each email was last sent for. `provider` loses `ClickPesa`, and its yearly only check goes |
| Books Lipa Namba Payment | New `billing_period` (Select Monthly, Yearly, required, default Monthly), `months` (Int, required, default 1), `unit_price` (Currency, read only) and `difference_reason` (Small Text, read only). `unit_price` and `difference_reason` join `GUARDED_FIELDS`. `billing_period` and `months` can be edited only while the status is `Reported` or `Rejected` |
| Books Lipa Namba Settings | `image_amount` and its check are removed. New `send_reminders` (Check, default 0, labelled "Send reminder emails") |
| Books Checkout | `provider` is only `PayPal`. `order_reference` is removed |
| Books Payment Event | `provider` loses `ClickPesa` |

Relationships stay as they are: one Books Hosted Site has many payments, each payment links one Books Plan, and a confirmed one links one Books Payment Event.

**Customer site (`frappe_books`)**: Books Subscription gets `last_monthly_price` (Int, read only) beside `last_yearly_price`. `provider` loses `ClickPesa`.

### Control site code

- **`pricing.py`** (new): `price_for(row, plan) -> Decimal` (AC-3), and `tzs_prices(row) -> dict[str, Decimal]`, the offered Lipa Namba prices by period. It keys on currency, not on provider, so a later TZS provider uses the same prices.
- **`api.py`**: `PROVIDERS = ("PayPal",)`. `offered_plans(row)` sends `price_for` as each `amount`. `plan_for` is unchanged.
- **`state.py`**: `clickpesa_paid_until` becomes `paid_period_end(old_paid_until, paid_on, trial_ends_on, time_zone, months)` (AC-10, AC-11). Its callers, the preview and the reminders pass `time_zone or "Africa/Dar_es_Salaam"`. `site_zone` keeps its UTC fallback for everything else. It uses `GRACE_DAYS`, which moves here from `removal.py` so there is one copy.

```python
def add_months(start: date, months: int) -> date:
	end = start + relativedelta(months=months)
	return end - ONE_DAY if end.day == start.day else end
```

- **`billing.py`**: `apply_yearly` becomes `apply_paid_period(row, provider, reference, paid_on, plan_name, months, amount, currency)`. It reads the `billing_period` it writes to the site from the plan. Confirm first checks that the plan's period is the record's, and refuses if it isn't. `confirm_lipa_namba` and `preview_lipa_namba` read the period and months from the record. Every ClickPesa function and `alert_ops` go. `go`, `returned` and the cookie stay for PayPal.
- **`billing_state`** also returns `payment_waiting` (a `Reported` record exists). `removal.py` refuses on it wherever it refuses on `checkout_in_last_24h` (AC-16).
- **`removal.release_drop(site)`** (new): under the case row lock, moves a `Dropping` case with no `archive_requested_on` back to `Holding`, clears `drop_started_on` and sets `attempts` to 0, keeping its approval. An unarchived Discard case (a site from a sign up that failed) has no `Holding` step, so it is cancelled. It runs when a payment record is saved as `Reported`, and at the start of Confirm before the site row is locked, which covers a `Failed` case someone retried in between. Removal locks the case before the site, so this order can't deadlock with it.
- **Payment record `validate`**: check the guarded fields first, then refuse a period or months change on a confirmed record, then work out `plan`, `currency`, `unit_price` and `amount_expected` again. In that order our own update doesn't trip the guard.
- **`reminders.py`** (new): `hourly()`, added to `scheduler_events["hourly"]`. It stops at once while `send_reminders` is off. For each site it locks the row, checks AC-14 again, queues the email and sets the marker, then commits. One failing site is logged and skipped.
- **`analytics.py`**: `subscription_lapsed` counts a Lipa Namba site on day 8 after `paid_until` (the first day after grace), not day 3, since paying by hand in grace is normal. PayPal keeps 3.

### Customer site code

- **`clock.py`**: `offered_plan()` gives `("Lipa Namba", ["Monthly", "Yearly"])` for Tanzania. The notice days come from a small `_renew_notice_days` property (AC-13).
- **`lipa_namba.py`**: `PROVIDER = "Lipa Namba"`. `details` returns the prices in place of one amount (see *API surface*). `whatsapp_url` and its two message templates go: the page stopped using them in spec 0035, and one amount no longer fits. The WhatsApp number setting stays.
- **`state.py`**: `apply_synced_state` takes both prices. A good pull stores both, 0 when a plan isn't offered, so a disabled plan disappears.
- **`Subscription.vue`**: the plans section shows only when `offered_provider` isn't `Lipa Namba`. A Lipa Namba site shows `LipaNambaPanel.vue` whenever `status.lipa_namba` is set.
- **`utils/subscription.ts`**: `hasClickPesaYearly`, `shouldShowLipaNamba` and `PAYMENT_UNAVAILABLE` go.

### Reminder emails

English text, with the Swahili beside it in `sw.csv`. A price line shows only for a plan on offer. With none, the "Pay by" line goes too.

| | Notice email | Ended email |
|---|---|---|
| Subject | Your RareBooks payment runs out on {date} | Your RareBooks payment has run out |
| Opening | The payment for {company} runs out on {date}. Nothing renews on its own, so pay again to keep working. | The payment for {company} ran out on {date}. You can keep working until {last day of grace}. After that your books are read only until you pay. |
| Prices | Pay by M-Pesa Lipa Namba: / Monthly: TZS {price} / Yearly: TZS {price} | the same |
| Link | See the number and how to pay: {link} | the same |
| Closing | Already paid? Send us your M-Pesa message and we will confirm it. | the same |

### Marketing wording

| Place | Text |
|---|---|
| Pricing lead (`pricingPage.ts`) | Try every feature free for {freeDays} days, with no card needed. Then pay TZS {tzsMonth} a month, or TZS {tzsYear} a year and save TZS {tzsSaving}. |
| Monthly card, first and highlighted | Name "Monthly", badge "Most flexible", "TZS {tzsMonth}" "a month". Note: Pay by M-Pesa, one month or several at a time. Nothing renews on its own. |
| Yearly card | Name "Yearly", no badge, "TZS {tzsYear}" "a year". Note: Save TZS {tzsSaving} on paying monthly. Nothing renews on its own. |
| "How do I pay?" | By M-Pesa, monthly or yearly. The Subscription page in RareBooks shows our Lipa Namba and your amount. Pay, send us the M-Pesa message, and we confirm it by hand. We email you a receipt for every payment (not a TRA fiscal receipt). |
| "Can I cancel?" | Yes. Nothing renews on its own: you pay for the months or the year you want, and decide again each time. You can export your records as CSV files at any time, even when your site is read only. |
| Terms | Plans paid by M-Pesa Lipa Namba cover the period you pay for and don't renew on their own. You pay again to renew. |
| Privacy | **M-Pesa** and **PayPal**: to take your payments, in Tanzanian shillings and US dollars. We don't see or store your card or mobile money PIN. |

The highlighted card becomes the first card of each version, in place of the test for the id `yearly`. Abroad that is still Yearly, so nothing changes there. The card id `tz` goes.

### API surface

| Method | Type | Key inputs | Key outputs | Auth | Key errors |
|---|---|---|---|---|---|
| control `api.get_state` (changed) | POST, signed | unchanged | `plans[].amount` is this site's price. `lipa_namba` block unchanged | site signature | unchanged |
| control `api.create_checkout` (changed) | POST, signed | `provider` is only `PayPal` | unchanged | site signature | 400 for any other provider |
| control `billing.confirm_lipa_namba` (changed) | POST | adds `difference_reason: str \| None = None` | `{status, paid_until}` | Billing Manager | different amount with no reason, plus every check of spec 0034 AC-10 |
| control `billing.preview_lipa_namba` (changed) | GET, POST | unchanged | `{paid_until, already_ahead}`, for the record's months | Billing Manager | unchanged |
| control `webhooks.clickpesa` | removed | | | | |
| customer `subscription.get_subscription` (changed) | GET, POST | unchanged | `lipa_namba: {image_url, alt, number, account_name, currency, prices: [{billing_period, amount, amount_text}], yearly_saving_text, support_email} \| null` | read, plans for subscribers | unchanged |
| customer `subscription.start_checkout` (changed) | POST | unchanged | unchanged | System Manager, Books Manager | refused on a Tanzanian site (AC-7) |
| marketing `GET /api/payment-methods` | removed | | | | |

### Value sourcing

| Action | Value | Source |
|---|---|---|
| `price_for` | price | the site's `monthly_price_tzs` or `yearly_price_tzs` when above 0, else Books Plan `amount` |
| panel | prices | Lipa Namba plans in the plans cache, else `last_monthly_price` and `last_yearly_price`, leaving out 0 |
| panel | yearly saving | 12 times monthly, less yearly, from the same prices, null when zero, below zero or one price is missing |
| panel | first plan picked | `billing_period` of the status, else Monthly, else the only one offered |
| panel | image, number, name | the cached Lipa Namba fields (spec 0035 AC-9) |
| payment record | `plan` | `api.plan_for(row, "Lipa Namba", billing_period)`. With none enabled, the save is refused |
| payment record | `unit_price` | `price_for(row, plan)` on insert, and again when the period or months change |
| payment record | `amount_expected` | `unit_price` × `months` for Monthly, `unit_price` for Yearly |
| plans | `label`, printed on receipts | set by the patch: "RareBooks Monthly", "RareBooks Yearly", and "RareBooks Yearly (test)" on a test plan |
| confirm | `billing_period` written to the site | the linked plan's `billing_period`, which must match the record's |
| confirm | `months` for the period | the record's `months` (12 for Yearly) |
| confirm | day the shop paid | `paid_on` typed from the M-Pesa statement, in the site's `time_zone`, else `Africa/Dar_es_Salaam` |
| confirm | who and why | `frappe.session.user`, and the `difference_reason` input, stored only when the amounts differ |
| emails | whether they go out | `send_reminders` in Books Lipa Namba Settings |
| emails | wording | *Reminder emails* |
| emails | shop's day and hour | now in the site's `time_zone`, else `Africa/Dar_es_Salaam` |
| emails | notice start | `paid_until` minus 7 for Monthly, 14 for Yearly. Same constants as the customer clock |
| emails | last day of grace | `paid_until` plus `GRACE_DAYS` |
| emails | prices | `pricing.tzs_prices(row)` |
| emails | link, language, name | `site_url` + `/books/subscription`, `receipt_language(row.language)`, `company_name` else `site` |
| marketing pages | prices and saving | `hostedPlan.priceTZS` = `{monthly: "40,000", yearly: "400,000", yearlySaving: "80,000"}` |
| marketing pages | months free | `yearlySaving` ÷ `monthly`. A test fails if it isn't a whole number or the saving is wrong |

### Key invariants

- One function works out a price. No other code reads a plan's `amount` for a TZS site.
- Only a Billing Manager's Confirm moves `paid_until`. A price change, a record or a reminder never does.
- One M-Pesa transaction ID pays once (the unique index stays), whatever number of months it covers.
- Lock order stays the site row, then the payment record. `release_drop` takes the removal case before either.
- PayPal plans, checkout, dates, notice days and pages behave exactly as before.
- The notice and grace days live in both apps. A test in each repo pins 7, 14 and 7, naming this spec.

### Security model

- Prices: Billing Manager writes Books Plan and the two site prices. System Manager and Removal Manager only read them. The site prices sit at permlevel 1 (Frappe's second permission layer) and join `BILLING_FIELDS` in the test.
- A customer site learns only its own prices, through its own signed `get_state`.
- Confirm, preview and reject keep `frappe.only_for("Billing Manager")`.
- Reminder emails hold no secret and no sign in link. Payment data stays what it is today: a transaction ID, an amount and a time.

### Configuration

- Remove from the control site config: `clickpesa_client_id`, `clickpesa_api_key`, `clickpesa_checksum_key`.
- Remove from the Cloudflare Worker: `CLICKPESA_CLIENT_ID`, `CLICKPESA_API_KEY`.
- Nothing new is needed.

### Critical test scenarios

- Price: default, own monthly price only, own yearly price only, test plan, own price cleared, default changed while an own price is set. Verifies **AC-1**, **AC-2**, **AC-3**.
- Three months at an own price of 35,000 expects 105,000, and confirming gives three months. Verifies **AC-8**, **AC-10**.
- Late payment with `paid_until` 10 March, 1 month: paid 17 March gives 10 April. Paid 18 March gives 17 April. Paid 17 March but confirmed 25 March still gives 10 April. Verifies **AC-10**.
- Month ends, 1 month from: 31 January 2027 gives 28 February, 30 January gives 28 February, 28 January gives 27 February, 1 March gives 31 March, 31 March gives 30 April. A year from 29 February 2028 gives 28 February 2029. Verifies **AC-11**.
- First payment on trial day 5 starts the day after the trial. Verifies **AC-10**.
- Two confirms at once apply one period. A wrong amount without a reason writes nothing. Verifies **AC-9**, **AC-12**.
- Emails: the hour before 08:00 sends nothing, two runs send one email, a payment waiting sends none, a new `paid_until` allows both again, one broken site doesn't stop the rest. Verifies **AC-14**.
- A drop is refused while a payment is `Reported`, and allowed again once it is rejected. A `Dropping` case whose archive call failed goes back to `Holding` when the payment is recorded, and Confirm then works. With the archive already asked for, nothing moves and Confirm is refused. Verifies **AC-16**.
- A confirmed 1 month payment can't be changed to 11 months. Changing a `Reported` one to Yearly changes the plan, months, unit price and expected amount together. Verifies **AC-8**.
- A payment at 01:30 Dar es Salaam time on day 8 is late, on a site with no time zone. Verifies **AC-10**.
- The reason is still on the payment record after `purge_raw_payloads` runs, and isn't stored when the amounts match. Verifies **AC-9**.
- With `send_reminders` off no email goes out. With one plan disabled the email lists only the other. Verifies **AC-14**.
- Clock: Lipa Namba Monthly at 8 days is `active` and at 7 is `renew_soon`. Yearly, and PayPal Monthly that doesn't renew, change at 14. Verifies **AC-13**, **AC-15**.
- Permission: a System Manager can't write a site price, and a Books User gets no panel. Verifies **AC-2**, **AC-5**.
- Migration run twice on a site with a ClickPesa plan (enabled, then disabled), a test checkout and an old Lipa Namba payment, with a new monthly payment made between the runs. The monthly payment stays as it was. Verifies **AC-18**.
- A search for `clickpesa` in all three repos finds only the allowed places. Verifies **AC-17**.
- Browser: pick Yearly, then Monthly, and the amount follows, at both widths, in English and Swahili, with the keyboard. Verifies **AC-5**, **AC-6**, **AC-21**.

## Build plan

Tracer Bullet: the first slice takes one monthly payment from the price to an unlocked site. ClickPesa code goes only after the new path works.

**Slice 1, one monthly payment end to end**
1. Control site: the Lipa Namba provider on Books Plan, the Books Hosted Site and payment fields, `pricing.py`, `offered_plans`, and the plan part of the migration patch. Satisfies **AC-1**, **AC-2**, **AC-3**, **AC-18**
2. Control site: `paid_period_end`, `add_months`, `apply_paid_period`, and recording and confirming with a period and months. Satisfies **AC-8**, **AC-10**, **AC-11**, **AC-12**
3. Customer site: `offered_plan`, both cached prices, the `lipa_namba` block, `start_checkout` refused, and the patch. Satisfies **AC-4**, **AC-6**, **AC-7**
4. Customer site: the panel with the plan choice, always shown when payable. Satisfies **AC-5**, **AC-6**, **AC-21**

**Slice 2, the rules around it**
5. A different amount with a reason, in the dialog and on the server. Satisfies **AC-9**
6. The notice days on the clock, and a check that the push follows. Satisfies **AC-13**, **AC-15**
7. `reminders.py` with both emails, their markers and the `send_reminders` switch, and the later lapse event. Satisfies **AC-14**
8. The removal checks for a payment waiting, and `release_drop`. Satisfies **AC-16**

**Slice 3, ClickPesa out**
9. Port the general tests to PayPal or Lipa Namba first, and see them pass. Satisfies **AC-19**
10. Remove ClickPesa from the control site (provider module, webhook, reconcile jobs, both scheduler entries, order references, `image_amount`, select options), with the rest of the patch. Satisfies **AC-7**, **AC-17**, **AC-18**
11. Remove ClickPesa from the customer site (`PaymentUnavailable`, the frontend helpers, select option, `whatsapp_url`), and sign the shared vector again in all three repos. Satisfies **AC-17**, **AC-19**

**Slice 4, the public site and the release**
12. Marketing site: prices, cards, homepage, compare pages, structured data, FAQ, terms, privacy, Quick start wording, and the `payment-methods` route removed. Satisfies **AC-17**, **AC-20**
13. Swahili in `sw.po` and `sw.csv`. Satisfies **AC-21**
14. Release in the order of *Migration plan*, then remove the keys. Satisfies **AC-1**, **AC-4**, **AC-18**

## Migration plan

**Strategy**: a direct switch in a fixed order. You confirmed ClickPesa was never used by a real shop, so there is nothing to drain.

**Phases**:
1. **Before any release**: you upload a payment image with no amount on it in Books Lipa Namba Settings, and clear `image_amount`. The image supplied for spec 0035 says TSH 300,000. The live one wasn't checked here, so look at it first. This step blocks the release if the live image shows an amount.
2. **Control site**. One patch after the schema change:
   - The ClickPesa Yearly plan that isn't a test plan, enabled or not, becomes `Lipa Namba`, Yearly, 400,000, enabled, with its new label. A ClickPesa test plan becomes a Lipa Namba test plan and keeps its amount.
   - After that, a Yearly plan at 400,000 or a Monthly plan at 40,000 is created only if no Lipa Namba plan of that period exists, enabled or not (test plans don't count). A second run never resets a price you changed or turns on a plan you turned off.
   - Old Lipa Namba payments are the ones with `unit_price` 0, since every new payment has a price. They get `billing_period` Yearly, `months` 12 and `unit_price` from `amount_expected`, which stays as it was.
   - Active sites with provider `ClickPesa` are saved as `Lipa Namba`, which queues their push. Removed ones are set directly.
   - ClickPesa checkouts and payment events are deleted, unless one event has outcome `Applied`. Then they all stay and one Error Log entry says so, unless that entry is already there.
3. **Customer sites**, the same day. The patch moves a stored `ClickPesa` provider to `Lipa Namba`, and clears `last_yearly_price` so an old price never shows. Once they are all updated, turn on "Send reminder emails". Turned on earlier, an email could name 40,000 while the page still shows 300,000.
4. **Marketing site**, once the customer sites are updated.
5. **Clean up by hand**: remove the config keys and Worker secrets above, and the webhook and return URL in the ClickPesa dashboard.

**Between phases 2 and 3**, an older customer site finds no ClickPesa plan and shows its Lipa Namba panel, which works but can show the old 300,000. Keep that gap short.

**Rollback**: a customer or marketing release can be rolled back on its own. Rolling back the control site needs its database backup from before the patch, since plan rows were changed in place. Take that backup first.

**Risks**: a shop pays the old amount during the gap (confirm it with a reason, AC-9), or the old image stays up (phase 1 blocks on it).

## Consequences

**Positive**:
- A shop can start for TZS 40,000 instead of 300,000.
- Price changes need no release, for everyone or for one shop.
- One payment route in Tanzania, with no unused provider, keys or webhook to keep safe.

**Negative / tradeoffs**:
- Confirming by hand grows with every monthly shop: 100 monthly shops is about 100 confirmations a month. Grace gives you 7 days, but a slow week can still lock a shop that paid. This is the main limit on growth, and the reason to add a gateway later.
- Yearly goes up from 300,000 to 400,000 for everyone, shops that paid 300,000 included. They see it at their next renewal.
- A price change isn't announced, so an owner may first see it in a reminder email or on the page.
- Monthly shops can leave sooner than yearly ones.
- The older rule for late yearly payments changes too: paying within grace no longer gives up to 7 free days.

**Neutral**:
- The notice and grace days are written in two apps, as grace already was.
- An own price stays until you clear it. There is no end date.

## Follow-up

- [ ] Choose a payment gateway for Tanzania once confirming by hand takes too long. It would add a module in `providers/`, a provider option and its webhook, and call `apply_paid_period` with prices from `pricing.py`.
- [ ] Tell shops that paid 300,000 about the new yearly price before their renewal.
- [ ] Add a "How to pay" docs page in `rarebooks-site` for Tanzanian shops. There is none today.
- [ ] Remove the retired `report_lipa_namba` endpoint on the control site once no site runs the 0034 release (from spec 0035).
- [ ] Have the changed terms and privacy wording read along with the rest of the legal pages before they are approved.
