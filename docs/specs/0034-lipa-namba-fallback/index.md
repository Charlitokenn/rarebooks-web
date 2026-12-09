# 0034. Lipa Namba fallback on the Subscription page

**Date**: 2026-12-08
**Status**: Superseded by [0035](../0035-lipa-namba-image/index.md)

## Summary

When a Tanzanian site can't get a ClickPesa checkout (the control site is down, ClickPesa isn't set up, or it errors out), the Subscription page shows a second way to pay: send the yearly price by M-Pesa to Vodacom Lipa Namba `67249290` (`LIPA CHARLES KENEDY NKONOKI`), then type the M-Pesa transaction ID into the page. The control site keeps that report as a new Books Lipa Namba Payment, emails you, and a Billing Manager confirms it after checking the M-Pesa statement. Confirming goes through `billing.confirm_lipa_namba` and lifts the lock exactly like a ClickPesa payment. USD (PayPal) sites never see any of this.

Spans two repos: `rarebooks-web` (this repo) and `rarebooks_control`. Builds on specs 0005 (lock), 0007 (lock hardening), 0008 (billing control site), 0009 (support chat) and 0033 (Swahili).

## Requirements

**User stories**:
- As a Books Manager on a Tanzanian site whose ClickPesa checkout fails, I want the Lipa Namba details and the exact amount, so I can still pay and get my site unlocked.
- As a Books Manager who paid by Lipa Namba, I want to send my M-Pesa transaction ID from the page and see that it is waiting for confirmation, so I know the payment was noticed.
- As a Billing Manager, I want each reported payment in one list with an email alert, and a Confirm and a Reject action with checks, so a typo or a wrong amount never gives a year away.

