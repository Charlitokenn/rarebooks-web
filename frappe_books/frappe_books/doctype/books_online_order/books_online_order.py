# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.translate import print_language

from frappe_books.series import SeriesNamingMixin
from frappe_books.store.catalogue import clear_catalogue

INVOICE = "Books Sales Invoice"
# Desk's list of linked documents would look for the virtual `sales_invoice` in the table, where it isn't. The
# invoice's own `online_order` shows the link there.
exclude_from_linked_with = True


class BooksOnlineOrder(SeriesNamingMixin, Document):
	"""What a buyer agreed to in the online store, copied so later changes to items or settings never reach it
	(spec 0044 AC-7). Only `store.checkout.place_order` makes one, and only `store.fulfilment` changes one. Nothing
	here touches the ledger or stock.
	"""

	@property
	def sales_invoice(self) -> str | None:
		"""The invoice that fulfilled this order, as a virtual field: the link is kept on the invoice (spec 0045)."""
		return self.name and frappe.db.get_value(INVOICE, {"online_order": self.name}, "name")

	def on_change(self):
		# Runs on every insert, save, `db_set` and delete, so a hold made or freed shows in the listing (AC-9).
		clear_catalogue()

	def save_version(self):
		"""Keep the history in English. Frappe stores a Select as the one who saves reads it, and the history looks
		for `Fulfilled`, not `Imekamilishwa`; it is translated when it is read (spec 0045 AC-25)."""
		with print_language("en"):
			super().save_version()

	def on_trash(self):
		if self.status == "Fulfilled":
			frappe.throw(_("A fulfilled online order can't be deleted."))
		# The cancelled invoice keeps no link, or the buyer's details could never be removed (spec 0045 AC-24).
		if invoice := self.sales_invoice:
			frappe.db.set_value(INVOICE, invoice, "online_order", None, update_modified=False)

	def as_json(self):
		"""The copy Frappe keeps in Deleted Document holds the number alone, never the buyer's details (AC-21)."""
		if self.flags.in_delete:
			return frappe.as_json({"doctype": self.doctype, "name": self.name})
		return super().as_json()
