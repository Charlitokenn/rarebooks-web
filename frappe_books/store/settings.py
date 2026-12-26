"""Whether the store is open, the store settings a guest may read, and an item's store price
(spec 0040 AC-4, AC-5, AC-16).

These functions read without a permission check, so the store pages can call them for Guest. They are
plain functions, not whitelisted: the store pages (spec 0041) decide what they expose.
"""

from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import cint, get_url

from frappe_books.accounting.money import company_currency, rounded
from frappe_books.commerce import pricing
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
	"tiktok_pixel_id",
	"meta_pixel_id",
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
	# Singles come back as stored text, so "0.000000000" would read as a fee.
	settings["delivery_fee"] = rounded(stored.get("delivery_fee") or 0)
	settings["pickup_points"] = [
		{"key": row.name, "label": row.label, "address": row.address, "opening_hours": row.opening_hours}
		for row in _enabled_rows("pickup_points", ["name", "label", "address", "opening_hours"])
	]
	settings["payment_options"] = [
		{"key": row.name, "label": row.label, "instructions": row.instructions}
		for row in _enabled_rows("payment_options", ["name", "label", "instructions"])
	]
	# Never the stored fields themselves, only the copies that may be shown now (spec 0047 AC-9, 0048 AC-14).
	settings["share_image"] = share_picture(stored, share_source(stored))
	settings["logo_small"] = current_copy(stored, "logo_small", "logo_source", stored.get("logo"))
	settings["banner_copies"] = banner_copies(stored)
	settings["store_url"] = store_url()
	settings["currency"] = company_currency()
	return settings


def share_source(stored) -> str | None:
	"""The picture the shop's own share copy is made from (spec 0047 AC-10)."""
	return stored.get("banner") or stored.get("logo") or None


def current_copy(stored, copy: str, marker: str, source: str | None) -> str | None:
	"""The address in the field `copy`, or None unless it was made from `source`, the picture shown now, which
	`marker` says (spec 0048 AC-10)."""
	return (stored.get(copy) or None) if source and stored.get(marker) == source else None


def share_picture(stored, source: str | None) -> dict | None:
	"""The share copy kept on an item or the settings, or None unless it was made from `source` (0047 AC-9)."""
	url = current_copy(stored, "share_image", "share_source", source)
	if not url:
		return None
	return {"url": url, "width": cint(stored.get("share_width")), "height": cint(stored.get("share_height"))}


def banner_copies(stored) -> dict | None:
	"""The banner's two copies with the size of the large one, or None unless they are of today's banner."""
	small, large = (
		current_copy(stored, field, "banner_source", stored.get("banner"))
		for field in ("banner_small", "banner_large")
	)
	if not (small and large):
		return None
	return {
		"small": small,
		"large": large,
		"width": cint(stored.get("banner_width")),
		"height": cint(stored.get("banner_height")),
	}


def store_price(item: str) -> Decimal:
	"""The price of one stock unit of `item` in the store."""
	return store_prices([item]).get(item, rounded(0))


def store_prices(items: list[str]) -> dict[str, Decimal]:
	"""Map each item to the price of one stock unit in the store, as entered, tax included or not (AC-16).

	The store's price list row for the item when price lists are on and the list is still enabled and for
	sales; else the item's own rate. Read at call time, so a list disabled later stops counting at once.
	Whatever the number of items, they are read in one query and their list rows in another (spec 0041).
	"""
	if not items:
		return {}
	price_list = frappe.db.get_singles_dict(DOCTYPE).get("price_list")
	if price_list and not (price_lists_on() and _selling_list(price_list)):
		price_list = None
	rows = frappe.get_all("Books Item", filters={"name": ["in", items]}, fields=["name", "unit", "rate"])
	rates = pricing.rates_of(rows, price_list)
	currency = company_currency()
	return {
		row.name: rounded(
			pricing.stock_unit_rate(frappe._dict(item=row.name, unit=row.unit, transfer_unit=None), rates)
			or 0,
			currency,
		)
		for row in rows
	}


def price_lists_on() -> bool:
	return bool(frappe.db.get_single_value("Books Accounting Settings", "enable_price_list"))


def default_privacy_policy() -> str:
	"""The privacy text a new store starts with, in the site's language (AC-11): buyers read it, so the
	language of the Manager who opens the screen never picks it. Ad pixels are not named here: the privacy page
	draws that notice live (spec 0046 AC-15).
	"""
	return _(
		"We collect your name, phone number and delivery address to handle your order, "
		"and we contact you about it by WhatsApp or phone.",
		lang=frappe.get_system_settings("language") or "en",
	)


def store_url() -> str:
	"""The address buyers open the store at (AC-19): the hosted site's primary address, else this site's."""
	if clock.is_managed():
		return address.primary_host() or ""
	return get_url()


def _selling_list(price_list: str) -> bool:
	values = frappe.db.get_value("Books Price List", price_list, ["is_enabled", "is_sales"], as_dict=True)
	return bool(values and values.is_enabled and values.is_sales)


def _enabled_rows(parentfield: str, fields: list[str]) -> list:
	table = frappe.get_meta(DOCTYPE).get_field(parentfield).options
	return frappe.get_all(
		table,
		filters={"parent": DOCTYPE, "parenttype": DOCTYPE, "parentfield": parentfield, "enabled": 1},
		fields=fields,
		order_by="idx asc",
	)
