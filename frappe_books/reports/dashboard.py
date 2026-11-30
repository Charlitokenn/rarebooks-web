from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import add_days, add_months, get_first_day, getdate, month_diff

from frappe_books.accounting.accounts import DASHBOARD_ROOT_TYPES
from frappe_books.accounting.locations import check_sees_every_location, location_conditions
from frappe_books.accounting.money import as_decimal, rounded, sum_decimal
from frappe_books.reports.filters import datetime_conditions
from frappe_books.reports.periods import get_fiscal_year

LEDGER = "Books Ledger Entry"
SETTINGS = "Books Accounting Settings"
INVOICE_DOCTYPES = ("Books Sales Invoice", "Books Purchase Invoice")
PERIOD_MONTHS = {"This Year": 12, "This Quarter": 3, "This Month": 1}
MONTH_FIELDS = [{"YEAR": "posting_date", "as": "year"}, {"MONTH": "posting_date", "as": "month"}]
DEBIT_MINUS_CREDIT = {"SUB": [{"SUM": "debit"}, {"SUM": "credit"}], "as": "balance"}
CREDIT_MINUS_DEBIT = {"SUB": [{"SUM": "credit"}, {"SUM": "debit"}], "as": "balance"}
CASH_ACCOUNTS = {"account.account_type": ["in", ["Cash", "Bank"]]}
SALES_INVOICE = "Books Sales Invoice"
# The database table name (with the `tab` prefix), not a DocType name: get_list needs it to qualify child fields.
SALES_ITEM = "tabBooks Sales Invoice Item"
TOP_COUNT = 5


def get_period_dates(period: str) -> tuple:
	"""Return the first and last day of a dashboard period, which ends today."""
	today = getdate()
	if period == "YTD":
		return get_fiscal_year(today)[0], today
	if period not in PERIOD_MONTHS:
		frappe.throw(_("Unknown dashboard period: {0}").format(period))
	return get_first_day(add_months(today, 1 - PERIOD_MONTHS[period])), today


@frappe.whitelist()
def get_cashflow(period: str, location: str | None = None) -> dict:
	"""Return the cash and bank inflow and outflow of each month, and whether the period has any.

	`location` is the dashboard's location pick (spec 0029 AC-14): empty for all locations, `__none__` for
	entries with no location. It is ignored while tracking is off.
	"""
	from_date, to_date = get_period_dates(period)
	fields = [*MONTH_FIELDS, {"SUM": "debit", "as": "inflow"}, {"SUM": "credit", "as": "outflow"}]
	totals = _monthly_totals(from_date, to_date, _at(CASH_ACCOUNTS, location), fields)
	months = [
		{
			"yearmonth": month,
			"inflow": rounded(totals[month].inflow if month in totals else 0),
			"outflow": rounded(totals[month].outflow if month in totals else 0),
		}
		for month in _months(from_date, to_date)
	]
	return {"months": months, "has_data": bool(totals)}


@frappe.whitelist()
def get_profit_and_loss(period: str, location: str | None = None) -> dict:
	"""Return the profit of each month: its income less its expenses, at the picked location (AC-14)."""
	from_date, to_date = get_period_dates(period)
	income = _monthly_totals(
		from_date,
		to_date,
		_at({"account.root_type": "Income"}, location),
		[*MONTH_FIELDS, CREDIT_MINUS_DEBIT],
	)
	expense = _monthly_totals(
		from_date,
		to_date,
		_at({"account.root_type": "Expense"}, location),
		[*MONTH_FIELDS, DEBIT_MINUS_CREDIT],
	)
	months = [
		{"yearmonth": month, "balance": _balance(income, month) - _balance(expense, month)}
		for month in _months(from_date, to_date)
	]
	return {"months": months, "has_data": bool(income or expense)}


