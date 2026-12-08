# 0034. Lipa Namba fallback: rationale

## Context

Tanzanian sites (company country Tanzania) pay yearly in TZS through ClickPesa; everyone else pays through PayPal (spec 0008, `offered_plan()` in `clock.py`). The Subscription page asks the control site for plans and a checkout link. When the control site is down, ClickPesa isn't set up (missing credentials or no ClickPesa plan), or ClickPesa errors out, the page shows "Couldn't reach billing. Try again." and nothing else. A site past day 26 is read only, so for a Tanzanian shop that message is a dead end on a site it can't use.

The owner already takes M-Pesa payments on a Vodacom Lipa Namba (a merchant till number customers pay from the M-Pesa menu). Lipa Namba has no API we can call to check a payment, so any payment through it is confirmed by a person reading the M-Pesa statement. Spec 0008 AC-7 says a payment change must lock the site row, ask the provider, then write, and a webhook body alone never changes billing; a manual payment has to keep the spirit of that rule.

Forces: the fallback must work exactly when the control site may be the thing that is broken; the amount must be right or the manual check gets harder; the customer must know their payment was seen; the confirm must not give away a year on a typo; every string must exist in Swahili (spec 0033); and the whole thing must be small enough for a one person operation to run.

## Options considered

### Option 1: Fallback on failure, details on the customer site, confirmed on the control site (chosen)

The customer site shows the panel only when ClickPesa fails, reads the number and name from a Python module, remembers the last yearly price, and sends the transaction ID to a new control site endpoint. A Billing Manager confirms through `billing.confirm_lipa_namba`.

**Pros**:
- Works in a full control site outage (details and price are local).
- ClickPesa stays the main path, so manual work only happens when it must.
- One record per payment with a unique ID, an alert, and the same yearly rule and receipts as ClickPesa.

**Cons**:
- Changing the number needs a release.
- The report itself needs the control site, so in a full outage the customer falls back to the support chat.
- New doctype, endpoint and provider value across two repos, with a deploy order.

### Option 2: Always show Lipa Namba as a second option

The panel shows on every Tanzanian site next to Subscribe.

**Pros**:
- Simplest rule on the page; no failure detection.
- Customers who prefer the M-Pesa menu can use it any time.

**Cons**:
- Moves payments from an automatic path to a manual one, which costs the operator time and leaves customers locked longer.
- Splits the payment trail for no reason when ClickPesa works.

### Option 3: Details on the control site, pushed and saved on each site

A control site single holds the number, name and enabled flag; `get_state` carries it and each site saves the last copy.

**Pros**:
- A Billing Manager changes the number without a release.
- Could switch the fallback off centrally.

**Cons**:
- A brand new site that never had a good pull has nothing to show in an outage, so a default in code is needed anyway, giving two sources.
- Grows the signed `get_state` contract for a value that changes perhaps once in years.

### Option 4: No report form, support chat only

The panel tells the customer to send the M-Pesa message through the support chat; the operator keys every payment in desk.

**Pros**:
- No new endpoint, no customer site storage.
- Works in a full outage with no special case.

**Cons**:
- No pending note, so customers can't tell their payment was seen and may pay twice.
- Every payment is typed by hand, with more room for typos.

## Rationale

The fallback exists for the moment billing is broken, so the deciding force is that it must work when the control site can't answer. That rules the details and the price onto the customer site (Option 1 over Option 3): a constant module is the one place that is always there, and a number that changes rarely is cheap to change by release. Saving `last_yearly_price` on each pull gives a real price during an outage without a second price source in code that could drift from the Books Plan.

Showing the panel only on failure (over Option 2) keeps ClickPesa, which confirms itself, as the path almost every payment takes, so the manual confirm stays rare. The report form plus the support chat fallback (over Option 4) gives the customer a visible "waiting" state and gives the operator a clean, unique, typed record most of the time, while the chat still covers a full outage.

A new Books Lipa Namba Payment doctype, rather than reusing Books Checkout, because a checkout row carries a `go` token, a provider link, a return URL and is swept by the ClickPesa reconcile job; a report has none of those, so reusing it would mean special cases in reconcile and in every checkout query. The new doctype keeps the ClickPesa code untouched apart from the `apply_yearly` extraction.

The confirm reuses the ClickPesa write path (`apply_yearly`) so the paid period, receipt, analytics and push can't drift between providers. A new provider value, not reusing "ClickPesa", keeps reports and analytics honest about which payments were manual. The exact amount check and the unique transaction ID are the two guards that turn a human check into something safe enough to sit beside the AC-7 rule.

Departure from the interview answers: the engineer chose "email the owner with your reason" for a rejection, where the option text also said the push would clear the pending note on the site. That needs a new field in the signed push contract, so this spec keeps the email, leaves the form open, and lets the note expire after 7 days. Revisit if customers get confused after a rejection.

## Amendment, 2026-12-08: who sees a Books Lipa Namba Payment

The first draft gave System Manager read, create and write, while AC-13 said a user without Billing Manager couldn't even read one. During the build you chose the rule the control site already uses for billing data (`rarebooks_control/rarebooks_control/doctype/AGENTS.md`): Billing Manager reads, creates and writes; System Manager and Removal Manager only read. A cross check on another model found the first amendment left Removal Manager out, although it reads Books Payment Event and Books Checkout, and could already see a confirmed payment's details in its Payment Event. So Removal Manager reads this record too, keeping one rule for every billing record. Every change stays with the role that checks the M-Pesa statement. The Permissions line, AC-13, the Security model, the AC-13 test scenario and build plan step 8 in `index.md` now say this.
