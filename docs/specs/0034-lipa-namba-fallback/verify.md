# Verify: Lipa Namba fallback on the Subscription page · spec 0034 · updated 2026-12-08
_Steps derived from spec 0034 acceptance criteria. `/check verify` runs these; `/test` locks the durable ones._

Setup used during the build: a customer site whose `books_control_url` points at a local control site (`http://control.localhost:8000`, developer mode), a Books Hosted Site row for it with the same `control_secret`, a ClickPesa Yearly Books Plan of TZS 120,000, and the customer site locked (day 27). ClickPesa has no credentials locally, so Subscribe really fails.

## UI / manual

- [ ] **First, never opened in a browser yet:** on the control site, open a `Reported` Books Lipa Namba Payment as a Billing Manager whose own User time zone differs from System Settings. Press Confirm, type the statement time, and check that the stored `paid_on` is that time read in the shop's time zone (default `Africa/Dar_es_Salaam`) and turned into UTC. If Frappe's Datetime control moves the value by the user's time zone first, the time is misread → AC-10
- [ ] In the Confirm dialog, pick a time → the preview line shows the `paid_until` the confirm would set; on a site paid more than 30 days ahead the warning line shows too → AC-10
- [ ] Press Reject, give a reason → the record turns `Rejected`; the Confirm button stays, Reject goes → AC-12
- [ ] On a ClickPesa site whose billing is down (stop the control site) → the Subscription page shows "Couldn't reach billing", the Lipa Namba panel with network, number, copy button, account name, amount, four steps and the form → AC-1
- [ ] On a ClickPesa site with no enabled ClickPesa Yearly plan on the control site → no plans, no error, the panel shows → AC-1
- [ ] On a ClickPesa site where plans load: press Subscribe while ClickPesa fails → the error shows above the panel → AC-1
- [ ] On a ClickPesa site where plans load and checkout works → only the Subscribe button, no panel → AC-2
- [ ] On a PayPal (non Tanzanian) site → no panel in any state; `report_lipa_namba` answers "Lipa Namba isn't offered for this site." → AC-3
- [ ] Make Subscribe answer `being_removed`, then `already_subscribed` → its own message, no panel → AC-4
- [ ] Type `abc` and press Send → the message shows under the field and nothing is sent → AC-7
- [ ] Type ` qab12cd34e ` and press Send → the waiting note names `QAB12CD34E`; the control site has one `Reported` record, `Page` source, and ops got one email → AC-7, AC-9
- [ ] Send the same ID again → same note, still one record, no second email → AC-7
- [ ] Stop the control site, send an ID → "We couldn't send your transaction ID. Send it to us in the support chat." with the Chat with support button; Books Subscription unchanged → AC-8
- [ ] After a report, open the Subscription page again → the waiting note stays in the status card even though the panel hides → AC-9
- [ ] Confirm the record on the control site, then open the customer Subscription page → phase active, lock gone, provider Lipa Namba, the note gone → AC-9, AC-10
- [ ] Phone (375px) and desktop (1280px), English and Swahili: panel, copy button and form fit with no sideways scroll, and every new string reads in Swahili (needs `sw.mo` compiled: `bench build` or `compile-po-to-mo`) → AC-17

## Commands

- [ ] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_subscription_lipa_namba` → 17 tests pass → AC-1, AC-3, AC-4, AC-6, AC-7, AC-8, AC-9, AC-14
- [ ] `bench --site <control site> run-tests --app rarebooks_control --module rarebooks_control.tests.test_lipa_namba` → 31 tests pass → AC-7, AC-10 to AC-16
- [ ] `cd frontend && node --test tests/subscription.test.mjs tests/lipa-namba-number.test.mjs` → pass; the guard finds no file in `frontend/` holding the number → AC-1, AC-2, AC-5, AC-7, AC-9
- [ ] `grep -rn 67249290 frappe_books frontend --include=*.py --include=*.vue --include=*.ts --include=*.json` → only `frappe_books/subscription/lipa_namba.py` → AC-5
- [ ] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_translation_files` → every `main.pot` string has Swahili → AC-17

## Value sourcing

- [ ] Number, account name, network: change `NUMBER` in `lipa_namba.py` on a scratch branch → the panel shows the new number with no frontend change → AC-5
- [ ] Amount: with plans loaded it is the ClickPesa Yearly plan amount; change the plan price, pull, then stop billing → the panel shows the new saved `last_yearly_price`; with neither → "Ask us in the support chat for the amount." and the chat button → AC-6
- [ ] Whether the block is sent: Tanzania company and phases trial, prompt, locked, grace → block; active, exempt, unmanaged, Books User → null → AC-3, AC-4
- [ ] `pending`: set `lipa_namba_reported_on` to 8 days ago → no note; a push with a later `paid_until` → the reference and date clear → AC-9
- [ ] Panel shown or not: vary `plans_error`, the plans list and a `PaymentUnavailable` Subscribe error one at a time → AC-1, AC-2
- [ ] Normalized ID: lowercase, padded input is stored uppercased and trimmed on both sites → AC-7
- [ ] `plan` and `amount_expected`: with `allow_test_plans` on the site, a report takes the test ClickPesa Yearly plan and its price → AC-7
- [ ] Ops email: a second open report's email lists the first one's ID → AC-7
- [ ] Amount compared: change the plan price after the report → confirm still expects the price saved at report time → AC-10, AC-11
- [ ] `paid_on`: a site with `time_zone` `Africa/Nairobi` and one with none both read the typed time as UTC+3; a time an hour ahead is refused as future; 31 days before the report is refused → AC-10
- [ ] Payment Event: `event_id` `lipa:<record>`, `event_type` `lipa_namba_confirmed`, outcome `Applied`, linked on the record → AC-10
- [ ] `paid_until`: a site already paid until a later date → confirm adds the year after that date, never earlier → AC-10
- [ ] `is_renewal`: a second confirmed payment on the same site sends `payment_confirmed` with `is_renewal` true (PostHog key set) → AC-10
- [ ] Rejection email: a `sw` site gets it in Swahili, an `en` site in English, an empty `owner_email` gets none → AC-12

## Acceptance-criteria coverage

- AC-1 UI 4 to 6, commands 1 and 3, value sourcing 5 · AC-2 UI 7, commands 3 · AC-3 UI 8, value sourcing 3 · AC-4 UI 9, value sourcing 3 · AC-5 commands 3 and 4, value sourcing 1 · AC-6 value sourcing 2 · AC-7 UI 10 to 12, value sourcing 6 to 8 · AC-8 UI 13 · AC-9 UI 11, 14 and 15, value sourcing 4 · AC-10 UI 1, 2 and 15, value sourcing 9 to 13 · AC-11 commands 2, value sourcing 9 · AC-12 UI 3, value sourcing 14 · AC-13 commands 2 · AC-14 commands 1 · AC-15 commands 2 · AC-16 commands 2 · AC-17 UI 16, commands 5
