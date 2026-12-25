"""For the online store page browser tests (specs 0041 to 0044): `bench execute` these to open, close or put away a store."""

import io

import frappe
from frappe.installer import update_site_config
from frappe.utils import cint
from PIL import Image

from frappe_books.tests.accounting import make_account, make_item, make_tax
from frappe_books.tests.test_store_settings import ready_settings

SETTINGS = "Books Store Settings"
ACCOUNTING = "Books Accounting Settings"
GROUP = "Browser Store Tools"
ITEM_GROUP = "Browser Store Workshop"
LOW_ITEM = "Workshop clamp"
FEE_ITEM = "Browser store delivery"
TAXED_ITEM = "Workshop bench vice"
# Where the two pickup points keep their stock; all of `LOW_ITEM` is at the first.
SHELVES = ("Browser town shelf", "Browser harbour shelf")
KEPT_INVENTORY = "books_store_test_inventory"
LONG_NAME = "Spirit level 60 cm with magnetic base, three vials and a verylongunbrokenmodelnumberABC123456789"


ORDER = "Books Online Order"


def open_store():
	"""A store with a picture, a long name, an item with no price and more than one page in its group."""
	update_site_config("books_store_preview", 1)
	remove_orders()
	if not frappe.db.exists("Books Item Group", GROUP):
		frappe.get_doc({"doctype": "Books Item Group", "name": GROUP}).insert()
		_make_items()
	else:
		frappe.db.set_value("Books Item", {"item_group": GROUP}, "show_in_store", 1)
	_open_item_pages()
	ready_settings(
		store_name="Kilima Hardware",
		store_tagline="Tools, paint and building supplies",
		brand_color="#8a3a12",
		phone="+255 712 345 678",
		email="shop@example.com",
		return_policy="Bring it back within 7 days.",
		offer_delivery=1,
		delivery_fee=5000,
		delivery_fee_item=FEE_ITEM,
		delivery_location=SHELVES[0],
		pay_on_delivery=1,
		pay_on_delivery_method="Cash",
		pickup_points=[
			{"label": "Town shop", "address": "Mkwepu Street", "location": SHELVES[0]},
			{
				"label": "Harbour shop",
				"address": "Sokoine Drive",
				"opening_hours": "Monday to Friday, 9 to 5",
				"location": SHELVES[1],
			},
		],
	).save()
	frappe.clear_cache()


def close_store():
	settings = frappe.get_doc(SETTINGS)
	settings.store_enabled = 0
	settings.save()


def put_store_away():
	"""The store off, its items unpublished and never opened, so `/` is Frappe's again.

	The bench flag stays, since the Online Store screen's browser tests need it too.
	"""
	close_store()
	remove_orders()
	frappe.db.set_value("Books Item", {"item_group": ["in", [GROUP, ITEM_GROUP]]}, "show_in_store", 0)
	frappe.db.set_single_value(SETTINGS, "store_ever_opened", 0)
	_put_item_pages_away()
	frappe.clear_cache()


def remove_orders():
	"""The orders for these tests' items, the customers they made, and the count of tries so far."""
	items = frappe.get_all("Books Item", {"item_group": ["in", [GROUP, ITEM_GROUP]]}, pluck="name")
	rows = frappe.get_all(
		f"{ORDER} Item", {"item": ["in", items or [""]]}, pluck="parent", parent_doctype=ORDER
	)
	for order in frappe.get_all(ORDER, {"name": ["in", rows or [""]]}, ["name", "party", "date"]):
		# An order is dated just before its new customer, so an older customer was there already.
		frappe.db.delete("Books Party", {"name": order.party, "creation": [">=", order.date]})
		frappe.db.delete(f"{ORDER} Item", {"parent": order.name})
		frappe.db.delete("Version", {"ref_doctype": ORDER, "docname": order.name})
		frappe.db.delete(ORDER, {"name": order.name})
	frappe.cache.delete_keys("rl:frappe_books.store.checkout.")


