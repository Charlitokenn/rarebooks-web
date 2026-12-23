"""Whether the store is open, and the store settings a guest may read (spec 0040 AC-4, AC-5).

Both functions read without a permission check, so the store pages can call them for Guest. They are
plain functions, not whitelisted: spec 0041's guest methods decide what they expose.
"""

import frappe
from frappe import _
from frappe.utils import cint, get_url

from frappe_books.accounting.money import company_currency
from frappe_books.subscription import address, clock

DOCTYPE = "Books Store Settings"

# The fields `public_settings()` copies as they are stored. Anything not named here stays on the server:
# the price list, locations, the fee item, payment methods and hold hours (AC-5).
PUBLIC_FIELDS = (
	"store_name",
	"logo",
	"banner",
	"brand_color",
	"whatsapp_number",
	"phone",
	"email",
	"contact_address",
	"instagram_url",
	"tiktok_url",
	"facebook_url",
	"delivery_policy",
	"return_policy",
	"privacy_policy",
	"store_tagline",
)
PUBLIC_CHECKS = ("offer_delivery", "offer_pickup", "pay_on_delivery")

# What the store uses when no brand colour is saved (AC-10).
DEFAULT_BRAND_COLOR = "#1f2937"


def store_is_open() -> bool:
	"""On, and the site not locked. Every store page checks this before it serves anything (AC-4)."""
	enabled = cint(frappe.db.get_singles_dict(DOCTYPE).get("store_enabled"))
	return bool(enabled) and not clock.is_locked()


def public_settings() -> dict:
	"""Exactly the settings a guest may see (AC-5). A test pins the key set."""
	stored = frappe.db.get_singles_dict(DOCTYPE)
	settings = {field: stored.get(field) for field in PUBLIC_FIELDS}
	settings.update({field: bool(cint(stored.get(field))) for field in PUBLIC_CHECKS})
	settings["brand_color"] = settings["brand_color"] or DEFAULT_BRAND_COLOR
	settings["delivery_fee"] = stored.get("delivery_fee") or 0
	settings["pickup_points"] = [
		{"key": row.name, "label": row.label, "address": row.address, "opening_hours": row.opening_hours}
		for row in _enabled_rows("pickup_points", ["name", "label", "address", "opening_hours"])
	]
	settings["payment_options"] = [
		{"label": row.label, "instructions": row.instructions}
		for row in _enabled_rows("payment_options", ["label", "instructions"])
	]
	settings["store_url"] = store_url()
	settings["currency"] = company_currency()
	return settings


def default_privacy_policy() -> str:
	"""The privacy text a new store starts with, in the site's language (AC-11). Spec 0046 adds the pixel
	sentence when it adds pixels.
	"""
	return _(
		"We collect your name, phone number and delivery address only to handle your order. "
		"We use them to contact you about your order by WhatsApp or phone. "
		"We don't sell or share them with anyone else."
	)


def store_url() -> str:
	"""The address buyers open the store at (AC-19): the hosted site's primary address, else this site's."""
	if clock.is_managed():
		return address.primary_host() or ""
	return get_url()


def _enabled_rows(parentfield: str, fields: list[str]) -> list:
	table = frappe.get_meta(DOCTYPE).get_field(parentfield).options
	return frappe.get_all(
		table,
		filters={"parent": DOCTYPE, "parenttype": DOCTYPE, "parentfield": parentfield, "enabled": 1},
		fields=fields,
		order_by="idx asc",
	)
