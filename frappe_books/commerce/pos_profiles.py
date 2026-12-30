"""Which POS profiles a user may sell under, and the values, lock and counter account of each (spec 0028).

A profile of `None` is the default counter: it exists only when Books Pos Settings names no profile,
and it reads every value from Books Pos Settings.
"""

from contextlib import contextmanager

import frappe
from frappe import _

from frappe_books.accounting.money import as_decimal

SETTINGS = "Books Pos Settings"
PROFILE = "Books Pos Profile"


class CounterChangedError(frappe.ValidationError):
	"""The counter changed while this request waited for its lock; a new request reads it afresh."""


def settings_profile() -> str | None:
	"""The POS Settings profile, the one unlisted users sell under."""
	return frappe.db.get_single_value(SETTINGS, "pos_profile") or None


def normalise(profile: str | None) -> str | None:
	"""A call that sends no profile means the POS Settings one, so older clients keep working (AC-2)."""
	return profile or settings_profile()


def is_manager(user: str | None = None) -> bool:
	"""A manager can write POS Settings, the same test `is_held_to_pos_limits` uses."""
	return bool(frappe.has_permission(SETTINGS, "write", user=user or frappe.session.user))


def allowed_profiles(user: str | None = None) -> list[str | None]:
	"""Return the profiles the user may use, the POS Settings one (or the default counter) first (AC-2)."""
	key = (user or frappe.session.user, settings_profile())
	# Cached for the request, as every POS write asks; a profile save clears it.
	cache = getattr(frappe.local, "books_allowed_pos_profiles", None)
	if cache is None:
		cache = frappe.local.books_allowed_pos_profiles = {}
	if key not in cache:
		cache[key] = _allowed_profiles(*key)
	return cache[key]


def clear_allowed_profiles():
	frappe.local.books_allowed_pos_profiles = {}


def _allowed_profiles(user: str, default: str | None) -> list[str | None]:
	return _at_allowed_locations(user, _listed_profiles(user, default))


def _listed_profiles(user: str, default: str | None) -> list[str | None]:
	if is_manager(user):
		others = frappe.get_all(
			PROFILE, filters={"name": ["!=", default or ""]}, pluck="name", order_by="name"
		)
		return [default, *others]
	listed = frappe.get_all(
		"Books Pos Profile User",
		filters={"user": user, "parenttype": PROFILE, "parentfield": "users"},
		pluck="parent",
		distinct=True,
		order_by="parent",
	)
	return listed or [default]


def _at_allowed_locations(user: str, profiles: list[str | None]) -> list[str | None]:
	"""Drop the profiles at a location the user may not see, as their User Permissions do (spec 0029).

	The rows above come from `get_all`, which skips User Permissions. A profile with no location is kept, as
	Frappe keeps an empty link.
	"""
	from frappe_books.accounting.locations import allowed_location_names

	allowed = allowed_location_names(user, PROFILE)
	if not allowed:
		return profiles
	return [
		profile
		for profile in profiles
		if (location := profile_value(profile, "inventory")) in allowed or not location
	]


def profile_label(profile: str | None) -> str:
	return profile or _("the default counter")


def check_profile(profile: str | None):
	"""Refuse a profile the user may not use, however the call came in (AC-4)."""
	if profile not in allowed_profiles():
		frappe.throw(
			_("You are not allowed to use POS profile {0}.").format(profile_label(profile)),
			frappe.PermissionError,
		)


def profile_value(profile: str | None, fieldname: str):
	"""Return the profile's value, else the POS Settings one (replaces `pricing.pos_setting`)."""
	if profile:
		value = frappe.db.get_value(PROFILE, profile, fieldname)
		if value is not None and value != "":
			return value
	if frappe.get_meta(SETTINGS).has_field(fieldname):
		return frappe.db.get_single_value(SETTINGS, fieldname)
	return None


def validate_max_discount(doc):
	"""POS Settings and each profile limit cashier discounts to a percent, and to an amount for one sale; 0 is
	no limit (spec 0050 AC-17, AC-26)."""
	if not 0 <= as_decimal(doc.max_discount_percent) <= 100:
		frappe.throw(_("Maximum Discount % must be between 0 and 100."))
	if as_decimal(doc.max_discount_amount) < 0:
		frappe.throw(_("Maximum Discount Amount cannot be negative."))


