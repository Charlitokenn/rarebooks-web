"""For the online store page browser tests (specs 0041 to 0044): `bench execute` these to open, close or put away a store."""

import io
import random
from unittest.mock import patch

import frappe
from frappe.utils import cint
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from frappe_books.inventory.valuation import insert_entry
from frappe_books.store import images, sharing
from frappe_books.store.catalogue import clear_catalogue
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
# The speed test's own groups and their items (spec 0048 AC-18).
SPEED_GROUPS = {"Browser Speed Fabrics": 25, "Browser Speed Kitchen": 9, "Browser Speed Garden": 9}
SPEED_FILES = "browser-speed-"


def open_store():
	"""A store with a picture, a long name, an item with no price and more than one page in its group."""
	remove_orders()
	# Off on a new site, where an item can't be put in a group.
	frappe.db.set_single_value(ACCOUNTING, "enableitem_group", 1)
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


def set_pixels(tiktok=None, meta=None, usd_rate=0):
	"""The ad pixels of the store (spec 0046); none without arguments."""
	settings = frappe.get_doc(SETTINGS)
	settings.update({"tiktok_pixel_id": tiktok, "meta_pixel_id": meta, "usd_rate": usd_rate})
	settings.save()


def put_store_away():
	"""The store off, its items unpublished and never opened, so `/` is Frappe's again."""
	close_store()
	set_pixels()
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
		_remove_sale(order.name)
		# An order is dated just before its new customer, so an older customer was there already.
		frappe.db.delete("Books Party", {"name": order.party, "creation": [">=", order.date]})
		frappe.db.delete(f"{ORDER} Item", {"parent": order.name})
		frappe.db.delete("Version", {"ref_doctype": ORDER, "docname": order.name})
		frappe.db.delete(ORDER, {"name": order.name})
	frappe.cache.delete_keys("rl:frappe_books.store.checkout.")


def _remove_sale(order):
	"""What fulfilling the order posted, so its stock is back for the next test."""
	for invoice in frappe.get_all("Books Sales Invoice", {"online_order": order}, pluck="name"):
		posted = {"Books Sales Invoice": [invoice]}
		posted["Books Shipment"] = frappe.get_all("Books Shipment", {"back_reference": invoice}, pluck="name")
		posted["Books Payment"] = frappe.get_all(
			"Books Payment For",
			{"reference_type": "Books Sales Invoice", "reference_name": invoice},
			pluck="parent",
			parent_doctype="Books Payment",
		)
		for doctype, names in posted.items():
			names = names or [""]
			frappe.db.delete("Books Ledger Entry", {"voucher_type": doctype, "voucher_no": ["in", names]})
			frappe.db.delete(
				"Books Stock Ledger Entry", {"reference_type": doctype, "reference_name": ["in", names]}
			)
			for table in frappe.get_meta(doctype).get_table_fields():
				frappe.db.delete(table.options, {"parenttype": doctype, "parent": ["in", names]})
			frappe.db.delete(doctype, {"name": ["in", names]})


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
		# With its value, so an order for it can be fulfilled.
		insert_entry(
			{
				"item": LOW_ITEM,
				"location": SHELVES[0],
				"quantity": 3,
				"rate": 1,
				"date": frappe.utils.now_datetime(),
			}
		)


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


def make_orders():
	"""One order in each state for the Online Orders browser tests (spec 0045), by the state's name. The store must be open."""
	from frappe_books.store.checkout import place_order, review

	remove_orders()
	_commit_orders()
	pickup = frappe.db.get_value("Books Store Pickup Point", {"label": "Town shop"}, "name")
	prepaid = frappe.db.get_value("Books Store Payment Option", {"parent": SETTINGS}, "name")
	delivery = {"v": 1, "mode": "delivery", "point": None}
	paid = {"is_paid": 1, "paid_on": frappe.utils.nowdate(), "paid_method": "Cash"}
	names = {}
	for number, (state, item, fulfil, payment, values) in enumerate(
		(
			("cancelled_paid", LOW_ITEM, delivery, None, {**paid, "status": "Cancelled"}),
			("cancelled", LOW_ITEM, delivery, None, {"status": "Cancelled", "cancel_reason": "Fake order"}),
			("fulfilled", TAXED_ITEM, delivery, None, {"status": "Fulfilled"}),
			(
				"expired",
				TAXED_ITEM,
				delivery,
				None,
				{"status": "Expired", "hold_until": "2026-01-01 10:00:00"},
			),
			("ended", TAXED_ITEM, delivery, None, {"hold_until": "2026-01-01 10:00:00"}),
			("paid", TAXED_ITEM, delivery, None, paid),
			("on_pickup", TAXED_ITEM, {"v": 1, "mode": "pickup", "point": pickup}, "on_delivery", {}),
			("on_delivery", LOW_ITEM, delivery, "on_delivery", {}),
			("waiting", TAXED_ITEM, delivery, None, {}),
		)
	):
		lines = [{"item": item, "qty": 1}]
		reviewed = review(lines, fulfil)
		answer = place_order(
			lines=lines,
			fulfil=fulfil,
			buyer={
				"name": f"Buyer {number + 1} Mushi",
				"phone": f"+255 713 3333{number + 10}",
				"second_phone": "",
				"area": "Moshi, Kiboriloni",
				"directions": "Blue gate by the church",
				"note": "",
			},
			payment=payment or prepaid,
			agreed=reviewed["agreed"],
			request_key=frappe.generate_hash(length=32),
			website="",
		)
		if answer["state"] != "placed":
			frappe.throw(str(answer))
		names[state] = answer["number"]
		if values:
			frappe.db.set_value(ORDER, answer["number"], values, update_modified=False)
		_commit_orders()
	return names