**Acceptance criteria**:
- **AC-1**: On a site whose offered provider is ClickPesa, the Lipa Namba panel shows when any of these happen: `get_subscription` returns a `plans_error`; the plans hold no ClickPesa Yearly plan; or Subscribe fails with `PaymentUnavailable` (control site unreachable, bad signature, provider failure answered as 503, `plan_not_offered`, or an unknown refusal code). The panel shows the network (Vodacom M-Pesa), the number `67249290`, the account name, the amount in TZS, the steps to pay, and the transaction ID form.
- **AC-2**: On a ClickPesa site where plans load and Subscribe reaches checkout, only the normal Subscribe button shows; no Lipa Namba panel.
- **AC-3**: On a site whose offered provider is PayPal (or none), `get_subscription` returns `lipa_namba: null`, the panel never shows, and `report_lipa_namba` refuses with "Lipa Namba isn't offered for this site."
- **AC-4**: The known refusals `being_removed` and `already_subscribed` show their existing messages and never the panel. A site in the `active` phase, an exempt or unmanaged site, one with `subscription_starts_on` set, or one with `first_payment_overdue` gets `lipa_namba: null`. The `lipa_namba` key is in every `get_subscription` answer (null when it doesn't apply, and on the `with_plans=False` and early return paths).
- **AC-5**: The number, account name and network live only in `frappe_books/subscription/lipa_namba.py`. The Vue page reads them from `get_subscription`; no Vue, TS or JSON file in `frontend/` holds `67249290`.
- **AC-6**: The amount shown is the ClickPesa Yearly plan amount from the plans cache when present, else `Books Subscription.last_yearly_price` (saved on every good pull). When neither exists, the panel shows the number and name with "Ask us in the support chat for the amount" and the support chat button, instead of an amount.
- **AC-7**: The transaction ID is trimmed, uppercased and must match `^[A-Z0-9]{8,12}$`, checked on this site (message at the field, the page mirrors the check) and again on the control site (400). A valid report creates a Books Lipa Namba Payment in status `Reported` and sends one ops email through `alerts.send_ops`. The control site answers by this matrix: same site and `Reported` → 200, no second record, no second email; same site and `Rejected` → the record goes back to `Reported` (new `reported_on`) and one new ops email is sent; same site and `Confirmed`, or any other site → refused with `reference_used`, and the message never names the other site. A site with 3 open (`Reported`) records gets `too_many_reports` for a new ID.
- **AC-8**: When the report can't reach the control site (any `ControlSiteUnreachable`, including a control site without the endpoint), the page says "We couldn't send your transaction ID. Send it to us in the support chat." and shows the support chat button (spec 0009). Nothing is saved on this site.
- **AC-9**: After a successful report, this site saves the ID and time on Books Subscription, and the page shows "Waiting for confirmation of M-Pesa payment {0}. The lock lifts as soon as we confirm it." The note clears when a push brings a later `paid_until`, or 7 days after the report. The lock stays until then, and the form stays open so a different ID can be reported.
- **AC-10**: A Billing Manager confirms a `Reported` (or `Rejected`) record with the amount received and the payment time from the M-Pesa statement. `billing.confirm_lipa_namba` locks the site row, then the record, then checks: the site is not removed or being removed, it has no live PayPal subscription, the payment time is not in the future, the payment time is no more than 30 days before the record's `reported_on`, and the amount equals `amount_expected` (the price saved at report time) in whole TZS. The confirm dialog shows the `paid_until` the confirm would set, and warns when the site's `paid_until` is already more than 30 days ahead. It then sets `paid_until` with `clickpesa_paid_until`, `provider` "Lipa Namba", `provider_reference` the transaction ID, `billing_period` Yearly, `auto_renews` 0, `last_payment_on` the payment time; writes a Books Payment Event (`event_id` `lipa:<record name>`, `event_type` `lipa_namba_confirmed`, outcome `Applied`, linked back on the record); sends the receipt; queues the `payment_confirmed` analytics event; and pushes the state. The customer site accepts the push and its lock lifts within a minute, the same as a ClickPesa payment.
- **AC-11**: A confirm whose amount differs from `amount_expected` is refused with both amounts in the message, and nothing is written. The amount is typed as whole TZS; commas and spaces are ignored; text, decimals with a fraction, zero or negative numbers are refused.
- **AC-12**: A Billing Manager rejects a `Reported` record with a required reason. The status becomes `Rejected`, the owner gets one queued email in the site's language (none when `owner_email` is empty) with the reason and a pointer to report again from the Subscription page, and the site's billing is untouched. A rejected record can still be confirmed later.
- **AC-13**: A Billing Manager can create a Books Lipa Namba Payment by hand in desk (source `Desk`, for a payment sent through the support chat) and confirm it through the same checks. No ops email is sent for a desk created record. A System Manager or Removal Manager without Billing Manager can read one but can't create, write, confirm or reject it, as for every other billing record; any other user (a Books User, for example) can't read it. Nobody deletes one.
- **AC-14**: Only `SUBSCRIBER_ROLES` can call `report_lipa_namba` (checked on the server with `frappe.only_for`); others get a permission error. It works on a locked site: it is on the lock allowlist like `start_checkout`.
- **AC-15**: Two confirms of the same record at the same time apply exactly one year; the second sees `Confirmed` after the lock and is refused. Confirm and reject both lock the site row, then the record. Two first reports of the same ID at the same time give one record (the site row is locked before the duplicate check, and a duplicate entry error maps to the AC-7 matrix, never a 500).
- **AC-16**: A report never changes billing by itself. Only `confirm_lipa_namba`, run by a Billing Manager, writes `paid_until` (spec 0008 AC-7 adapted for a provider with no API; see Key invariants).
- **AC-17**: Every new user facing string is translated, with Swahili in `frappe_books/locale/sw.po` (this repo) and `rarebooks_control/translations/sw.csv` (control site, for the rejection email and desk messages). The panel, form and notes read well on desktop and at 375px wide.

## Decision

**Chosen option**: Option 1: a fallback panel on failure, details kept in a Python module on the customer site, payments reported to the control site and confirmed by hand through `billing.confirm_lipa_namba`.

The customer site decides when to show the fallback (it is the one that sees the failure), holds the number and name so they work during an outage, and remembers the last yearly price; the control site keeps every report and is the only place a Lipa Namba payment can change billing.

**Implementation skills**: `frappe-app-dev` (doctype, whitelisted methods, tests) · `vue-best-practices` (the panel component) · `code-style` (`frappe/skills`, `.agents/skills/code-style/`) · `frappe-code-review` (`frappe/skills`, `.agents/skills/frappe-code-review/`)

## Rationale

Reasoning and options: see [rationale.md](rationale.md).

## Feature design

### Customer site (`rarebooks-web`)

**`frappe_books/subscription/lipa_namba.py`** (new). The one home of the payment details:

```python
NETWORK = "Vodacom M-Pesa"
NUMBER = "67249290"
ACCOUNT_NAME = "LIPA CHARLES KENEDY NKONOKI"
REFERENCE_PATTERN = re.compile(r"^[A-Z0-9]{8,12}$")
PENDING_DAYS = 7

def details(clock, plans: list[dict] | None) -> dict | None: ...   # the lipa_namba block, or None (AC-3, AC-4)
def normalize_reference(value) -> str: ...                  # trim, uppercase, validate, else frappe.throw at the field
```

The number and name are proper nouns, never wrapped in `_()`. `NETWORK` is not translated either.

**Books Subscription (single), new fields** (all read only in desk, written only by server code through the existing `_locked_facts()` pattern that `mark_checkout_started` uses):

| Field | Type | Meaning |
|---|---|---|
| `provider` | Select, add option `Lipa Namba` | so a push with this provider is stored |
| `last_yearly_price` | Int | TZS amount of the ClickPesa Yearly plan from the last good pull (AC-6) |
| `lipa_namba_reference` | Data | the last transaction ID this site reported (AC-9) |
| `lipa_namba_reported_on` | Datetime (UTC, naive) | when it was reported (AC-9) |

**`state.py`**: `PROVIDERS = ("ClickPesa", "PayPal", "Lipa Namba")`. In `set_facts` (used by both pushes and pulls through `apply_synced_state`), where a newer `paid_until` already clears `checkout_started_on`, also clear `lipa_namba_reference` and `lipa_namba_reported_on`. New `mark_lipa_namba_reported(reference)` following `mark_checkout_started` (`_locked_facts()` then `save_facts`); it works on a locked site because its caller is allowlisted.

**`api.py` changes**:
- New `class PaymentUnavailable(ControlSiteUnreachable)` (a subclass, so any code catching `ControlSiteUnreachable` still catches it). In `_request_checkout`, when the provider is ClickPesa, throw it (same message as today) for `ControlSiteUnreachable`, a bad or missing link, `plan_not_offered`, and an unknown refusal code. PayPal keeps today's behaviour. `being_removed` and `already_subscribed` keep plain `frappe.throw` (AC-4).
- In `pull_state`, take the ClickPesa Yearly amount from the validated plans (`_valid_plans`, not `_offered`) and set `last_yearly_price` on the same locked facts doc that `apply_synced_state` saves, so a pull stays one locked write. It runs on a locked site because `get_subscription` is allowlisted.
- `get_subscription` always returns a `lipa_namba` key: `lipa_namba.details(current_clock(), plans)` on the plans path, `None` on every early return and with `with_plans=False`. "No ClickPesa Yearly plan" means `plans` has none while `plans_error` is null (ClickPesa not set up on the control site).
- New `report_lipa_namba`, in this order: role check, offered provider and phase checks, `normalize_reference`, `call_control`, then `mark_lipa_namba_reported`. Re-export it in `frappe_books/subscription/__init__.py` (import and `__all__`) and add `frappe_books.subscription.report_lipa_namba` to `ALLOWED_METHODS` in `lock.py` (only the short form exists there).
- `control.py`: `REPORT_LIPA_NAMBA = "rarebooks_control.api.report_lipa_namba"`.

**Frontend**:
- `frontend/src/pages/Subscription/LipaNambaPanel.vue` (new): props `details`, emits `reported`. Shows the network, the number with a copy button, the account name, the amount (formatted TZS, no decimals), four steps (M-Pesa menu → Lipa kwa M-Pesa → Lipa Namba → enter number, amount, PIN), then the transaction ID field and Send button. Shows the pending note (AC-9) above the form when `details.reported_reference` is set and not expired. On an AC-8 failure, shows the message and the support chat button from spec 0009.
- `Subscription.vue`: `showLipaNamba = !!status.lipa_namba && (!!status.plans_error || !hasClickPesaYearly(status.plans) || checkoutUnavailable)`, where `checkoutUnavailable` is set when the Subscribe error's `exc_type` is `PaymentUnavailable` (`web/api.ts` already passes `exc_type` into the Books error; expose it on the thrown error if the page can't read it yet). The checkout error text still shows above the panel. `checkoutUnavailable` resets when the page opens again (the existing `onActivated` refresh) or a later Subscribe succeeds.
- `frontend/src/utils/subscription.ts`: add the `lipa_namba` type to `SubscriptionStatus`. The page uses the server's `pending` flag only; it doesn't work out the 7 days itself.