def counter_cash_account(profile: str | None) -> str:
	"""Return the account the profile's POS cash goes through until its shift closes (AC-6)."""
	account = profile_value(profile, "cash_account")
	if not account:
		if profile:
			frappe.throw(
				_(
					"POS Counter Cash Account is not set. Please set it on POS Profile {0} or POS Settings"
				).format(profile)
			)
		frappe.throw(_("POS Counter Cash Account is not set. Please set it on POS Settings"))
	return account


def lock_counter(profile: str | None) -> str:
	"""Lock the profile row (POS Settings for the default counter), so its shift changes and sales run
	one at a time, and return its counter cash account (AC-5, AC-8)."""
	if profile:
		frappe.db.get_value(PROFILE, profile, "name", for_update=True)
	else:
		frappe.get_doc(SETTINGS, for_update=True)
	return counter_cash_account(profile)


@contextmanager
def fresh_counter_read(profile: str | None):
	"""Turn a refused locking read into a message the cashier can act on (spec 0028 AC-5, AC-8).

	A request reads before it takes the counter lock, so its snapshot is older than the wait. With
	MariaDB's `innodb_snapshot_isolation` (on by default from 11.8), a locking read of a row another
	request committed in that time fails with error 1020, which Frappe raises as a deadlock. Nothing was
	written, and a new request starts a fresh snapshot, so asking to try again is the whole recovery.
	"""
	try:
		yield
	except frappe.QueryDeadlockError:
		frappe.throw(
			_("POS counter {0} changed while this request waited. Please try again.").format(
				profile_label(profile)
			),
			CounterChangedError,
		)


def validate_frozen_counter(doc, profile: str | None):
	"""A counter's location and cash account stay as they are while its shift is open, so its sales
	and its close use one location and one account (spec 0028 AC-12)."""
	if doc.is_new() or not (doc.has_value_changed("inventory") or doc.has_value_changed("cash_account")):
		return
	from frappe_books.commerce.pos import open_shift_name

	if open_shift_name(profile):
		frappe.throw(
			_("Close the open POS shift for {0} before changing its location or cash account.").format(
				profile_label(profile)
			)
		)


def invoice_profile(invoice) -> str | None:
	"""The profile a POS invoice sells under: its own, else POS Settings'."""
	return normalise(invoice.get("pos_profile"))


def invoice_counter_account(invoice) -> str:
	"""Cash for a POS invoice uses its shift's counter, else its profile's, else POS Settings' (AC-6).

	The shift's account holds even after the shift closed, so a late payment clears the right counter.
	"""
	shift = invoice.get("pos_opening_shift")
	account = shift and frappe.db.get_value("Books Pos Opening Shift", shift, "cash_account")
	return account or counter_cash_account(invoice_profile(invoice))


@frappe.whitelist()
def get_pos_profiles() -> list[dict]:
	"""Return the profiles the caller may use, with their location and open shift (AC-2, AC-3)."""
	frappe.has_permission("Books Pos Opening Shift", "read", throw=True)
	if not frappe.db.get_single_value("Books Inventory Settings", "enable_point_of_sale"):
		return []
	from frappe_books.commerce.pos import open_shift_name

	return [
		{
			"name": profile,
			"inventory": profile_value(profile, "inventory"),
			"open_shift": open_shift_name(profile),
		}
		for profile in allowed_profiles()
	]


def open_shifts_report() -> list[dict]:
	"""List the open shifts by profile, read only, to confirm none is open before a rollback.

	The code before spec 0028 counts a close by date range across every profile, so a shift left open
	through a rollback would close with other profiles' sales in it. Run with
	`bench --site <site> execute frappe_books.commerce.pos_profiles.open_shifts_report`; an empty list
	means it is safe to roll back.
	"""
	from frappe_books.commerce.pos import open_shifts

	shifts = open_shifts()
	if not shifts:
		return []
	details = {
		row.name: row
		for row in frappe.get_all(
			"Books Pos Opening Shift",
			filters={"name": ["in", list(shifts.values())]},
			fields=["name", "opening_date", "owner"],
		)
	}
	return [
		{
			"pos_profile": profile,
			"label": profile_label(profile),
			"opening_shift": shift,
			"opening_date": str(details[shift].opening_date),
			"opened_by": details[shift].owner,
		}
		for profile, shift in sorted(shifts.items(), key=lambda item: item[0] or "")
	]
