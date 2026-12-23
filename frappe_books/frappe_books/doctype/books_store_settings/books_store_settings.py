# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document

from frappe_books.permissions import check_preview_permission
from frappe_books.store import images
from frappe_books.store.settings import default_privacy_policy

HOLD_HOURS = (1, 336)
INSTRUCTIONS_LENGTH = 500
ADDRESS_LENGTH = 500
POLICY_LENGTH = 5000
# Frappe checks a Data field's length only for tables, not for a single, so these are checked here.
TEXT_LENGTHS = {"store_name": 140, "store_tagline": 140, "privacy_policy": POLICY_LENGTH}
IMAGE_FIELDS = ("logo", "banner")
# White text on the brand colour must stay readable: WCAG AA for normal text (AC-10).
MIN_CONTRAST = 4.5


class BooksStoreSettings(Document):
	"""The online store's setup (spec 0040). Only Books Manager and System Manager read or write it (AC-1)."""

	@frappe.whitelist()
	def preview(self):
		"""Fill the name, logo and privacy text for a store never saved, where they are empty (AC-11).

		Reads `prefilled` from the database, since the screen doesn't send it. The first save stores the
		values, so they never follow Print Settings or a language change again.
		"""
		check_preview_permission(self)
		if frappe.db.get_single_value(self.doctype, "prefilled"):
			return
		print_settings = frappe.db.get_singles_dict("Books Print Settings")
		if not (self.store_name or "").strip():
			self.store_name = print_settings.get("company_name")
		if not self.logo:
			# The private upload; the save makes its public copy (AC-9).
			self.logo = print_settings.get("logo")
		if not (self.privacy_policy or "").strip():
			self.privacy_policy = default_privacy_policy()

	def validate(self):
		self.prefilled = 1
		self.validate_hold_hours()
		self.validate_payment_options()
		self.validate_pickup_points()
		self.validate_brand_color()
		for fieldname, limit in TEXT_LENGTHS.items():
			check_length(self, fieldname, limit)
		if self.store_enabled:
			self.validate_turn_on()
		# Last, so a check above that refuses the save never leaves a public copy behind (AC-9).
		self.set_public_images()

	def validate_brand_color(self):
		"""Stored as lowercase `#rrggbb`, dark enough for white text on it (AC-10). Empty means the default."""
		value = (self.brand_color or "").strip()
		if not value:
			self.brand_color = None
			return
		color = normalize_color(value)
		if not color:
			frappe.throw(_("{0} must be a colour like #1f2937.").format(self.label("brand_color")))
		if contrast_with_white(color) < MIN_CONTRAST:
			frappe.throw(_("Pick a darker colour so white text on it stays readable."))
		self.brand_color = color

	def set_public_images(self):
		"""`logo` and `banner` hold a public copy's URL, made when the value changes (AC-9)."""
		before = self.get_doc_before_save()
		for fieldname in IMAGE_FIELDS:
			if before and before.get(fieldname) == self.get(fieldname):
				continue
			self.set(fieldname, images.public_url(self, self.get(fieldname)))

	def validate_hold_hours(self):
		low, high = HOLD_HOURS
		if not low <= (self.hold_hours or 0) <= high:
			frappe.throw(
				_("{0} must be a whole number from {1} to {2}.").format(self.label("hold_hours"), low, high)
			)

	def validate_payment_options(self):
		"""Each option is complete and named once; pay on delivery says how it is recorded (AC-13)."""
		check_unique_labels(self.payment_options, _("Payment option {0} is listed more than once."))
		for row in self.payment_options:
			check_length(row, "instructions", INSTRUCTIONS_LENGTH)
		if self.pay_on_delivery and not self.pay_on_delivery_method:
			frappe.throw(self.needed("pay_on_delivery_method"))

	def validate_pickup_points(self):
		"""Buyer facing names once each, and each location at most once (AC-23)."""
		check_unique_labels(self.pickup_points, _("Pickup point {0} is listed more than once."))
		inventory = inventory_on()
		locations = set()
		for row in self.pickup_points:
			check_length(row, "address", ADDRESS_LENGTH)
			if inventory and not row.location:
				frappe.throw(
					_("Pickup point {0} needs a location, so its orders know where their stock is.").format(
						row.label
					)
				)
			if row.location and row.location in locations:
				frappe.throw(_("Location {0} is used by more than one pickup point.").format(row.location))
			locations.add(row.location)

	def validate_turn_on(self):
		"""The store can't open without what a buyer needs to order (AC-3). Turning it off is always allowed."""
		for fieldname in ("store_name", "whatsapp_number"):
			if not (self.get(fieldname) or "").strip():
				frappe.throw(self.needed(fieldname))
		paid_online = any(row.enabled for row in self.payment_options)
		if not paid_online and not (self.pay_on_delivery and self.pay_on_delivery_method):
			frappe.throw(
				_("Add a payment option or turn on {0} before turning the store on.").format(
					self.label("pay_on_delivery")
				)
			)
		if not (self.offer_delivery or self.offer_pickup):
			frappe.throw(
				_("Turn on {0} or {1} before turning the store on.").format(
					self.label("offer_delivery"), self.label("offer_pickup")
				)
			)
		if self.offer_delivery and inventory_on() and not self.delivery_location:
			frappe.throw(self.needed("delivery_location"))
		if self.offer_pickup and not any(row.enabled for row in self.pickup_points):
			frappe.throw(
				_("Add an enabled pickup point, or turn off {0}.").format(self.label("offer_pickup"))
			)

	def label(self, fieldname):
		return _(self.meta.get_label(fieldname))

	def needed(self, fieldname):
		return _("{0} is needed to turn the store on.").format(self.label(fieldname))


def normalize_color(value: str) -> str | None:
	"""`#rgb` or `#rrggbb` as lowercase `#rrggbb`; None for anything else, `rgba(...)` included."""
	match = re.fullmatch(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})", value)
	if not match:
		return None
	digits = match.group(1).lower()
	if len(digits) == 3:
		digits = "".join(digit * 2 for digit in digits)
	return f"#{digits}"


def contrast_with_white(color: str) -> float:
	"""The WCAG contrast ratio of white against `#rrggbb`, from its relative luminance."""

	def channel(hex_pair: str) -> float:
		value = int(hex_pair, 16) / 255
		return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4

	red, green, blue = (channel(color[i : i + 2]) for i in (1, 3, 5))
	luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
	return 1.05 / (luminance + 0.05)


def inventory_on() -> bool:
	"""Stock is tracked, so delivery and pickup need a location to hold stock at (AC-3, AC-17)."""
	return bool(frappe.db.get_single_value("Books Accounting Settings", "enable_inventory"))


def check_unique_labels(rows, message):
	"""Labels are what buyers pick by, so two that differ only in case or outer spaces are refused."""
	seen = set()
	for row in rows:
		key = (row.label or "").strip().casefold()
		if key in seen:
			frappe.throw(message.format(row.label.strip()))
		seen.add(key)


def check_length(row, fieldname, limit):
	if len(row.get(fieldname) or "") > limit:
		label = _(row.meta.get_label(fieldname))
		frappe.throw(_("{0} can be at most {1} characters.").format(label, limit))
