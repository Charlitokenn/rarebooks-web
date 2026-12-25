"""What a cart costs: its lines, the delivery fee and the tax on both (spec 0043 AC-12).

The tax rule is `accounting/invoice.py`'s, without discounts: each rate on its own, added on top of the amount.
It is written again here because that module reads whole documents, which a guest's request must not do (AC-20);
a test keeps the two in step.
"""

from decimal import Decimal

import frappe

from frappe_books.accounting.money import as_decimal, rounded, sum_decimal
from frappe_books.store.settings import DOCTYPE, public_settings


def store_totals(priced_lines: list[dict], fulfil: dict | None, settings: dict | None = None) -> dict:
	"""The money for the lines that can be ordered, as Decimals; `lines` maps an item to its amount and tax.

	The names of the taxes and of the fee's item are for the stored order only and never reach a buyer (0044).

	`settings` is `public_settings()` when the caller has read it already.
	"""
	settings = settings or public_settings()
	currency = settings["currency"]
	lines = [line for line in priced_lines if line["orderable"]]
	is_delivery = bool(fulfil and fulfil["mode"] == "delivery")
	fee = settings["delivery_fee"] if lines and is_delivery else Decimal(0)
	fee_item = frappe.db.get_single_value(DOCTYPE, "delivery_fee_item") if fee > 0 else None
	taxes, rates = _taxes([line["item"] for line in lines] + ([fee_item] if fee_item else []))

	def tax_on(amount: Decimal, item: str | None) -> Decimal:
		return sum_decimal(rounded(amount * rate / 100, currency) for rate in rates.get(item, []))

	money = {}
	for line in lines:
		amount = rounded(line["price"] * line["qty"], currency)
		money[line["item"]] = {
			"amount": amount,
			"tax": tax_on(amount, line["item"]),
			"tax_name": taxes.get(line["item"]),
		}
	fee = rounded(max(fee, Decimal(0)), currency)
	subtotal = sum_decimal(line["amount"] for line in money.values())
	fee_tax = tax_on(fee, fee_item)
	tax = sum_decimal(line["tax"] for line in money.values()) + fee_tax
	return {
		"lines": money,
		"subtotal": subtotal,
		"delivery_fee": fee,
		"fee_item": fee_item,
		"fee_tax_name": taxes.get(fee_item),
		"fee_tax": fee_tax,
		"tax": tax,
		"total": subtotal + fee + tax,
	}


def _taxes(items: list[str]) -> tuple[dict[str, str], dict[str, list[Decimal]]]:
	"""Map each item to the name of its tax, or of its group's when it has none, and to that tax's rates."""
	if not items:
		return {}, {}
	rows = frappe.get_all(
		"Books Item",
		filters={"name": ["in", items]},
		fields=["name", "tax", "item_group.tax as group_tax"],
	)
	taxes = {row.name: tax for row in rows if (tax := row.tax or row.group_tax)}
	if not taxes:
		return {}, {}
	rates = {}
	for row in frappe.get_all(
		"Books Tax Detail",
		filters={"parent": ["in", list(set(taxes.values()))]},
		parent_doctype="Books Tax",
		fields=["parent", "rate"],
		order_by="idx",
	):
		rates.setdefault(row.parent, []).append(as_decimal(row.rate))
	return taxes, {item: rates.get(tax, []) for item, tax in taxes.items()}
