"""The items the online store lists, with their price and sold out state (spec 0041 AC-6 to AC-10, AC-19).

Read without a permission check, for guests, so the fields named here are the security boundary (AC-20). The
list is built once and kept for a minute, since an ad can bring many buyers at the same moment.
"""

import json
import time
from decimal import Decimal

import frappe
import redis

from frappe_books.accounting.money import as_decimal
from frappe_books.store.settings import store_prices

CACHE_KEY = "books_store:catalogue"
VERSION_KEY = "books_store:catalogue_version"
LOCK_KEY = "books_store:catalogue_lock"
CACHE_SECONDS = 60
# Longer than a build takes; a worker that dies while it builds holds the others up no longer than this.
LOCK_SECONDS = 10
WAIT_SECONDS = 2
POLL_SECONDS = 0.05

# What a published item must also be, checked again on read so a direct database write shows nothing (AC-6).
LISTED = {
	"show_in_store": 1,
	"item_usage": ["in", ["Sales", "Both"]],
	"has_batch": 0,
	"has_serial_number": 0,
}
# A change to one of these on an item changes what the store lists (AC-19).
ITEM_FIELDS = (
	"show_in_store",
	"item_group",
	"rate",
	"unit",
	"store_image",
	"track_item",
	"item_usage",
	"has_batch",
	"has_serial_number",
)


def get_catalogue() -> list[dict]:
	"""Every listed item in store order (AC-10), at most a minute old.

	One request rebuilds an expired list; the others wait for it, then build their own without storing it.
	"""
	rows = _cached()
	if rows is not None:
		return rows
	try:
		owner = frappe.generate_hash().encode()
		if frappe.cache.set(_key(LOCK_KEY), owner, nx=True, ex=LOCK_SECONDS):
			try:
				return _build_and_store()
			finally:
				# After a build longer than the lock lasts, the lock may be another request's by now.
				if frappe.cache.get(_key(LOCK_KEY)) == owner:
					frappe.cache.delete(_key(LOCK_KEY))
		waited_until = time.monotonic() + WAIT_SECONDS
		building = True
		while building and time.monotonic() < waited_until:
			time.sleep(POLL_SECONDS)
			# Read before the list, which is stored before the lock goes. A rebuild that ends with nothing
			# stored leaves nothing to wait for.
			building = frappe.cache.get(_key(LOCK_KEY)) is not None
			rows = _cached()
			if rows is not None:
				return rows
	except redis.exceptions.RedisError:
		pass  # The store works without Redis, only slower.
	return build_catalogue()


def clear_catalogue() -> None:
	"""Drop the cached list once this transaction commits, so no rebuild reads the old values (AC-19)."""
	frappe.db.after_commit.add(_clear)


def build_catalogue() -> list[dict]:
	items = frappe.get_all(
		"Books Item",
		filters=LISTED,
		fields=["name", "item_group", "unit", "store_image", "track_item"],
	)
	prices = store_prices([item.name for item in items])
	tracked = [item.name for item in items if item.track_item] if inventory_on() else []
	available = available_quantities(tracked)
	sold_out = {name for name in tracked if available.get(name, Decimal(0)) <= 0}
	rows = [
		{
			"name": item.name,
			"item_group": item.item_group or None,
			"unit": item.unit or None,
			"store_image": item.store_image or None,
			"track_item": bool(item.track_item),
			"price": prices.get(item.name, Decimal(0)),
			"sold_out": item.name in sold_out,
		}
		for item in items
	]
	# One order for every page: what can be bought first, then by name (AC-10).
	return sorted(rows, key=lambda row: (row["sold_out"], row["name"].casefold(), row["name"]))


def available_quantities(items: list[str], location: str | None = None) -> dict[str, Decimal]:
	"""Map each item to its stock over every location, or at one; an item with no stock entry is left out.

	The only place the store works out what can be sold, so spec 0044 takes held orders off here.
	"""
	if not items:
		return {}
	filters = {"item": ["in", items]}
	if location:
		filters["location"] = location
	rows = frappe.get_all(
		"Books Stock Ledger Entry",
		filters=filters,
		fields=["item", {"SUM": "quantity", "as": "quantity"}],
		group_by="item",
		order_by="item",
	)
	return {row.item: as_decimal(row.quantity) for row in rows}


def inventory_on() -> bool:
	return bool(frappe.db.get_single_value("Books Accounting Settings", "enable_inventory"))


def _build_and_store() -> list[dict]:
	version = frappe.cache.get(_key(VERSION_KEY))
	# The request's first read fixed what it sees of the database, so a change saved between that and the
	# version would be missed and the old list kept. Start again from now; a store page writes nothing to lose.
	if not frappe.db.transaction_writes:
		frappe.db.rollback()
	rows = build_catalogue()
	# A change saved while this was reading cleared the list already, so what was read may be old.
	if frappe.cache.get(_key(VERSION_KEY)) == version:
		stored = json.dumps([{**row, "price": str(row["price"])} for row in rows])
		frappe.cache.set(_key(CACHE_KEY), stored, ex=CACHE_SECONDS)
	return rows


def _cached() -> list[dict] | None:
	# Redis itself, not Frappe's per request copy, or a request waiting for another's list never sees it.
	try:
		stored = frappe.cache.get(_key(CACHE_KEY))
	except redis.exceptions.RedisError:
		return None
	if stored is None:
		return None
	return [{**row, "price": Decimal(row["price"])} for row in json.loads(stored)]


def _clear() -> None:
	try:
		frappe.cache.incr(_key(VERSION_KEY))
		frappe.cache.delete(_key(CACHE_KEY))
	except redis.exceptions.RedisError:
		pass  # The saved change stands; the list expires within a minute.


def _key(key: str) -> bytes:
	return frappe.cache.make_key(key)