### Control site (`rarebooks_control`)

**New DocType: Books Lipa Namba Payment** (module Rarebooks Control, naming `LNP-.#####`, track changes on):

| Field | Type | Required | Notes |
|---|---|---|---|
| `site` | Link Books Hosted Site | yes | |
| `transaction_id` | Data | yes | unique index; normalized like AC-7 in `validate` |
| `status` | Select `Reported` / `Confirmed` / `Rejected` | yes | default `Reported`; read only, changed only by the two actions |
| `source` | Select `Page` / `Desk` | yes | `Page` from the endpoint, `Desk` when made by hand |
| `plan` | Link Books Plan | yes | `plan_for(row, "ClickPesa", "Yearly")` at creation |
| `amount_expected` | Currency (TZS) | yes | the plan amount at creation |
| `reported_on` | Datetime | yes | set on insert |
| `amount_received` | Currency (TZS) | no | set by confirm |
| `paid_on` | Datetime | no | the M-Pesa payment time, set by confirm |
| `confirmed_by` / `confirmed_on` | Link User / Datetime | no | set by confirm |
| `reject_reason` | Small Text | no | set by reject |
| `payment_event` | Link Books Payment Event | no | set by confirm |

Relationships: Books Hosted Site 1:N Books Lipa Namba Payment; a Confirmed one 1:1 Books Payment Event.
Permissions: Billing Manager reads, creates and writes (status and confirm fields read only); System Manager and Removal Manager only read, as for every other billing record (Books Payment Event, Books Checkout); no other role has any right; nobody deletes. The form JS adds Confirm (dialog: amount received, payment time) and Reject (dialog: reason) buttons while the status allows them.