@frappe.whitelist()
def get_top_expenses(period: str, location: str | None = None) -> list[dict]:
	"""Return the five expense accounts with the most spent in the period, and the rest as Others (AC-14)."""
	from_date, to_date = get_period_dates(period)
	rows = frappe.get_list(
		LEDGER,
		filters=_ledger_filters(from_date, to_date, _at({"account.root_type": "Expense"}, location)),
		fields=["account", DEBIT_MINUS_CREDIT],
		group_by="account",
		order_by="account",
	)
	# The query engine wraps an ORDER BY on this expression alias in MAX() on Postgres.
	spent = sorted((row for row in rows if row.balance > 0), key=lambda row: row.balance, reverse=True)
	expenses = [{"account": row.account, "total": rounded(row.balance)} for row in spent[:5]]
	if others := spent[5:]:
		expenses.append({"account": _("Others"), "total": rounded(sum(row.balance for row in others))})
	return expenses


@frappe.whitelist()
def get_best_sellers(period: str, location: str | None = None) -> dict:
	"""Return the five items with the most sales in the period, and the total sales of every item.

	The location is the invoice's (spec 0029 AC-14).
	"""
	frappe.has_permission(SALES_INVOICE, "read", throw=True)
	from_date, to_date = get_period_dates(period)
	sales = _item_sales(from_date, to_date, location_conditions(location))
	amounts = {item: rounded(amount) for item, amount in sales.items()}
	sold = sorted(
		((item, amount) for item, amount in amounts.items() if amount > 0),
		key=lambda sale: (-sale[1], sale[0]),
	)
	items = [{"item": item, "amount": amount} for item, amount in sold[:TOP_COUNT]]
	return {"items": items, "total": rounded(sum_decimal(amount for _item, amount in sold))}


@frappe.whitelist()
def get_cash_balances() -> dict:
	"""Return the balance as of today of each account the dashboard lists, and their total."""
	frappe.has_permission(LEDGER, "read", throw=True)
	# Balances are for the whole site, whatever the picker says (spec 0029 AC-14, AC-17).
	check_sees_every_location()
	as_of = getdate()
	names = _dashboard_accounts()
	sums = {}
	if names:
		rows = frappe.get_list(
			LEDGER,
			filters={"reverted": 0, "posting_date": ["<=", as_of], "account": ["in", names]},
			fields=["account", DEBIT_MINUS_CREDIT],
			group_by="account",
			order_by="account",
			limit_page_length=0,
		)
		sums = {row.account: row.balance for row in rows}
	accounts = [{"account": name, "balance": rounded(sums.get(name, 0))} for name in names]
	total = rounded(sum_decimal(row["balance"] for row in accounts))
	return {"accounts": accounts, "total": total, "as_of": as_of}


@frappe.whitelist()
def get_invoice_summary(doctype: str, period: str, location: str | None = None) -> dict:
	"""Return the paid and unpaid amounts and counts of the period's submitted invoices.

	Credit notes are negative, so they reduce the amounts. `from_date` and `before_date` bound the invoice dates.
	Only invoices at the picked location count (spec 0029 AC-14).
	"""
	if doctype not in INVOICE_DOCTYPES:
		frappe.throw(_("{0} is not an invoice.").format(doctype))
	from_date, to_date = get_period_dates(period)
	conditions = [
		["docstatus", "=", 1],
		*datetime_conditions("date", from_date, to_date),
		*location_conditions(location),
	]
	totals = _invoice_totals(doctype, conditions)
	total, unpaid = as_decimal(totals.total), as_decimal(totals.outstanding)
	paid_count, unpaid_count = (
		_count(doctype, [*conditions, ["outstanding_amount", operator, 0]]) for operator in ("=", "!=")
	)
	return {
		"total": rounded(total),
		"paid": rounded(total - unpaid),
		"unpaid": rounded(unpaid),
		"paid_count": paid_count,
		"unpaid_count": unpaid_count,
		"from_date": from_date,
		"before_date": add_days(to_date, 1),
	}


