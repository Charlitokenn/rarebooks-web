import frappe

from frappe_books.subscription.api import PLANS_CACHE_KEY
from frappe_books.subscription.state import move_provider


def execute():
	"""Spec 0053 AC-18: Tanzanian sites pay by Lipa Namba now, at new prices, so nothing old may show."""
	move_provider("ClickPesa", "Lipa Namba")
	frappe.cache.delete_value(PLANS_CACHE_KEY)
