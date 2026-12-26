"""A store that real requests can open, for the online store page tests (specs 0041 and 0042).

A request runs in its own thread on its own connection, so what a test makes is committed here and put back after.
"""

import re
from contextlib import ExitStack

import frappe
from frappe.tests import IntegrationTestCase
from frappe.tests.test_api import make_request
from frappe.utils import get_test_client

from frappe_books.store.catalogue import CACHE_KEY
from frappe_books.tests.accounting import make_account, make_item, unique_name
from frappe_books.tests.test_store_settings import make_location, ready_settings

SETTINGS = "Books Store Settings"
ROWS = ("Books Store Payment Option", "Books Store Pickup Point")
# A client without a shared cookie jar: each request sends only the session it is given.
CLIENT = get_test_client(use_cookies=False)


def fetch(path, sid=None, method="get", headers=None, host=None):
	all_headers = {"X-Frappe-Site-Name": frappe.local.site, **(headers or {})}
	if sid:
		all_headers["Cookie"] = f"sid={sid}"
	if host:
		all_headers["Host"] = host
	return make_request(target=getattr(CLIENT, method), args=(path,), kwargs={"headers": all_headers})


def without_facts(html):
	"""The page without its one block of facts for search engines, which the browser never runs (spec 0047)."""
	return re.sub(r'<script type="application/ld\+json">[^<]*</script>', "", html, count=1)


def without_cart_script(html):
	"""The page without the store's one script and its one block of facts, which holds only data (spec 0047 AC-17),
	so any other `<script` in it is a fault (spec 0042 AC-17)."""
	html = without_facts(html)
	return re.sub(r"<script>\n\(\(\) => \{\n\tconst KEY = .*?</script>", "", html, count=1, flags=re.S)


class StoreSiteTestCase(IntegrationTestCase):
	"""The flag on and an empty store, open unless a test closes it. Every change a test commits is undone."""

	def setUp(self):
		super().setUp()
		self.stack = ExitStack()
		self.addCleanup(self.stack.close)
		self.made = []
		self.addCleanup(self._put_back, self._stored(), self._published(), self._accounting())
		frappe.db.set_value(
			"Books Item",
			{"name": ["in", self._published() or [""]]},
			"show_in_store",
			0,
			update_modified=False,
		)
		self.income = self.keep(make_account("Store Page Income", root_type="Income"))
		self.expense = self.keep(make_account("Store Page Expense", root_type="Expense"))
		self.stock_account = self.keep(make_account("Store Page Stock", root_type="Liability"))
		self.save_store()

	def html(self, path="/", sid=None, status=200):
		"""The page at `path`, checked and without the cart script."""
		response = fetch(path, sid)
		self.assertEqual(response.status_code, status, path)
		self.assertEqual(response.mimetype, "text/html")
		text = response.get_data(as_text=True)
		# Frappe's Jinja prints an undefined value as its own tag instead of failing.
		self.assertNotIn("{{", text)
		return without_cart_script(text)

	def keep(self, doc):
		"""Remember a record to delete after the test."""
		self.made.append((doc.doctype, doc.name))
		return doc.name

	def save_store(self, **values):
		settings = ready_settings(**values)
		self.made += [("Books Location", row.location) for row in settings.pickup_points]
		settings.save()
		self.commit()
		return settings

	def group(self, name="Store Group"):
		return self.keep(frappe.get_doc({"doctype": "Books Item Group", "name": name}).insert())

	def item(self, name, stock=None, **values):
		"""A published item; `stock` makes it tracked with that much on the ledger."""
		if stock is not None:
			values = {"track_item": 1, "item_type": "Product", **values}
		doc = make_item(
			self.income,
			self.stock_account if stock is not None else self.expense,
			**{"name": name, "rate": 1000, "show_in_store": 1, **values},
		)
		self.keep(doc)
		if stock:
			self.move_stock(doc.name, stock)
		self.commit()
		return doc

	def move_stock(self, item, quantity):
		if not hasattr(self, "shelf"):
			self.shelf = make_location()
			self.made.append(("Books Location", self.shelf))
		entry = frappe.get_doc(
			{
				"doctype": "Books Stock Ledger Entry",
				"name": unique_name("STORE-SLE"),
				"item": item,
				"location": self.shelf,
				"quantity": quantity,
				"rate": 1,
				"date": frappe.utils.now_datetime(),
			}
		)
		entry.set_new_name() if not entry.name else None
		entry.db_insert()
		self.keep(entry)
		frappe.db.commit()

	def commit(self):
		frappe.db.commit()

	def drop_catalogue(self):
		"""As a minute passing would."""
		frappe.cache.delete(frappe.cache.make_key(CACHE_KEY))

	def _stored(self):
		singles = frappe.db.sql("select field, value from tabSingles where doctype=%s", SETTINGS)
		rows = {table: frappe.db.sql(f"select * from `tab{table}`", as_dict=True) for table in ROWS}
		return singles, rows

	def _published(self):
		return frappe.get_all("Books Item", filters={"show_in_store": 1}, pluck="name")

	def _accounting(self):
		return frappe.db.get_single_value("Books Accounting Settings", "enable_inventory")

	def never_opened(self):
		frappe.db.set_single_value(SETTINGS, {"store_enabled": 0, "store_ever_opened": 0})
		self.commit()

	def _put_back(self, stored, published, inventory):
		frappe.db.rollback()
		frappe.set_user("Administrator")
		for doctype, name in reversed(self.made):
			frappe.db.delete(doctype, {"name": name})
		singles, rows = stored
		frappe.db.delete("Singles", {"doctype": SETTINGS})
		for field, value in singles:
			frappe.db.sql(
				"insert into tabSingles (doctype, field, value) values (%s, %s, %s)", (SETTINGS, field, value)
			)
		for table, kept in rows.items():
			frappe.db.delete(table)
			for row in kept:
				frappe.get_doc({"doctype": table, **row}).db_insert()
		if published:
			frappe.db.set_value(
				"Books Item", {"name": ["in", published]}, "show_in_store", 1, update_modified=False
			)
		frappe.db.set_single_value("Books Accounting Settings", "enable_inventory", inventory)
		frappe.db.commit()
		frappe.clear_document_cache(SETTINGS, SETTINGS)
		frappe.cache.delete_value("website_404")
		self.drop_catalogue()
