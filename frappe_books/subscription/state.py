"""The only writers of Books Subscription: install, the patch, `apply_state` and the control site sync."""

from contextlib import contextmanager

import frappe
from frappe import _
from frappe.utils import get_datetime, getdate

from frappe_books.subscription.clock import DOCTYPE, utc_now

PROVIDERS = ("PayPal", "Lipa Namba")
BILLING_PERIODS = ("Monthly", "Yearly")
# Spec 0035 AC-9: the cached Lipa Namba fields, written only by `save_lipa_namba`.
LIPA_NAMBA_FIELDS = (
	"lipa_namba_image_hash",
	"lipa_namba_image_url",
	"lipa_namba_number",
	"lipa_namba_account_name",
	"lipa_namba_whatsapp",
	"lipa_namba_refused_hash",
)


class InvalidPushError(frappe.ValidationError):
	"""A push or pull value that fails the checks below. Only this answers 400; anything else is a 500 (spec 0007)."""

	http_status_code = 400


def start_trial():
	"""Start the 30 day clock now, once. Install and the patch call this."""
	facts = _locked_facts()
	if facts.trial_started_on:
		return
	facts.trial_started_on = utc_now()
	save_facts(facts)


def restart_trial_at_claim():
	"""Start the trial again now, when a sign up claims this pool site (spec 0014 AC-22).

	A pool site may sit built for weeks; its owner's day 1 is the claim day, not the install day.
	"""
	facts = _locked_facts()
	facts.trial_started_on = utc_now()
	save_facts(facts)


def move_trial_start(started_on):
	"""Staging only (spec 0010 build task 13): put the trial start earlier, so a test site reaches a later day
	without waiting. Never later, so it can only end a trial sooner."""
	facts = _locked_facts()
	if facts.trial_started_on and started_on >= get_datetime(facts.trial_started_on):
		frappe.throw(_("The trial start can only move earlier."))
	facts.trial_started_on = started_on
	save_facts(facts)


def apply_state(state: dict):
	"""Apply the push fields by hand: `bench --site <site> execute frappe_books.subscription.apply_state --kwargs ...`.

	Lifts or sets the lock before the control site exists. Keys left out stay as they are; unknown keys are ignored.
	Takes the row lock like every other writer, so it can't collide with a push on a live site (spec 0007).
	"""
	facts = _locked_facts()
	set_facts(facts, state)
	save_facts(facts)


def apply_synced_state(state: dict, issued_at, prices: dict[str, int] | None = None) -> bool:
	"""Apply a verified push or pull. One not strictly newer than the last applied one is ignored (AC-11).

	A pull also passes the Lipa Namba `prices` it fetched, kept for an outage (spec 0053 AC-6) on the same locked
	write: 0 for a plan that isn't offered, so a disabled plan disappears. A push knows no prices, passes None and
	leaves them alone. Returns whether the state was applied. Raises `InvalidPushError` on a bad value,
	before anything changes.
	"""
	facts = _locked_facts()
	# Saved only when it changed: every save of the single writes a Version row.
	stored = {"Monthly": facts.last_monthly_price or 0, "Yearly": facts.last_yearly_price or 0}
	price_changed = prices is not None and prices != stored
	if price_changed:
		facts.last_monthly_price, facts.last_yearly_price = prices["Monthly"], prices["Yearly"]
	if facts.last_synced_on and issued_at <= get_datetime(facts.last_synced_on):
		if price_changed:
			save_facts(facts)
		return False
	set_facts(facts, state)
	facts.last_synced_on = issued_at
	save_facts(facts)
	return True


def mark_checkout_started():
	"""Drives the payment pending note (AC-15) until a newer `paid_until` arrives."""
	facts = _locked_facts()
	facts.checkout_started_on = utc_now()
	save_facts(facts)


def save_lipa_namba(values: dict | None, file_url: str | None, refused_hash: str | None = None) -> bool:
	"""Save the cached Lipa Namba fields from a `get_state` block (spec 0035 AC-9). Returns whether they changed.

	Separate from `apply_synced_state`, so it runs whether or not the state was newer. `values` is None for
	`enabled: false`, which clears every field. Otherwise the text follows the block, while the image hash and
	URL move only with a `file_url` the caller checked and wrote; with none they keep the previous copy. A
	refused hash is stored, and a block with any other hash clears the stored one.
	"""
	facts = _locked_facts()
	before = {field: facts.get(field) or None for field in LIPA_NAMBA_FIELDS}
	after = dict.fromkeys(LIPA_NAMBA_FIELDS)
	if values is not None:
		after.update(before)
		after.update(
			{
				"lipa_namba_number": values["number"],
				"lipa_namba_account_name": values["account_name"],
				"lipa_namba_whatsapp": values["whatsapp_number"],
			}
		)
		if file_url:
			after.update({"lipa_namba_image_hash": values["hash"], "lipa_namba_image_url": file_url})
		if refused_hash:
			after["lipa_namba_refused_hash"] = refused_hash
		elif values["hash"] != before["lipa_namba_refused_hash"]:
			after["lipa_namba_refused_hash"] = None
	if after == before:
		# Every save of the single writes a Version row.
		return False
	facts.update(after)
	save_facts(facts)
	return True


