"""Which shop location income and expenses belong to (spec 0029).

Ledger rows carry the location of the document that posted them, so the P&L can show one location or all of
them. Tracking is off until a Books Manager turns it on in Books Accounting Settings; which locations a user may
see comes from their User Permissions on Books Location.
"""

import frappe
from frappe import _
from frappe.permissions import get_user_permissions

LOCATION = "Books Location"
# The filter value a report or the dashboard sends for ledger rows with no location (spec 0029 AC-11, AC-14).
NO_LOCATION = "__none__"

# Where a new document's location comes from after the user's own (spec 0029 AC-3): the existing stock
# location of the shop, reused as the money default.
SALES_FALLBACK = (("Books Defaults", "shipment_location"),)
PURCHASE_FALLBACK = (("Books Defaults", "purchase_receipt_location"),)
STOCK_FALLBACK = (("Books Inventory Settings", "default_location"),)


def tracking_enabled() -> bool:
	return bool(frappe.db.get_single_value("Books Accounting Settings", "enable_location_tracking"))


def allowed_locations(user: str | None = None) -> list[frappe._dict]:
	"""The user's Books Location User Permission rows; none means no limit (Administrator never has one)."""
	rows = get_user_permissions(user or frappe.session.user).get(LOCATION) or []
	seen = set()
	unique = []
	for row in rows:
		if row.doc not in seen:
			seen.add(row.doc)
			unique.append(row)
	return unique


def is_limited(user: str | None = None) -> bool:
	return bool(allowed_locations(user))


def user_default_location(user: str | None = None) -> str | None:
	"""The location marked default for the user, else their only allowed one (spec 0029 AC-3)."""
	rows = allowed_locations(user)
	for row in rows:
		if row.is_default:
			return row.doc
	if len(rows) == 1:
		return rows[0].doc
	return None


def default_location(fallbacks=STOCK_FALLBACK) -> str | None:
	"""The default chain of spec 0029 AC-3: the user's location, then the shop's stock location."""
	if location := user_default_location():
		return location
	for doctype, fieldname in fallbacks:
		if location := frappe.db.get_single_value(doctype, fieldname):
			return location
	return None


def fill_location(doc, fallbacks=STOCK_FALLBACK, fieldname="location"):
	"""Fill an empty location from the default chain while tracking is on."""
	if tracking_enabled() and not doc.get(fieldname):
		doc.set(fieldname, default_location(fallbacks))


def require_location(doc, fieldname="location"):
	if tracking_enabled() and not doc.get(fieldname):
		frappe.throw(_("Pick a location."), title=_("Location required"))


def invoice_fallbacks(invoice):
	"""A sales invoice falls back to where it ships from, a purchase invoice to where it receives (AC-3)."""
	return PURCHASE_FALLBACK if invoice.is_purchase else SALES_FALLBACK


def shared_location(values) -> str | None:
	"""The one location every value has, or None when they differ, any is empty, or there are none (AC-9)."""
	values = list(values)
	if values and all(values) and len(set(values)) == 1:
		return values[0]
	return None


def location_conditions(location: str | None) -> list[list]:
	"""The ledger filter for one report or dashboard location pick; none while tracking is off (AC-1, AC-11).

	An empty pick is "All locations". "No location" is only for users who can see every location, since the
	rows it finds are hidden from the others (AC-16).
	"""
	if not location or not tracking_enabled():
		return []
	if location == NO_LOCATION:
		if is_limited():
			frappe.throw(
				_("Only users who can see every location can view entries with no location."),
				frappe.PermissionError,
			)
		return [["location", "is", "not set"]]
	return [["location", "=", location]]


def validate_tracking_switch(settings):
	"""Turning tracking on needs two locations to tell apart (spec 0029 AC-1)."""
	if settings.enable_location_tracking and settings.has_value_changed("enable_location_tracking"):
		if frappe.db.count(LOCATION) < 2:
			_throw_two_locations()


def validate_location_delete(location):
	"""While tracking is on, a location can't be deleted if fewer than two would be left (spec 0029 AC-1)."""
	if tracking_enabled() and frappe.db.count(LOCATION, {"name": ["!=", location.name]}) < 2:
		_throw_two_locations()


def _throw_two_locations():
	frappe.throw(_("Add a second location before tracking income and expenses by location."))


def boot_block() -> dict:
	"""What /books needs to show the location fields, filters and picker (spec 0029 decision)."""
	try:
		return {
			"enabled": tracking_enabled(),
			"limited": is_limited(),
			"default": user_default_location(),
		}
	except Exception:
		# The boot must never fail over this; the screens treat a missing block as tracking off.
		frappe.log_error(title="Books locations boot")
		return {"enabled": False, "limited": False, "default": None}
