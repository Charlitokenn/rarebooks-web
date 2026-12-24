"""For the online store page browser tests (spec 0041): `bench execute` these to open, close or put away a store."""

import io

import frappe
from frappe.installer import update_site_config
from PIL import Image

from frappe_books.tests.accounting import make_account, make_item
from frappe_books.tests.test_store_settings import ready_settings

SETTINGS = "Books Store Settings"
GROUP = "Browser Store Tools"
LONG_NAME = "Spirit level 60 cm with magnetic base, three vials and a verylongunbrokenmodelnumberABC123456789"


def open_store():
	"""A store with a picture, a long name, an item with no price and more than one page in its group."""
	update_site_config("books_store_preview", 1)
	if not frappe.db.exists("Books Item Group", GROUP):
		frappe.get_doc({"doctype": "Books Item Group", "name": GROUP}).insert()
		_make_items()
	else:
		frappe.db.set_value("Books Item", {"item_group": GROUP}, "show_in_store", 1)
	ready_settings(
		store_name="Kilima Hardware",
		store_tagline="Tools, paint and building supplies",
		brand_color="#8a3a12",
		phone="+255 712 345 678",
		email="shop@example.com",
		return_policy="Bring it back within 7 days.",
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
	frappe.db.set_value("Books Item", {"item_group": GROUP}, "show_in_store", 0)
	frappe.db.set_single_value(SETTINGS, "store_ever_opened", 0)
	frappe.clear_cache()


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