def _dashboard_accounts() -> list[str]:
	"""Return the picked accounts the balances card lists, else the leaf cash and bank accounts, in chart order."""
	frappe.has_permission(SETTINGS, "read", throw=True)
	picked = frappe.get_list(
		"Books Dashboard Account",
		parent_doctype=SETTINGS,
		filters={"parenttype": SETTINGS, "parentfield": "dashboard_accounts"},
		pluck="account",
		limit_page_length=0,
	)
	if picked:
		names = frappe.get_list(
			"Books Account",
			filters={"name": ["in", picked], "is_group": 0, "root_type": ["in", DASHBOARD_ROOT_TYPES]},
			order_by="lft",
			pluck="name",
			limit_page_length=0,
		)
		if names:
			return names
	return frappe.get_list(
		"Books Account",
		filters={
			"account_type": ["in", ["Cash", "Bank"]],
			"is_group": 0,
			"root_type": ["in", DASHBOARD_ROOT_TYPES],
		},
		order_by="lft",
		pluck="name",
		limit_page_length=0,
	)


def _item_sales(from_date, to_date, conditions=()) -> dict[str, Decimal]:
	"""Return each item's base currency sales in the period, after the row discount and before tax."""
	rows = frappe.get_list(
		SALES_INVOICE,
		filters=[["docstatus", "=", 1], *datetime_conditions("date", from_date, to_date), *conditions],
		fields=[
			f"`{SALES_ITEM}`.item",
			"exchange_rate",
			"discount_after_tax",
			{"SUM": f"`{SALES_ITEM}`.amount", "as": "amount"},
			{"SUM": f"`{SALES_ITEM}`.item_discounted_total", "as": "discounted"},
			{"SUM": f"`{SALES_ITEM}`.item_taxed_total", "as": "taxed"},
		],
		group_by=f"`{SALES_ITEM}`.item, exchange_rate, discount_after_tax",
		order_by=None,
		limit_page_length=0,
	)
	sales = {}
	for row in rows:
		# An invoice with no item rows joins as a row with no item.
		if not row.item:
			continue
		sales[row.item] = sales.get(row.item, Decimal(0)) + _net_amount(row) * (
			as_decimal(row.exchange_rate) or 1
		)
	return sales


def _net_amount(row) -> Decimal:
	"""Return a row's amount after its discount, worked out as `accounting.invoice.row_discount` does."""
	if row.discount_after_tax:
		return as_decimal(row.amount) - (as_decimal(row.taxed) - as_decimal(row.discounted))
	return as_decimal(row.discounted)


def _monthly_totals(from_date, to_date, filters, fields) -> dict:
	rows = frappe.get_list(
		LEDGER,
		filters=_ledger_filters(from_date, to_date, filters),
		fields=fields,
		group_by="year, month",
		order_by="year, month",
	)
	return {f"{row.year:04d}-{row.month:02d}": row for row in rows}


def _months(from_date, to_date):
	return [add_months(from_date, index).strftime("%Y-%m") for index in range(month_diff(to_date, from_date))]


def _balance(totals, month):
	return rounded(totals[month].balance if month in totals else 0)


def _at(filters: dict, location: str | None) -> dict:
	"""Add the ledger condition of a location pick, none while tracking is off (spec 0029 AC-1, AC-14)."""
	return {
		**filters,
		**{field: [operator, value] for field, operator, value in location_conditions(location)},
	}


def _ledger_filters(from_date, to_date, filters):
	return {"reverted": 0, "posting_date": ["between", [from_date, to_date]], **filters}


def _invoice_totals(doctype, conditions):
	fields = [{"SUM": "base_grand_total", "as": "total"}, {"SUM": "outstanding_amount", "as": "outstanding"}]
	return frappe.get_list(doctype, filters=conditions, fields=fields)[0]


def _count(doctype, conditions):
	return frappe.get_list(doctype, filters=conditions, fields=[{"COUNT": "*", "as": "count"}])[0].count
