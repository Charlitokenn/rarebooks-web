# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.model.mapper import get_mapped_doc
from frappe.utils import cint, flt
from frappe.utils.html_utils import has_html_tags

from frappe_books import notifications
from frappe_books.accounting.accounts import latest_ledger_account, validate_account
from frappe_books.permissions import check_preview_permission
from frappe_books.regional import validate_hsn_codes
from frappe_books.series import INVALID_PREFIX_CHARACTERS, ITEM_SERIES, validate_prefix
from frappe_books.settings import require_features
from frappe_books.store import catalogue, images, sharing

# Item fields the Books app offers only while their feature is on.
ITEM_FEATURES = {
	"track_item": "enable_inventory",
	"has_batch": "enable_batches",
	"has_serial_number": "enable_serial_number",
	"uom_conversions": "enable_uom_conversions",
	"item_group": "enableitem_group",
}


STORE_DESCRIPTION_LENGTH = 2000


class BooksItem(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from frappe_books.frappe_books.doctype.books_uom_conversion_item.books_uom_conversion_item import (
			BooksUomConversionItem,
		)

		barcode: DF.Data | None
		batch_series: DF.Data | None
		description: DF.Text | None
		expense_account: DF.Link
		has_batch: DF.Check
		has_serial_number: DF.Check
		hsn_code: DF.Data | None
		image: DF.AttachImage | None
		income_account: DF.Link
		item_code: DF.Data | None
		item_group: DF.Link | None
		item_type: DF.Literal["Product", "Service"]
		item_usage: DF.Literal["Purchases", "Sales", "Both"]
		rate: DF.Currency
		serial_number_series: DF.Data | None
		tax: DF.Link | None
		track_item: DF.Check
		unit: DF.Link | None
		uom_conversions: DF.Table[BooksUomConversionItem]
	# end: auto-generated types

	_DOCTYPE_NAME = "Books Item"

	def before_validate(self):
		for flag, fieldname in ITEM_SERIES.values():
			series = (self.get(fieldname) or "").strip()
			if self.get(flag) and series:
				# A dash keeps the series prefix apart from its numbers.
				self.set(fieldname, series if series.endswith("-") else f"{series}-")
		self.set_missing_values()

	def set_missing_values(self):
		self.income_account = self.income_account or _default_income_account(self.item_type)
		self.expense_account = self.expense_account or _default_expense_account(self.track_item)

	@frappe.whitelist()
	def preview(self):
		"""Fill the values a save would fill, without saving, for the form to show them."""
		check_preview_permission(self)
		# Frappe fills fetched values, like the item group's HSN code, while it checks the links.
		self.get_invalid_links()
		self.set_missing_values()

	def validate(self):
		require_features(self, ITEM_FEATURES)
		self.validate_stock_settings()
		self.validate_accounts()
		validate_hsn_codes([self])
		if self.barcode and not re.fullmatch(r"[0-9]{12}", self.barcode):
			frappe.throw(_("Barcode must contain exactly 12 digits."))
		self.validate_unit_conversions()
		self.validate_series()
		self.validate_image()
		self.validate_store_description()
		self.validate_store()
		# Last, so a check above that refuses the save never leaves a public copy behind (AC-9).
		self.set_store_image()
		sharing.keep_stored_fields(self)

	def on_update(self):
		# A new level is checked at once, so one set above current stock alerts on this save (spec 0026 AC-6).
		notifications.item_saved(self)
		before = self.get_doc_before_save()
		# An item that isn't published, before or now, is on no store page, so importing many leaves the list.
		published = cint(self.show_in_store) or (before and cint(before.show_in_store))
		if published and any(self.has_value_changed(fieldname) for fieldname in catalogue.ITEM_FIELDS):
			catalogue.clear_catalogue()
		sharing.queue_for(self)

	def after_rename(self, old, new, merge=False):
		catalogue.clear_catalogue()

	def after_delete(self):
		catalogue.clear_catalogue()

	def validate_stock_settings(self):
		if self.track_item and self.item_type != "Product":
			frappe.throw(_("Only products can track inventory."))
		if self.has_serial_number and not self.track_item:
			frappe.throw(_("Only items that track inventory can have serial numbers."))
		if self.has_batch and not self.track_item:
			frappe.throw(_("Only items that track inventory can have batches."))

	def validate_unit_conversions(self):
		units = [row.uom for row in self.uom_conversions]
		if len(units) != len(set(units)):
			frappe.throw(_("Each unit can have only one conversion factor."))
		if any(flt(row.conversion_factor) <= 0 for row in self.uom_conversions):
			frappe.throw(_("Conversion factors must be greater than zero."))

	def validate_series(self):
		for flag, fieldname in ITEM_SERIES.values():
			if self.get(flag) and self.get(fieldname):
				message = _("{0} cannot contain the following characters: {1}")
				label = _(self.meta.get_label(fieldname))
				validate_prefix(self.get(fieldname), message.format(label, INVALID_PREFIX_CHARACTERS))

	def validate_image(self):
		"""A private image must be one this user may read, or a Manager publishing the item later would make
		someone else's picture public (spec 0040 AC-9)."""
		before = self.get_doc_before_save()
		if self.image and (not before or before.image != self.image):
			frappe.new_doc("File", file_url=self.image).validate_private_file_access()

	def validate_store_description(self):
		"""Checked only when it changed, so a Books User, who can't see the field, is never stopped by an older
		text that is too long (spec 0042 AC-4)."""
		if not self.has_value_changed("store_description"):
			return
		if len(self.store_description or "") > STORE_DESCRIPTION_LENGTH:
			frappe.throw(
				_("Store description can't be longer than {0} characters.").format(STORE_DESCRIPTION_LENGTH)
			)
		# Frappe cleans a value with a tag in it after this check: unknown tags vanish and & becomes &amp;, which
		# buyers would read. `ignore_xss_filter` is no way out, Desk's report view shows Small Text unescaped.
		if has_html_tags(self.store_description or ""):
			frappe.throw(_("Store description can't contain HTML tags. Remove any text in angle brackets."))

	def validate_store(self):
		"""Only items the store can sell are published (spec 0040 AC-7).

		This runs after Frappe resets a permission level 1 value the user may not write, so an item that
		stops selling is taken off the store even when a Books User saves it (AC-6).
		"""
		# Sent as text by an API caller, "0" would read as published.
		self.show_in_store = cint(self.show_in_store)
		if not self.show_in_store:
			return
		refusal = store_refusal(self)
		if not refusal:
			return
		before = self.get_doc_before_save()
		if before and before.show_in_store:
			self.show_in_store = 0
			frappe.msgprint(
				_("{0} was taken off the online store because it is no longer sold.").format(self.name),
				indicator="orange",
			)
		else:
			frappe.throw(refusal)

	def set_store_image(self):
		"""Keep `store_image` a public copy of `image` while the item is published (spec 0040 AC-9).

		It is set only here: a value the client sends is replaced by the stored one. A new image clears the
		old copy even on an unpublished item, so a later publish never shows the old picture. A copy the shop
		deleted comes back only with a new image or a new publish, never on an unrelated save.
		"""
		before = self.get_doc_before_save()
		self.store_image = before.store_image if before else None
		new_image = not before or before.image != self.image
		if new_image:
			self.store_image = None
		wanted = new_image or not before.show_in_store
		if self.show_in_store and self.image and not self.store_image and wanted:
			self.store_image = images.public_url(self, self.image)

	def validate_accounts(self):
		"""A tracked item is bought into stock received but not billed, a liability."""
		validate_account(self, "income_account", root_types=("Income",))
		validate_account(self, "expense_account", root_types=("Liability" if self.track_item else "Expense",))


def store_refusal(item) -> str | None:
	"""Why `item` can't be shown on the online store, or None when it can (spec 0040 AC-7)."""
	if item.item_usage not in ("Sales", "Both"):
		return _("Only items that are sold can be shown on the online store.")
	if item.has_batch or item.has_serial_number:
		return _("Items with batches or serial numbers can't be shown on the online store yet.")
	return None


def _default_income_account(item_type):
	"""Products sell into Sales and services into Service, when the chart has them."""
	account = "Sales" if item_type == "Product" else "Service"
	return account if frappe.db.exists("Books Account", account) else None


def _default_expense_account(track_item):
	"""Tracked items are bought into stock received but not billed, others into cost of goods sold."""
	if track_item:
		return frappe.db.get_single_value("Books Inventory Settings", "stock_received_but_not_billed")
	return latest_ledger_account("Cost of Goods Sold")


@frappe.whitelist()
def make_sales_invoice(source_name: str):
	return _map_invoice(source_name, "Books Sales Invoice")


@frappe.whitelist()
def make_purchase_invoice(source_name: str):
	return _map_invoice(source_name, "Books Purchase Invoice")


def _map_invoice(item, invoice_doctype):
	"""Return an unsaved invoice for one of the item, priced as a save would price it."""
	return get_mapped_doc(
		"Books Item", item, {"Books Item": {"doctype": invoice_doctype}}, postprocess=_bill_item
	)


def _bill_item(item, invoice):
	invoice.append("items", {"item": item.name, "quantity": 1})
	invoice.fill_mapped_values()
