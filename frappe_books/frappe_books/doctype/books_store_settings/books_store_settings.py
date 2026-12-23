# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

HOLD_HOURS = (1, 336)
INSTRUCTIONS_LENGTH = 500
ADDRESS_LENGTH = 500


class BooksStoreSettings(Document):
	"""The online store's setup (spec 0040). Only Books Manager and System Manager read or write it (AC-1)."""

	def validate(self):
		self.prefilled = 1
		self.validate_hold_hours()
		self.validate_payment_options()
		self.validate_pickup_points()
		if self.store_enabled:
			self.validate_turn_on()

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