def clear_retired_lipa_namba_reports():
	"""The patch for spec 0035 AC-11: the 0034 report fields are no longer written, so clear what they hold."""
	facts = _locked_facts()
	if not facts.lipa_namba_reference and not facts.lipa_namba_reported_on:
		return
	facts.lipa_namba_reference = None
	facts.lipa_namba_reported_on = None
	save_facts(facts)


def move_provider(old: str, new: str):
	"""The patch for spec 0053 AC-18: rename a stored provider and forget the old yearly price.

	Safe to repeat. Only a pull made after the move stores a monthly price, so with one stored the yearly price
	is a new one and stays.
	"""
	facts = _locked_facts()
	old_price = facts.last_yearly_price and not facts.last_monthly_price
	if facts.provider != old and not old_price:
		return
	if facts.provider == old:
		facts.provider = new
	if old_price:
		facts.last_yearly_price = 0
	save_facts(facts)


def set_removal_hold(export_sent_on, removal_hold_until):
	"""Write, or with both None clear, the two removal hold fields (spec 0007 AC-8, AC-11). Safe to repeat."""
	facts = _locked_facts()
	stored = (_datetime_or_none(facts.export_sent_on), _datetime_or_none(facts.removal_hold_until))
	if stored == (_datetime_or_none(export_sent_on), _datetime_or_none(removal_hold_until)):
		return
	facts.export_sent_on = export_sent_on
	facts.removal_hold_until = removal_hold_until
	save_facts(facts)


def set_facts(facts, state: dict):
	"""Copy validated push fields onto the single.

	A newer `paid_until` clears the pending checkout and any removal hold (spec 0007 AC-11).
	"""
	values = _validated(state)
	if "paid_until" in values and _is_newer(values["paid_until"], facts.paid_until):
		facts.checkout_started_on = None
		facts.export_sent_on = None
		facts.removal_hold_until = None
	facts.update(values)


def save_facts(facts):
	with syncing():
		facts.save(ignore_permissions=True)


def _locked_facts():
	"""The single read with a row lock (SELECT ... FOR UPDATE), held until this transaction ends.

	A locking read sees the latest committed rows, not the cache or this transaction's older snapshot,
	so a second push, pull or checkout waits here for the first to commit and then builds on its result.
	Take it only after any control site call has returned, so the lock is never held across a network wait.
	"""
	return frappe.get_doc(DOCTYPE, DOCTYPE, for_update=True)


@contextmanager
def syncing():
	"""The controller guard lets a save through only inside this block, never from request input."""
	frappe.flags.books_subscription_sync = True
	try:
		yield
	finally:
		frappe.flags.books_subscription_sync = False


def _validated(state: dict) -> dict:
	values = {}
	if "paid_until" in state:
		values["paid_until"] = _date_or_none(state["paid_until"])
	if "provider" in state:
		values["provider"] = _choice(state["provider"], PROVIDERS, "provider")
	if "billing_period" in state:
		values["billing_period"] = _choice(state["billing_period"], BILLING_PERIODS, "billing_period")
	for flag in ("auto_renews", "exempt"):
		if flag in state:
			values[flag] = _check(state[flag], flag)
	if "provider_reference" in state:
		values["provider_reference"] = str(state["provider_reference"] or "") or None
	return values


def _date_or_none(value):
	if not value:
		return None
	try:
		return getdate(value)
	except Exception:
		frappe.throw(_("{0} is not a valid date.").format(frappe.bold(value)), InvalidPushError)


def _choice(value, options: tuple[str, ...], field: str) -> str:
	if not value:
		return ""
	if value not in options:
		frappe.throw(_("{0} is not a valid {1}.").format(frappe.bold(value), field), InvalidPushError)
	return value


def _check(value, field: str) -> int:
	if value not in (0, 1, True, False):
		frappe.throw(_("{0} is not a valid {1}.").format(frappe.bold(value), field), InvalidPushError)
	return int(value)


def _datetime_or_none(value):
	return get_datetime(value) if value else None


def _is_newer(new_paid_until, old_paid_until) -> bool:
	return bool(new_paid_until) and (not old_paid_until or new_paid_until > getdate(old_paid_until))