**Provider Select**: add `Lipa Namba` to `Books Hosted Site.provider` and `Books Payment Event.provider`. `Books Checkout` is not touched, and `PROVIDERS` in control `api.py` (the checkout provider list) must NOT gain it. `reconcile.py` filters on `"ClickPesa"` and needs no change.

**Control `report_lipa_namba` order**: `_verify_site`; validate the ID (400); lock the site row `for_update`; refuse `config_pending` when `config_status` isn't Active (as `get_state` does); `_store_facts`; refuse `being_removed`, `already_subscribed`, `plan_not_offered`; apply the AC-7 matrix and the 3 open reports cap (`too_many_reports`); insert; `alerts.send_ops` with the record and the site's other open reports. Catch a duplicate entry error and answer by the matrix.

**`billing.py`**: extract the write half of `apply_clickpesa` into `apply_yearly(row, provider, reference, paid_on, plan_name, amount: Decimal, currency)` and call it from both `apply_clickpesa` and `confirm_lipa_namba`, so the yearly rule, receipt, analytics and push are one code path. Keep today's details: `is_renewal` read before the update, `row.billing_period` passed after it, one receipt only when `paid_until` moved.

**Confirm dialog**: amount (whole TZS) and payment date and time (Frappe Datetime field, shown and read in the site's `time_zone`, else `Africa/Dar_es_Salaam`; the server converts to naive UTC). A read only preview of the new `paid_until`, and the 30 days ahead warning, come from a `billing.preview_lipa_namba(name, paid_on)` read only call before the manager presses Confirm.

### API surface

| Method (whitelisted) | HTTP | Key inputs | Key outputs | Auth | Key errors |
|---|---|---|---|---|---|
| `frappe_books.subscription.api.get_subscription` (changed) | GET/POST | unchanged | adds `lipa_namba: {network, number, account_name, amount: int \| null, currency: "TZS", reported_reference, reported_on, pending: bool} \| null` | read on Books Subscription | unchanged |
| `frappe_books.subscription.api.start_checkout` (changed) | POST | unchanged | unchanged | `SUBSCRIBER_ROLES` | `PaymentUnavailable` (ClickPesa outage cases, AC-1) |
| `frappe_books.subscription.api.report_lipa_namba` (new) | POST | `transaction_id: str` | `{reference, reported_on}` | `SUBSCRIBER_ROLES`, allowed while locked | not offered (AC-3); phase checks as `start_checkout`; bad ID (field message); refusal messages; `ControlSiteUnreachable` → AC-8 message |
| `rarebooks_control.api.report_lipa_namba` (new, guest, signed) | POST | `site`, `issued_at`, `transaction_id`, `site_facts()` | 200 `{reference, status: "Reported"}` via `signing.signed_response` | site signature, `_verify_site("report_lipa_namba", REPORT_LIMIT)` with `REPORT_LIMIT = 5` | 400 bad ID; 409 `config_pending`, `being_removed`, `already_subscribed`, `plan_not_offered`, `reference_used`, `too_many_reports`; 429 rate limit (the customer site sees any non 200, non 409 answer as unreachable, so AC-8) |
| `rarebooks_control.billing.confirm_lipa_namba` (new) | POST | `name: str`, `amount_received: str`, `paid_on: str` | `{status, paid_until}` | `frappe.only_for("Billing Manager")` | wrong status; removed or being removed site; live PayPal; future time; amount mismatch (AC-11) |
| `rarebooks_control.billing.reject_lipa_namba` (new) | POST | `name: str`, `reason: str` | `{status}` | `frappe.only_for("Billing Manager")` | wrong status; empty reason |
| `rarebooks_control.billing.preview_lipa_namba` (new, read only) | GET | `name: str`, `paid_on: str` | `{paid_until, already_ahead: bool}` | `frappe.only_for("Billing Manager")` | bad date |

Every new control method carries type annotations (`require_type_annotated_api_methods`). The signed endpoint answers only through `signing.signed_response`.

Customer site refusal messages for `report_lipa_namba`: `reference_used` → "This transaction ID was already used. Check the ID in your M-Pesa message."; `too_many_reports` → "You have sent several transaction IDs already. We'll check them and get back to you."; `config_pending` → the AC-8 message; `being_removed`, `already_subscribed` → today's `_refusal_message` texts; `plan_not_offered` → "Lipa Namba isn't set up yet. Send your transaction ID to us in the support chat."; unknown → the AC-8 message.

### Value sourcing

| Action | Value produced / displayed | Source |
|---|---|---|
| `get_subscription` | number, account name, network | `lipa_namba.py` constants |
| `get_subscription` | amount | ClickPesa Yearly `amount` in the plans cache, else `Books Subscription.last_yearly_price`, else `null` (AC-6) |
| `get_subscription` | whether the block is sent | `offered_plan()` provider is ClickPesa, plus the phase checks of `start_checkout` |
| `get_subscription` | `reported_reference`, `reported_on`, `pending` | Books Subscription fields; `pending` = set and `reported_on` + `PENDING_DAYS` is after now (UTC) |
| page | show the panel or not | `lipa_namba`, `plans_error`, `plans`, the Subscribe error's `exc_type` (AC-1) |
| `report_lipa_namba` (site) | normalized ID | `transaction_id` input through `normalize_reference` |
| control `report_lipa_namba` | `plan`, `amount_expected` | `api.plan_for(row, "ClickPesa", "Yearly")` (honours `allow_test_plans`, as checkout does) |
| control `report_lipa_namba` | ops email content | the record plus the site's other `Reported` records |
| `confirm_lipa_namba` | amount to compare | `amount_expected` on the record (price at report time), whole TZS; `amount_received` input with commas and spaces removed, parsed as `Decimal`, must be a positive whole number |
| `confirm_lipa_namba` | `paid_on` | input, the time on the M-Pesa statement, in the site's `time_zone` (else `Africa/Dar_es_Salaam`), stored naive UTC; not in the future, not more than 30 days before `reported_on` |
| `confirm_lipa_namba` | Payment Event `event_id`, `event_type`, `raw_payload` | `lipa:<record name>`, `lipa_namba_confirmed`, JSON of the record fields plus `confirmed_by` |
| `confirm_lipa_namba` | `paid_until` | `state.clickpesa_paid_until(row.paid_until, paid_on, row.trial_ends_on, row.time_zone)`, never earlier than the old value |
| `confirm_lipa_namba` | `is_renewal` for analytics | `bool(row.last_payment_on)` read before the update, as `apply_clickpesa` does |
| `reject_lipa_namba` | email language | `receipt_language(row.language)` |
| `reject_lipa_namba` | recipient | `row.owner_email` |

### Key invariants

- The number and name exist in exactly one file (`lipa_namba.py`). Changing them is a release of this repo.
- A report never changes billing. Spec 0008 AC-7 says lock, ask the provider, then write. Lipa Namba has no provider API, so "ask the provider" is the Billing Manager reading the M-Pesa statement before pressing Confirm; the code still locks the site row first and checks everything it can.
- One transaction ID pays for one year on one site (unique index on `transaction_id`).
- A Lipa Namba payment never moves `paid_until` earlier.
- Lock order is always the site row, then the Lipa Namba record (matches `confirm_clickpesa`), in report, confirm and reject alike, so they can't deadlock or race.
- At most 3 open reports per site.
- A USD site never gets the block, never shows the panel, and can't report.

### Security model

- Customer site: `report_lipa_namba` checks `SUBSCRIBER_ROLES` on the server. It sends only the ID and the existing site facts, signed with the site secret.
- Control site: the endpoint is guest, accepts only a valid site signature and is rate limited per site. It never trusts a site name in the body without the signature. Confirm and reject need the Billing Manager role. Only a Billing Manager creates or writes a Books Lipa Namba Payment; a System Manager or Removal Manager only reads it. `frappe.only_for` lets Administrator through, as everywhere on the control site. No delete permission, so the audit trail stays.
- Data: an M-Pesa transaction ID is not personal data on its own. No phone number or payer name is collected or sent to PostHog (spec 0027). The account name on the panel is the business owner's registered Lipa Namba name, shown on purpose.

### Configuration required

- None. No new site config keys, no secrets. The details are code constants.

### Critical test scenarios

- Happy path: TZS site with `books_control_url` pointing at a dead host opens the Subscription page, sees the panel with the saved `last_yearly_price`, reports `QAB12CD34E`; the control record is `Reported`; a Billing Manager confirms with the right amount; the push arrives and the lock lifts. Verifies **AC-1**, **AC-7**, **AC-9**, **AC-10**.
- ClickPesa works: plans load and checkout returns a link; no panel. Verifies **AC-2**.
- PayPal site: `lipa_namba` is null; `report_lipa_namba` refuses. Verifies **AC-3**.
- Refusals: `being_removed` on Subscribe shows its message, no panel; unknown code and `plan_not_offered` show the panel. Verifies **AC-1**, **AC-4**.
- Grep guard: a node test fails if `67249290` appears under `frontend/src`. Verifies **AC-5**.
- No amount known: empty cache and empty `last_yearly_price` show the "ask us" text. Verifies **AC-6**.
- Bad IDs: `abc`, a pasted SMS, 13 characters are refused on both sides; ` qab12cd34e ` is accepted as `QAB12CD34E`; the same ID twice for one site gives one record and one email; the same ID from another site gets `reference_used`. Verifies **AC-7**.
- Report while the control site is down: AC-8 message and chat button, Books Subscription unchanged. Verifies **AC-8**.
- Amount mismatch: confirm with TZS 1 less is refused and nothing changes. Verifies **AC-11**.
- Reject then confirm: owner email queued in Swahili for a `sw` site; later confirm works. Verifies **AC-12**.
- Desk record by a Billing Manager confirms; a System Manager and a Removal Manager can read it but not create, write or delete it, and a System Manager gets a permission error from confirm, reject and preview; a user with no billing role (a Books User) can't read it. Verifies **AC-13**.
- A Books User on the customer site gets a permission error; a Books Manager on a locked site can report. Verifies **AC-14**.
- Two confirms in parallel threads: one `Applied` event, one refusal; two parallel first reports of one ID: one record. Verifies **AC-15**.
- Re-report a rejected ID: back to `Reported`, one new email; confirm twice after a reject: second refused. Verifies **AC-7**, **AC-12**.
- Desk record for a removed site: confirm refused. Verifies **AC-10**, **AC-13**.
- Old customer release: a pushed `provider: "Lipa Namba"` is refused and the push shows `Failing` (documents the deploy precondition). Verifies the migration plan.
- A report with no confirm leaves `paid_until` unchanged. Verifies **AC-16**.
- Playwright at 375px and 1280px in English and Swahili: the panel, copy button and form fit without horizontal scroll. Verifies **AC-17**.

## Build plan

Tracer Bullet: one report and one confirm end to end first, then the remaining failure cases and polish.

1. [x] Customer site: `lipa_namba.py`, the `Lipa Namba` provider option and three Books Subscription fields (one migration), `PROVIDERS` in `state.py` and clearing the report fields in `apply_state`, `last_yearly_price` saved in `pull_state`, the `lipa_namba` block in `get_subscription`, `PaymentUnavailable` in `_request_checkout`. Python tests. Satisfies **AC-1**, **AC-3**, **AC-4**, **AC-5**, **AC-6**, **AC-9**.
2. [x] Customer site: `report_lipa_namba` with role check, lock allowlist entry, ID normalizing, refusal messages and the AC-8 path; `REPORT_LIPA_NAMBA` in `control.py`. Python tests with `call_control` patched. Satisfies **AC-7**, **AC-8**, **AC-14**.
3. [x] Control site: the Books Lipa Namba Payment doctype (with the unique index), the `Lipa Namba` provider option on Books Hosted Site and Books Payment Event (one migration), the signed `report_lipa_namba` endpoint with `REPORT_LIMIT`, the row lock, the AC-7 matrix and the 3 open reports cap, and the `alerts.send_ops` email. Tests. Satisfies **AC-7**, **AC-16**.
4. [x] Control site: extract `apply_yearly` from `apply_clickpesa` (existing ClickPesa tests must stay green), then `confirm_lipa_namba` with its checks and the Payment Event, `preview_lipa_namba`, and the desk Confirm dialog with the preview and warning. Tests, including the parallel confirm. Satisfies **AC-10**, **AC-11**, **AC-13**, **AC-15**, **AC-16**.
5. [x] Frontend thread: `LipaNambaPanel.vue`, the `showLipaNamba` rule and `exc_type` read in `Subscription.vue`, types and `isLipaNambaPending` in `utils/subscription.ts`, node tests and the `67249290` grep guard. Now run one real report and confirm end to end against a local control bench. Satisfies **AC-1**, **AC-2**, **AC-5**, **AC-9**.
6. [x] Control site: `reject_lipa_namba`, the Reject button, the owner email (queued, in the site's language), and confirm accepting a `Rejected` record. Tests. Satisfies **AC-12**.
7. [x] Translations: every new string in `frappe_books/locale/sw.po` (spec 0033 flow) and `rarebooks_control/translations/sw.csv`. Playwright pass at 375px and 1280px, English and Swahili. Satisfies **AC-17**.
8. [ ] Control site: give Removal Manager read only on Books Lipa Namba Payment (amendment of 2026-12-08), and a test that System Manager and Removal Manager read but can't create, write or delete, and that a Books User can't read. Satisfies **AC-13**.

## Migration plan

**Strategy**: feature flagged by deploy order, no data backfill.
**Phases**:
1. Release `rarebooks-web` to every hosted site first (steps 1, 2, 5, 7). Sites now accept `provider: "Lipa Namba"` in a push and show the panel. A report against the old control site gets a 404, which `call_control` treats as unreachable, so the AC-8 support chat message shows. Safe on its own.
2. Release `rarebooks_control` (steps 3, 4, 6). Reports now land and can be confirmed.
**Rollback**: revert the control release first; customer sites keep showing the panel and fall back to the support chat path. Reverting the customer site release while a site already holds `provider = "Lipa Namba"` would make Select validation fail on its next save, so leave the option in place on any rollback.
**Risks**: a confirm pushed to a site not yet on phase 1 is refused as `InvalidPushError` and the push goes `Failing` with the existing alert. Precondition for phase 2: every hosted site is on the phase 1 release (one Frappe Cloud bench group update). No version check in code; the push failure alert is the safety net.

## Consequences

**Positive**:
- A Tanzanian customer is never stuck at a dead end when ClickPesa is down or not yet live.
- Every manual payment has a record, an ops alert, a Payment Event and a receipt, the same trail as ClickPesa.
- `apply_yearly` makes the yearly paid period rule one code path for both providers.

**Negative / tradeoffs**:
- Each Lipa Namba payment costs a Billing Manager a manual check of the M-Pesa statement, and the customer stays locked until then (possibly overnight).
- Changing the number or name needs a release of `rarebooks-web`.
- If the control site is down and the customer reports, they must repeat the ID in the support chat.
- A rejection doesn't clear the pending note on the customer site (that would need a new field in the signed push); the note can say "waiting" for up to 7 days after a reject, softened by the rejection email and the open form.
- The provider list grows to three in two repos, and the deploy order above must be kept.

**Neutral**:
- No change to the signed push contract fields; only a new allowed value for `provider`.
- Analytics get `payment_confirmed` with provider `Lipa Namba` through `queue_payment_confirmed`; no new event for a report.

## Follow-up

- [ ] Decide under spec 0027 whether a `lipa_namba_reported` analytics event is wanted (left out here).
- [ ] Once ClickPesa is live in production, watch how often the panel shows; if often, look at the ClickPesa failure itself.
- [ ] `rarebooks_control/rarebooks_control/doctype/AGENTS.md` should list the new doctype (left to `/sync`).
