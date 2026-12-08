"""The Lipa Namba fallback (spec 0034): the M-Pesa details a Tanzanian site shows when ClickPesa checkout fails.

The number and the account name live only here (AC-5). They are proper nouns, so they are never translated;
changing them is a release of this app.
"""

import re
from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import get_datetime

NETWORK = "Vodacom M-Pesa"
NUMBER = "67249290"
ACCOUNT_NAME = "LIPA CHARLES KENEDY NKONOKI"
CURRENCY = "TZS"
PROVIDER = "ClickPesa"
REFERENCE_PATTERN = re.compile(r"^[A-Z0-9]{8,12}$")
# The waiting note shows this long after a report, unless a newer `paid_until` clears it first (AC-9).
PENDING_DAYS = 7
# The phases where a payment can't be taken, as `start_checkout` refuses them (AC-4).
NOT_PAYABLE_PHASES = ("unmanaged", "exempt", "active")


def is_offered(clock, provider: str | None) -> bool:
	"""Only a ClickPesa site that could start a checkout now gets the fallback (AC-3, AC-4)."""
	if provider != PROVIDER or clock.phase in NOT_PAYABLE_PHASES:
		return False
	return not clock.subscription_starts_on and not clock.first_payment_overdue


def details(clock, provider: str | None, plans: list[dict] | None) -> dict | None:
	"""The `lipa_namba` block of `get_subscription`, or None when the fallback doesn't apply (AC-3, AC-4).

	`plans` is the validated plans cache, before it is cut to the offered plans.
	"""
	if not is_offered(clock, provider):
		return None
	facts = clock.facts
	reported_on = get_datetime(facts.lipa_namba_reported_on) if facts.lipa_namba_reported_on else None
	return {
		"network": NETWORK,
		"number": NUMBER,
		"account_name": ACCOUNT_NAME,
		"amount": yearly_amount(plans) or facts.last_yearly_price or None,
		"currency": CURRENCY,
		"reported_reference": facts.lipa_namba_reference or None,
		"reported_on": f"{reported_on.isoformat()}+00:00" if reported_on else None,
		"pending": bool(facts.lipa_namba_reference and reported_on)
		and clock.now < reported_on + timedelta(days=PENDING_DAYS),
	}


def yearly_amount(plans: list[dict] | None) -> int | None:
	"""The ClickPesa Yearly price in whole TZS, or None when the plans hold none (AC-6)."""
	for plan in plans or []:
		if (plan.get("provider"), plan.get("billing_period")) != (PROVIDER, "Yearly"):
			continue
		amount = plan.get("amount")
		if isinstance(amount, int | float) and not isinstance(amount, bool) and amount > 0:
			return round(amount)
	return None


def normalize_reference(value) -> str:
	"""The M-Pesa transaction ID trimmed and uppercased, or a message at the field (AC-7)."""
	reference = value.strip().upper() if isinstance(value, str) else ""
	if not REFERENCE_PATTERN.match(reference):
		frappe.throw(
			_("Enter the transaction ID from your M-Pesa message: 8 to 12 letters and numbers."),
			title=_("Transaction ID"),
		)
	return reference