def _open_item_pages():
	"""The items of the item page tests, whose names no search in the other tests finds."""
	if frappe.db.get_default(KEPT_INVENTORY) is None:
		frappe.db.set_default(
			KEPT_INVENTORY, cint(frappe.db.get_single_value(ACCOUNTING, "enable_inventory"))
		)
	frappe.db.set_single_value(ACCOUNTING, "enable_inventory", 1)
	if frappe.db.exists("Books Item Group", ITEM_GROUP):
		frappe.db.set_value("Books Item", {"item_group": ITEM_GROUP}, "show_in_store", 1)
	else:
		_make_workshop_items()
	# Apart from the items, since a site may have those from before the cart's tests.
	if not frappe.db.exists("Books Item", FEE_ITEM):
		_make_fee_item()
	for shelf in SHELVES:
		if not frappe.db.exists("Books Location", shelf):
			frappe.get_doc({"doctype": "Books Location", "name": shelf}).insert()
	if not frappe.db.exists("Books Stock Ledger Entry", {"item": LOW_ITEM}):
		frappe.get_doc(
			{
				"doctype": "Books Stock Ledger Entry",
				"name": f"{LOW_ITEM} stock",
				"item": LOW_ITEM,
				"location": SHELVES[0],
				"quantity": 3,
				"rate": 1,
				"date": frappe.utils.now_datetime(),
			}
		).db_insert()


def _put_item_pages_away():
	"""No stock and the inventory switch as it was, since the other browser tests share the site."""
	frappe.db.delete("Books Stock Ledger Entry", {"item": LOW_ITEM})
	kept = frappe.db.get_default(KEPT_INVENTORY)
	if kept is not None:
		frappe.db.set_single_value(ACCOUNTING, "enable_inventory", cint(kept))
		frappe.db.set_default(KEPT_INVENTORY, None)


def _make_fee_item():
	income = make_account("Browser Delivery Income", root_type="Income").name
	expense = make_account("Browser Delivery Expense", root_type="Expense").name
	vat = make_account("Browser Workshop VAT", root_type="Liability", account_type="Tax").name
	tax = make_tax(vat, 18).name
	make_item(income, expense, name=FEE_ITEM, rate=5000, item_type="Service", tax=tax)
	frappe.db.set_value("Books Item", TAXED_ITEM, "tax", tax)


def _make_workshop_items():
	frappe.get_doc({"doctype": "Books Item Group", "name": ITEM_GROUP}).insert()
	income = make_account("Browser Workshop Income", root_type="Income").name
	expense = make_account("Browser Workshop Expense", root_type="Expense").name
	stock_account = make_account("Browser Workshop Stock", root_type="Liability").name
	shared = {"item_group": ITEM_GROUP, "show_in_store": 1}
	make_item(
		income,
		expense,
		name=TAXED_ITEM,
		rate=85000,
		store_description="Cast iron jaws, 100 mm wide.\nBolts to any bench.",
		**shared,
	)
	make_item(income, expense, name="Workshop custom order", rate=0, **shared)
	for name in (LOW_ITEM, "Workshop anvil"):
		make_item(income, stock_account, name=name, rate=22000, track_item=1, item_type="Product", **shared)


def _make_items():
	income = make_account("Browser Store Income", root_type="Income").name
	expense = make_account("Browser Store Expense", root_type="Expense").name
	names = {LONG_NAME: 34500, "Browser cold chisel": 0, "Browser claw hammer": 18500}
	names |= {f"Browser drill bit {number} mm": 1500 for number in range(1, 26)}
	for name, rate in names.items():
		make_item(income, expense, name=name, rate=rate, item_group=GROUP, show_in_store=1)
	picture = io.BytesIO()
	Image.new("RGB", (600, 600), "#3f4753").save(picture, "PNG")
	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": "browser-hammer.png",
			"content": picture.getvalue(),
			"is_private": 0,
		}
	).insert()
	frappe.db.set_value("Books Item", "Browser claw hammer", "store_image", file.file_url)