def _commit_orders():
	"""Placing an order starts its own transaction, which would undo these changes, and they skip the controller
	that clears the store's cached stock."""
	clear_catalogue()
	frappe.db.commit()  # nosemgrep


def order_values(name):
	"""What a browser test checks about an order after working it."""
	return frappe.db.get_value(
		ORDER,
		name,
		["status", "is_paid", "cancel_reason", "cancel_note", "party", "hold_until"],
		as_dict=True,
	)


def open_photo_store():
	"""The open store with a detailed photo of its own on every item, a logo and a banner, and the small copies
	made (spec 0048 AC-18). `put_photo_store_away` goes before `put_store_away`."""
	open_store()
	# Only the photos, so the first cards of the home page are the ones measured.
	frappe.db.set_value("Books Item", {"item_group": ["in", [GROUP, ITEM_GROUP]]}, "show_in_store", 0)
	income = make_account("Browser Speed Income", root_type="Income").name
	expense = make_account("Browser Speed Expense", root_type="Expense").name
	names = []
	for group, count in SPEED_GROUPS.items():
		if not frappe.db.exists("Books Item Group", group):
			frappe.get_doc({"doctype": "Books Item Group", "name": group}).insert()
		for number in range(1, count + 1):
			name = f"{group.removeprefix('Browser ')} {number}"
			if not frappe.db.exists("Books Item", name):
				make_item(income, expense, name=name, rate=1000 * number, item_group=group)
			doc = frappe.get_doc("Books Item", name)
			doc.update({"image": _photo_file(len(names), (1600, 1200)), "show_in_store": 1})
			doc.save()
			names.append(name)
	settings = frappe.get_doc(SETTINGS)
	settings.logo = _photo_file(1000, (800, 800))
	settings.banner = _photo_file(1001, (2400, 1000))
	settings.save()
	frappe.db.commit()  # nosemgrep
	# There may be no queue worker, so the job runs here.
	sharing.update_share_images(names, settings=True)
	frappe.clear_cache()
	copies = frappe.get_all("Books Item", {"name": ["in", names]}, pluck="store_image_small")
	return {
		"card_bytes": sum(len(images.read_public(url)) for url in copies) / len(copies),
		"copies": len(set(copies)),
	}


def put_photo_store_away():
	"""The speed test's items, groups and every file made for them."""
	groups = list(SPEED_GROUPS)
	names = frappe.get_all("Books Item", {"item_group": ["in", groups]}, pluck="name")
	settings = frappe.get_doc(SETTINGS)
	settings.update({"logo": None, "banner": None})
	settings.save()
	frappe.db.commit()  # nosemgrep
	sharing.update_share_images([], settings=True)
	attached = {"attached_to_doctype": "Books Item", "attached_to_name": ["in", names or [""]]}
	files = frappe.get_all("File", attached, pluck="name")
	files += frappe.get_all("File", {"file_name": ["like", f"{SPEED_FILES}%"]}, pluck="name")
	# As in Frappe's own tests, each delete tidies its links now, or with no queue worker 179 jobs would pile up.
	with patch.object(frappe, "in_test", True):
		for file in files:
			# A deleted store picture takes its copies' rows with it.
			if frappe.db.exists("File", file):
				frappe.delete_doc("File", file, force=True)
		for name in names:
			frappe.delete_doc("Books Item", name, force=True)
		for group in groups:
			if frappe.db.exists("Books Item Group", group):
				frappe.delete_doc("Books Item Group", group, force=True)


def _photo_file(seed, size):
	return (
		frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"{SPEED_FILES}{seed}.jpg",
				"content": detailed_photo(seed, size),
				"is_private": 1,
			}
		)
		.insert()
		.file_url
	)


def detailed_photo(seed, size):
	"""A JPEG as hard to make small as a real photo: soft light, sharp shapes and grain, the same for a seed."""
	rng = random.Random(seed)
	width, height = size
	light = Image.frombytes("RGB", (4, 3), rng.randbytes(36)).resize(size, Image.Resampling.BICUBIC)
	draw = ImageDraw.Draw(light)
	for _ in range(45):
		x, y, side = rng.randrange(width), rng.randrange(height), rng.randrange(width // 40, width // 7)
		box = (x, y, x + side, y + rng.randrange(side // 2, side))
		shape = draw.ellipse if rng.random() < 0.5 else draw.rectangle
		shape(box, fill=tuple(rng.randbytes(3)), outline=tuple(rng.randbytes(3)), width=3)
	part = (width // 6, height // 6)
	grain = Image.frombytes("L", part, rng.randbytes(part[0] * part[1])).resize(size)
	grain = grain.filter(ImageFilter.GaussianBlur(1)).point(lambda value: value // 8)
	photo = ImageChops.add(light, Image.merge("RGB", (grain,) * 3), offset=-16)
	output = io.BytesIO()
	photo.save(output, "JPEG", quality=92)
	return output.getvalue()
