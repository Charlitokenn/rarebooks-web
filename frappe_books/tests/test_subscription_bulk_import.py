"""The site's side of bulk import from the control site: the read side and the CSV builder (spec 0025)."""

import csv
import io
import json
import re
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from frappe_books.subscription import bulk_import
from frappe_books.subscription.clock import utc_now
from frappe_books.tests.accounting import make_account, make_item, make_party, unique_name
from frappe_books.tests.subscription import (
	TEST_SECRET,
	SubscriptionTestMixin,
	iso_ago,
	lock_site,
	managed_site,
	store_facts,
	unlock_site,
)
from frappe_books.tests.test_subscription_remote import signed_json, site_call

IMPORTER_TS = Path(frappe.get_app_path("frappe_books")).parent / "frontend" / "src" / "importer.ts"
# Grid text in, import CSV out, shared with the wizard's node test (AC-17).
CSV_CASES = Path(__file__).with_name("import_csv_cases.json")
STOCK_DOCTYPES = ["Books Stock Movement", "Books Shipment", "Books Purchase Receipt", "Books Location"]


def lapse_site():
	"""A paid site whose paid period ended 10 days ago, past its grace."""
	store_facts(
		trial_started_on=utc_now() - timedelta(days=90),
		paid_until=utc_now().date() - timedelta(days=10),
		provider="PayPal",
		billing_period="Yearly",
		auto_renews=0,
		exempt=0,
	)


def wizard_schema_names() -> list[tuple[str, str | None]]:
	"""The `[schema name, gate]` pairs `getImportableSchemaNames` lists, in its order (spec 0030 AC-9)."""
	source = IMPORTER_TS.read_text()
	body = re.search(r"function getImportableSchemaNames.*?\n}\n", source, re.S).group(0)
	pairs = re.findall(r"\[ModelNameEnum\.(\w+)(?:,\s*'(\w+)')?\]", body)
	return [(schema, gate or None) for schema, gate in pairs]


def set_gate(test, field: str, enabled: int):
	"""Set a Books Accounting Settings switch for one test and commit it, since the test client reads only what
	is committed. Cleanup puts the old value back."""
	saved = frappe.db.get_single_value(bulk_import.GATE_SETTINGS, field)
	frappe.db.set_single_value(bulk_import.GATE_SETTINGS, field, enabled)
	frappe.db.commit()

	def restore():
		frappe.db.set_single_value(bulk_import.GATE_SETTINGS, field, saved)
		frappe.db.commit()

	test.addCleanup(restore)


def csv_rows(text: str) -> list[list[str]]:
	return list(csv.reader(io.StringIO(text)))


def golden_csv(case: dict) -> list[list[str]]:
	"""A golden case through the site's builder, with the case's formats, keeping only its own columns."""
	rows = [
		{"id": f"r{index}", "cells": dict(zip(case["columns"], cells, strict=True))}
		for index, cells in enumerate(case["rows"])
	]
	site_formats = {"date_format": case["date_format"], "number_format": case["number_format"]}
	with patch.object(bulk_import, "formats", return_value=site_formats):
		text, _row_ids = bulk_import.build_import_csv(case["doctype"], rows)
	matrix = csv_rows(text)
	keep = [matrix[0].index(key) for key in case["csv"][0]]
	return [[row[index] for index in keep] for row in matrix]


class IntegrationTestBulkImportColumns(SubscriptionTestMixin, IntegrationTestCase):
	def setUp(self):
		super().setUp()
		for patcher in (
			managed_site(),
			patch("frappe_books.subscription.remote.site_secret", return_value=TEST_SECRET),
		):
			patcher.__enter__()
			self.addCleanup(patcher.__exit__, None, None, None)
		frappe.cache.delete_keys("rl:")
		unlock_site()

	def test_import_columns_lists_the_wizard_types_with_their_columns(self):
		# covers: AC-3
		set_gate(self, "enable_inventory", 0)
		set_gate(self, "enable_price_list", 0)
		body, response = site_call("import_columns")
		self.assertEqual(response.status_code, 200)
		answer = signed_json(response)
		self.assertEqual(answer["issued_at"], body["issued_at"])
		self.assertIn("date_format", answer)
		self.assertIn("number_format", answer)
		doctypes = [kind["doctype"] for kind in answer["types"]]
		self.assertEqual(doctypes[:2], ["Books Sales Invoice", "Books Purchase Invoice"])
		self.assertFalse(set(STOCK_DOCTYPES) & set(doctypes))
		self.assertNotIn("Books Price List", doctypes)

		item = next(kind for kind in answer["types"] if kind["doctype"] == "Books Item")
		self.assertEqual(item["schema_name"], "Item")
		self.assertFalse(item["submittable"])
		name = item["columns"][0]
		self.assertEqual((name["key"], name["label"], name["required"]), ("name", "Item Name", True))
		usage = next(column for column in item["columns"] if column["key"] == "item_usage")
		self.assertEqual(usage["fieldtype"], "Select")
		self.assertTrue(usage["options"])
		uom = next(column for column in item["columns"] if column["key"] == "uom_conversions.uom")
		self.assertEqual(
			(uom["label"], uom["table_label"], uom["required"]),
			("UOM (UOM Conversions)", "UOM Conversions", False),
		)

		invoice = next(kind for kind in answer["types"] if kind["doctype"] == "Books Sales Invoice")
		self.assertTrue(invoice["submittable"])

	def test_the_stock_types_show_only_with_inventory_on(self):
		# covers: AC-3
		set_gate(self, "enable_inventory", 1)
		_body, response = site_call("import_columns")
		doctypes = [kind["doctype"] for kind in signed_json(response)["types"]]
		self.assertEqual(doctypes[-4:], STOCK_DOCTYPES)

	def test_price_lists_show_right_after_item_only_with_price_lists_on(self):
		# covers: spec 0030 AC-2, AC-3, AC-7
		set_gate(self, "enable_price_list", 1)
		_body, response = site_call("import_columns")
		types = signed_json(response)["types"]
		doctypes = [kind["doctype"] for kind in types]
		self.assertEqual(doctypes.index("Books Price List"), doctypes.index("Books Item") + 1)
		price_list = types[doctypes.index("Books Price List")]
		self.assertEqual((price_list["schema_name"], price_list["submittable"]), ("PriceList", False))
		self.assertEqual(
			[(column["key"], column["required"]) for column in price_list["columns"]],
			[
				("name", True),
				("is_enabled", False),
				("is_sales", False),
				("is_purchase", False),
				("price_list_item.name", False),
				("price_list_item.item", False),
				("price_list_item.unit", False),
				("price_list_item.rate", False),
			],
		)
		labels = {column["key"]: column["label"] for column in price_list["columns"]}
		self.assertEqual(labels["price_list_item.item"], "Item (Item Prices)")
		self.assertEqual(labels["price_list_item.unit"], "Unit Type (Item Prices)")
		self.assertEqual(labels["price_list_item.rate"], "Rate (Item Prices)")

		set_gate(self, "enable_price_list", 0)
		_body, response = site_call("import_columns")
		self.assertNotIn("Books Price List", [kind["doctype"] for kind in signed_json(response)["types"]])

	def test_a_locked_or_lapsed_site_answers_site_locked(self):
		# covers: AC-11
		for label, setup in {"locked": lock_site, "lapsed": lapse_site}.items():
			with self.subTest(label):
				setup()
				body, response = site_call("import_columns")
				self.assertEqual(response.status_code, 409)
				self.assertEqual(
					signed_json(response), {"status": "site_locked", "issued_at": body["issued_at"]}
				)

	def test_a_bad_signature_a_stale_call_or_another_site_gets_a_signed_401(self):
		# covers: AC-11
		cases = {
			"bad signature": {"secret": b"not-the-secret-0123456789abcdef0123456789"},
			"stale": {"issued_at": iso_ago(minutes=6)},
			"another site": {"site": "other.example.com"},
		}
		for label, overrides in cases.items():
			with self.subTest(label):
				body, response = site_call("import_columns", **overrides)
				self.assertEqual(response.status_code, 401)
				self.assertEqual(signed_json(response), {"issued_at": body["issued_at"]})
		with managed_site(False):
			_body, response = site_call("import_columns")
		self.assertEqual(response.status_code, 401)


class IntegrationTestBulkImportRules(IntegrationTestCase):
	def test_the_type_list_matches_the_wizard(self):
		# covers: AC-15, spec 0030 AC-2, AC-9
		wizard = wizard_schema_names()
		self.assertEqual(list(bulk_import.IMPORTABLE), wizard)
		self.assertIn(("PriceList", "enable_price_list"), wizard)
		templates = [template["schema_name"] for template in bulk_import._templates()]
		self.assertEqual(templates, [schema for schema, _gate in wizard])

	def test_a_gate_turned_off_hides_a_type_the_site_still_knows(self):
		# covers: spec 0030 AC-2, AC-8
		gated = ["Books Price List", *STOCK_DOCTYPES]
		with patch.object(bulk_import.frappe.db, "get_single_value", return_value=0):
			offered = bulk_import.importable_doctypes()
			self.assertFalse(bulk_import.is_importable("Books Price List"))
		self.assertFalse(set(gated) & set(offered))
		self.assertEqual(bulk_import.known_doctypes(), [*offered[:6], gated[0], *offered[6:], *gated[1:]])
		for doctype in gated:
			with self.subTest(doctype):
				self.assertTrue(bulk_import.is_known(doctype))
		for doctype in ("User", None, ["Books Item"]):
			with self.subTest(doctype):
				self.assertFalse(bulk_import.is_known(doctype))

	def test_every_listed_doctype_allows_import(self):
		# covers: AC-15
		for template in bulk_import._templates():
			with self.subTest(template["doctype"]):
				self.assertTrue(frappe.get_meta(template["doctype"]).allow_import)

	def test_the_columns_are_the_wizard_template_keys(self):
		# covers: AC-15
		with patch.object(bulk_import.frappe.db, "get_single_value", return_value=1):
			doctypes = bulk_import.importable_doctypes()
		for template in bulk_import._templates():
			with self.subTest(template["doctype"]):
				self.assertIn(template["doctype"], doctypes)
				keys = [column["key"] for column in bulk_import.type_columns(template["doctype"])]
				self.assertEqual(keys, [column["key"] for column in template["columns"]])

	def test_only_the_site_list_is_importable(self):
		# covers: AC-13
		self.assertTrue(bulk_import.is_importable("Books Item"))
		for doctype in ("User", "Role", "Data Import", "Books Subscription", None, ["Books Item"]):
			with self.subTest(doctype):
				self.assertFalse(bulk_import.is_importable(doctype))

	def test_rows_must_carry_unique_ids_and_known_keys(self):
		# covers: AC-13
		good = [{"id": "a1", "cells": {"name": "Pen"}}]
		self.assertTrue(bulk_import.valid_rows(good, "Books Item"))
		bad = {
			"empty": [],
			"unknown key": [{"id": "a1", "cells": {"owner": "x"}}],
			"duplicate id": [*good, *good],
			"bad id": [{"id": "a b", "cells": {}}],
			"not text": [{"id": "a1", "cells": {"rate": 3}}],
		}
		for label, rows in bad.items():
			with self.subTest(label):
				self.assertFalse(bulk_import.valid_rows(rows, "Books Item"))


class IntegrationTestBulkImportCsv(IntegrationTestCase):
	def build(self, rows, date_format="dd-mm-yyyy", number_format="#,###.##"):
		with patch.object(
			bulk_import, "formats", return_value={"date_format": date_format, "number_format": number_format}
		):
			text, row_ids = bulk_import.build_import_csv("Books Item", rows)
		return csv_rows(text), row_ids

	def test_an_item_file_has_docstatus_and_the_name_and_drops_blank_rows(self):
		# covers: AC-17
		matrix, row_ids = self.build(
			[
				{"id": "r1", "cells": {"name": "Pen", "rate": "1,250.50", "item_usage": "Sales"}},
				{"id": "r2", "cells": {"name": "", "rate": ""}},
				{"id": "r3", "cells": {"name": "Ink", "rate": "7"}},
			]
		)
		header = matrix[0]
		self.assertEqual(header[:2], ["docstatus", "name"])
		self.assertNotIn("uom_conversions.name", header)
		rate = header.index("rate")
		self.assertEqual([row[0] for row in matrix[1:]], ["0", "0"])
		self.assertEqual([row[1] for row in matrix[1:]], ["Pen", "Ink"])
		self.assertEqual([row[rate] for row in matrix[1:]], ["1250.5", "7"])
		self.assertEqual(row_ids, ["r1", "r3"])

	def test_a_document_rows_come_together_with_parent_values_on_the_first(self):
		# covers: AC-17
		matrix, row_ids = self.build(
			[
				{"id": "r1", "cells": {"name": "Pen", "uom_conversions.uom": "Box", "rate": "2"}},
				{"id": "r2", "cells": {"name": "Ink", "rate": "3"}},
				{"id": "r3", "cells": {"name": "Pen", "uom_conversions.uom": "Pack", "rate": "5"}},
			]
		)
		header = matrix[0]
		rate, uom = header.index("rate"), header.index("uom_conversions.uom")
		self.assertEqual(row_ids, ["r1", "r3", "r2"])
		self.assertEqual(
			[(row[0], row[1], row[rate], row[uom]) for row in matrix[1:]],
			[
				("0", "Pen", "5", "Box"),
				("", "", "", "Pack"),
				("0", "Ink", "3", ""),
			],
		)

	def test_numbers_are_written_in_the_site_format_and_an_ambiguous_one_as_typed(self):
		# covers: AC-17
		matrix, _row_ids = self.build(
			[
				{"id": "r1", "cells": {"name": "Pen", "rate": "1.234,5"}},
				{"id": "r2", "cells": {"name": "Ink", "rate": "1234.5"}},
				{"id": "r3", "cells": {"name": "Pad", "rate": "1.234"}},
			],
			number_format="#.###,##",
		)
		rate = matrix[0].index("rate")
		self.assertEqual([row[rate] for row in matrix[1:]], ["1234,5", "1234,5", "1.234"])

	def test_every_golden_case_builds_its_csv(self):
		# covers: AC-17
		for case in json.loads(CSV_CASES.read_text())["cases"]:
			with self.subTest(case["name"]):
				self.assertEqual(golden_csv(case), case["csv"])

	def test_the_number_rule_writes_digits_in_the_format(self):
		# covers: AC-17
		from frappe.utils.number_format import NumberFormat

		cases = {
			"#.###,##": {"1.234,5": "1234,5", "1234.50": "1234,5", "100.00000000000": "100", "-0,00": "0"},
			"#,###.##": {"1,234.50": "1234.5", "+7": "7", "0.10": "0.1", "12": "12"},
			"#.########": {"1234.56780000": "1234.5678"},
			"#,###": {"1,234": "1234", "12.5": "12.5"},
		}
		for number_format, values in cases.items():
			for value, expected in values.items():
				with self.subTest(number_format=number_format, value=value):
					self.assertEqual(
						bulk_import.number_text(value, NumberFormat.from_string(number_format)), expected
					)

	def test_the_formats_are_administrators_not_the_callers(self):
		# covers: AC-17
		language = frappe.get_doc("Language", "de")
		kept = (language.number_format, frappe.db.get_value("User", "Administrator", "language"))
		language.db_set("number_format", "#.###,##")
		frappe.db.set_value("User", "Administrator", "language", "de")
		frappe.client_cache.delete_value(frappe.get_document_cache_key("Language", "de"))
		frappe.clear_cache(user="Administrator")
		try:
			frappe.set_user("Guest")
			self.assertEqual(bulk_import.formats()["number_format"], "#.###,##")
		finally:
			frappe.set_user("Administrator")
			language.db_set("number_format", kept[0])
			frappe.db.set_value("User", "Administrator", "language", kept[1])
			frappe.client_cache.delete_value(frappe.get_document_cache_key("Language", "de"))
			frappe.clear_cache(user="Administrator")

	def test_dates_in_the_site_format_or_iso_are_written_as_iso(self):
		# covers: AC-17
		cell_format = bulk_import._CellFormat({"date_format": "dd-mm-yyyy", "number_format": "#,###.##"})
		date, stamp = {"fieldtype": "Date"}, {"fieldtype": "Datetime"}
		self.assertEqual(cell_format.text("31-01-2031", date), "2031-01-31")
		self.assertEqual(cell_format.text("2031-01-31", date), "2031-01-31")
		self.assertEqual(cell_format.text("31/01/2031", date), "31/01/2031")
		self.assertEqual(cell_format.text("31-01-2031 09:30", stamp), "2031-01-31 09:30:00")
		self.assertEqual(cell_format.text("2031-01-31T09:30:15", stamp), "2031-01-31 09:30:15")

	def test_the_templates_file_is_valid_json_with_a_name_column_first(self):
		# covers: AC-3
		for template in json.loads(bulk_import.TEMPLATES_FILE.read_text()):
			with self.subTest(template["doctype"]):
				self.assertEqual(template["columns"][0]["key"], template["name_key"])


def new_ref() -> str:
	return f"BIMP-{frappe.generate_hash(length=10).translate(str.maketrans('abcdef', '123456'))}-1"


def item_rows(income: str, expense: str, *names: str, **cells) -> list[dict]:
	return [
		{
			"id": f"row-{index}",
			"cells": {
				"name": name,
				"item_usage": "Both",
				"income_account": income,
				"expense_account": expense,
				"rate": "12.50",
				**cells,
			},
		}
		for index, name in enumerate(names)
	]


def counts() -> tuple[int, int]:
	return frappe.db.count("Data Import"), frappe.db.count("File")


class IntegrationTestBulkImportCalls(SubscriptionTestMixin, IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.income = make_account("Bulk Income", root_type="Income", account_type="Income Account").name
		cls.expense = make_account("Bulk Expense", root_type="Expense", account_type="Expense Account").name
		frappe.db.commit()

	def setUp(self):
		super().setUp()
		for patcher in (
			managed_site(),
			patch("frappe_books.subscription.remote.site_secret", return_value=TEST_SECRET),
		):
			patcher.__enter__()
			self.addCleanup(patcher.__exit__, None, None, None)
		frappe.cache.delete_keys("rl:")
		unlock_site()

	def rows(self, *names, **cells):
		return item_rows(self.income, self.expense, *names, **cells)

	def start(self, ref, rows, submit=0):
		return site_call(
			"start_import", {"import_ref": ref, "import_type": "Books Item", "submit": submit, "rows": rows}
		)

	def test_the_dry_run_marks_each_bad_cell_and_saves_nothing(self):
		# covers: AC-5, AC-6
		rows = self.rows(unique_name("Pen"), unique_name("Ink"), unique_name("Pad"))
		rows[0]["cells"]["rate"] = "twelve"
		rows[1]["cells"]["item_usage"] = "Everything"
		rows[2]["cells"]["income_account"] = "No Such Account"
		before = counts()
		folder = Path(frappe.get_site_path("private", "files"))
		files_before = set(folder.glob("books-bulk-preview-*"))

		_body, response = site_call("preview_import", {"import_type": "Books Item", "rows": rows})

		self.assertEqual(response.status_code, 200)
		warnings = signed_json(response)["warnings"]
		by_column = {warning["column_key"]: warning for warning in warnings}
		self.assertEqual(by_column["rate"]["row_ids"], ["row-0"])
		self.assertEqual(by_column["item_usage"]["row_ids"], ["row-1"])
		self.assertEqual(by_column["income_account"]["row_ids"], ["row-2"])
		self.assertTrue(all(by_column[key]["blocking"] for key in ("rate", "item_usage", "income_account")))
		self.assertFalse(any("<" in warning["message"] for warning in warnings))
		self.assertEqual(counts(), before)
		self.assertEqual(set(folder.glob("books-bulk-preview-*")), files_before)

	def test_good_rows_pass_the_dry_run(self):
		# covers: AC-5, AC-6
		_body, response = site_call(
			"preview_import", {"import_type": "Books Item", "rows": self.rows(unique_name("Pen"))}
		)
		warnings = signed_json(response)["warnings"]
		self.assertFalse([warning for warning in warnings if warning["blocking"]])

	def test_a_start_imports_once_as_administrator_and_reports_each_row(self):
		# covers: AC-7, AC-8, AC-9, AC-16
		ref, names = new_ref(), [unique_name("Pen"), unique_name("Ink")]
		rows = self.rows(*names)

		_body, response = self.start(ref, rows)
		self.assertEqual(response.status_code, 200)
		answer = signed_json(response)
		name = f"CTRL-{ref}"
		self.assertEqual((answer["data_import"], answer["started"]), (name, True))
		data_import = frappe.get_doc("Data Import", name)
		self.assertEqual((data_import.import_type, data_import.mute_emails), ("Insert New Records", 1))
		self.assertEqual(data_import.status, "Success")
		self.assertEqual(frappe.db.get_value("Books Item", names[0], "owner"), "Administrator")
		# The private CSV is gone once it finished; its logs stay.
		self.assertFalse(frappe.db.exists("File", {"attached_to_name": name}))

		_body, again = self.start(ref, rows)
		self.assertEqual(signed_json(again)["started"], False)
		self.assertEqual(frappe.db.count("Data Import", {"name": ("like", f"CTRL-{ref}%")}), 1)

		_body, conflict = self.start(ref, self.rows(unique_name("Other")))
		self.assertEqual(conflict.status_code, 409)
		self.assertEqual(signed_json(conflict)["status"], "ref_conflict")

		_body, report = site_call("import_report", {"data_import": name})
		report = signed_json(report)
		self.assertEqual((report["status"], report["total"], report["processed"]), ("Success", 2, 2))
		self.assertEqual([log["row_ids"] for log in report["logs"]], [["row-0"], ["row-1"]])
		self.assertEqual([log["docname"] for log in report["logs"]], names)
		self.assertFalse(report["more"])

	def test_a_report_before_the_import_finished_carries_the_rows_saved_so_far(self):
		# covers: AC-9, AC-10
		ref, names = new_ref(), [unique_name("Pen"), unique_name("Ink")]
		_body, response = self.start(ref, self.rows(*names))
		self.assertEqual(response.status_code, 200)
		name = f"CTRL-{ref}"
		# A job that stopped part way: Frappe committed each record and its log, but the import never finished.
		frappe.db.set_value("Data Import", name, "status", "Pending")
		frappe.db.delete("Data Import Log", {"data_import": name, "docname": names[1]})
		# The test client answers on its own connection, so it reads only what is committed (as the import did).
		frappe.db.commit()

		_body, report = site_call("import_report", {"data_import": name})
		report = signed_json(report)
		self.assertEqual((report["status"], report["processed"]), ("Pending", 1))
		self.assertEqual(
			[(log["row_ids"], log["docname"]) for log in report["logs"]], [(["row-0"], names[0])]
		)

	def test_an_invoice_with_rows_apart_in_the_grid_is_one_submitted_document(self):
		# covers: AC-7, AC-17
		receivable = make_account("Bulk Receivable", account_type="Receivable").name
		party = make_party(receivable).name
		pen, ink = (make_item(self.income, self.expense).name for _ in range(2))
		frappe.db.commit()
		other = {"party": party, "account": receivable, "date": "05-01-2031 10:00"}
		rows = [
			{
				"id": "a1",
				"cells": {
					"name": "A",
					**other,
					"items.item": pen,
					"items.quantity": "2",
					"items.rate": "10.50",
				},
			},
			{
				"id": "b1",
				"cells": {"name": "B", **other, "items.item": ink, "items.quantity": "1", "items.rate": "4"},
			},
			{"id": "a2", "cells": {"name": "A", "items.item": ink, "items.quantity": "1", "items.rate": "5"}},
		]
		ref = new_ref()

		_body, response = site_call(
			"start_import",
			{"import_ref": ref, "import_type": "Books Sales Invoice", "submit": 1, "rows": rows},
		)

		self.assertEqual(response.status_code, 200)
		self.assertEqual(frappe.db.get_value("Data Import", f"CTRL-{ref}", "submit_after_import"), 1)
		_body, report = site_call("import_report", {"data_import": f"CTRL-{ref}"})
		logs = signed_json(report)["logs"]
		self.assertEqual(sorted(log["row_ids"] for log in logs), [["a1", "a2"], ["b1"]])
		self.assertTrue(all(log["success"] for log in logs))
		invoice = frappe.get_doc(
			"Books Sales Invoice", next(log["docname"] for log in logs if "a1" in log["row_ids"])
		)
		self.assertEqual(invoice.docstatus, 1)
		self.assertEqual(str(invoice.date), "2031-01-05 10:00:00")
		self.assertEqual(
			[(row.item, row.quantity, row.rate) for row in invoice.items], [(pen, 2, 10.5), (ink, 1, 5)]
		)

	def test_an_expense_stays_a_draft_even_with_submit_on(self):
		# covers: AC-7
		cash = make_account("Bulk Cash", account_type="Cash").name
		rent = make_account("Bulk Rent", root_type="Expense").name
		fuel = make_account("Bulk Fuel", root_type="Expense").name
		frappe.db.commit()
		reference = unique_name("IMP").replace(" ", "")
		rows = [
			{
				"id": "e1",
				"cells": {
					"name": "E1",
					"paid_from": cash,
					"date": "2031-01-05",
					"reference_number": reference,
					"accounts.account": rent,
					"accounts.amount": "100.00",
				},
			},
			{"id": "e2", "cells": {"name": "E1", "accounts.account": fuel, "accounts.amount": "20"}},
		]
		ref = new_ref()

		_body, response = site_call(
			"start_import", {"import_ref": ref, "import_type": "Books Expense", "submit": 1, "rows": rows}
		)

		self.assertEqual(response.status_code, 200)
		self.assertEqual(frappe.db.get_value("Data Import", f"CTRL-{ref}", "submit_after_import"), 0)
		expense = frappe.get_last_doc("Books Expense", filters={"reference_number": reference})
		self.assertEqual(expense.docstatus, 0)
		self.assertEqual([row.account for row in expense.accounts], [rent, fuel])
		self.assertEqual(expense.total, 120)

	def test_a_row_naming_an_existing_record_fails_and_the_record_stays(self):
		# covers: AC-13
		existing = make_item(self.income, self.expense, rate=3)
		frappe.db.commit()
		ref = new_ref()
		_body, response = self.start(ref, self.rows(existing.name, rate="99"))
		self.assertEqual(response.status_code, 200)
		_body, report = site_call("import_report", {"data_import": f"CTRL-{ref}"})
		[log] = signed_json(report)["logs"]
		self.assertFalse(log["success"])
		self.assertTrue(log["message"])
		self.assertEqual(frappe.db.get_value("Books Item", existing.name, "rate"), 3)

	def test_a_type_outside_the_list_or_bad_rows_is_refused(self):
		# covers: AC-13
		before = counts()
		for doctype in ("User", "Role"):
			with self.subTest(doctype):
				_body, response = site_call(
					"start_import",
					{
						"import_ref": new_ref(),
						"import_type": doctype,
						"submit": 0,
						"rows": [{"id": "a", "cells": {}}],
					},
				)
				self.assertEqual(response.status_code, 400)
		_body, response = self.start("not-a-ref", self.rows(unique_name("Pen")))
		self.assertEqual(response.status_code, 400)
		self.assertEqual(counts(), before)

	def test_a_locked_site_refuses_writes_but_still_reports(self):
		# covers: AC-11
		ref = new_ref()
		self.start(ref, self.rows(unique_name("Pen")))
		for setup in (lock_site, lapse_site):
			with self.subTest(setup.__name__):
				setup()
				before = counts()
				for method, values in {
					"preview_import": {"import_type": "Books Item", "rows": self.rows(unique_name("Pen"))},
					"start_import": {
						"import_ref": new_ref(),
						"import_type": "Books Item",
						"submit": 0,
						"rows": self.rows(unique_name("Pen")),
					},
				}.items():
					_body, response = site_call(method, values)
					self.assertEqual(response.status_code, 409, method)
					self.assertEqual(signed_json(response)["status"], "site_locked")
				self.assertEqual(counts(), before)
				_body, report = site_call("import_report", {"data_import": f"CTRL-{ref}"})
				self.assertEqual(report.status_code, 200)

	def test_the_scheduler_off_answers_503_and_creates_nothing(self):
		# covers: AC-11
		before = counts()
		with patch("frappe_books.subscription.bulk_import._scheduler_off", return_value=True):
			_body, response = self.start(new_ref(), self.rows(unique_name("Pen")))
		self.assertEqual(response.status_code, 503)
		self.assertEqual(signed_json(response)["status"], "scheduler_inactive")
		self.assertEqual(counts(), before)

	def test_a_body_over_2_mb_is_refused(self):
		# covers: AC-12
		rows = self.rows(unique_name("Pen"), description="x" * 9000)
		rows = [{**rows[0], "id": f"r{index}"} for index in range(240)]
		_body, response = site_call("preview_import", {"import_type": "Books Item", "rows": rows})
		self.assertEqual(response.status_code, 413)

	def test_the_report_refuses_a_name_that_is_not_a_control_import(self):
		# covers: AC-9
		_body, response = site_call("import_report", {"data_import": "Books Item Import on 2031"})
		self.assertEqual(response.status_code, 400)
		_body, response = site_call("import_report", {"data_import": "CTRL-BIMP-99999-1"})
		self.assertEqual(response.status_code, 404)


def price_row(row_id: str, name: str, item: str, rate: str, **cells) -> dict:
	"""One rate row of a price list, with the list name on it (spec 0030 AC-3)."""
	return {
		"id": row_id,
		"cells": {"name": name, "price_list_item.item": item, "price_list_item.rate": rate, **cells},
	}


class IntegrationTestBulkImportPriceLists(SubscriptionTestMixin, IntegrationTestCase):
	"""Price lists through the site's signed calls (spec 0030)."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		income = make_account("Price Income", root_type="Income", account_type="Income Account").name
		expense = make_account("Price Expense", root_type="Expense", account_type="Expense Account").name
		cls.pen = make_item(income, expense, unit="Kg").name
		cls.ink = make_item(income, expense).name
		# An item with no unit at all, as an old item or one saved by script can be.
		cls.loose = make_item(income, expense).name
		frappe.db.set_value("Books Item", cls.loose, "unit", None)
		frappe.db.commit()

	def setUp(self):
		super().setUp()
		for patcher in (
			managed_site(),
			patch("frappe_books.subscription.remote.site_secret", return_value=TEST_SECRET),
		):
			patcher.__enter__()
			self.addCleanup(patcher.__exit__, None, None, None)
		frappe.cache.delete_keys("rl:")
		unlock_site()
		set_gate(self, "enable_price_list", 1)

	def preview(self, rows, doctype="Books Price List"):
		return site_call("preview_import", {"import_type": doctype, "rows": rows})

	def start(self, ref, rows, doctype="Books Price List"):
		return site_call(
			"start_import", {"import_ref": ref, "import_type": doctype, "submit": 0, "rows": rows}
		)

	def logs(self, ref) -> list[dict]:
		_body, report = site_call("import_report", {"data_import": f"CTRL-{ref}"})
		self.assertEqual(report.status_code, 200)
		return signed_json(report)["logs"]

	def test_price_lists_import_with_the_item_unit_and_the_defaults(self):
		# covers: spec 0030 AC-3, AC-4, AC-7
		retail, trade = unique_name("Retail"), unique_name("Trade")
		rows = [
			price_row("r1", retail, self.pen, "1.50"),
			price_row("t1", trade, self.pen, "10", **{"is_sales": "0", "is_purchase": "1"}),
			price_row("r2", retail, self.ink, "2.25", **{"price_list_item.unit": "Gram"}),
			price_row("r3", retail, self.loose, "3"),
			# An empty list is allowed, as the controller allows it.
			{"id": "e1", "cells": {"name": unique_name("Empty")}},
		]
		empty = rows[-1]["cells"]["name"]

		_body, response = self.preview(rows)
		self.assertEqual(response.status_code, 200)
		self.assertFalse([warning for warning in signed_json(response)["warnings"] if warning["blocking"]])

		ref = new_ref()
		_body, response = self.start(ref, rows)
		self.assertEqual(response.status_code, 200)
		self.assertEqual(frappe.db.get_value("Data Import", f"CTRL-{ref}", "status"), "Success")
		logs = self.logs(ref)
		self.assertEqual(
			[(log["row_ids"], log["docname"], log["success"]) for log in logs],
			[(["r1", "r2", "r3"], retail, True), (["t1"], trade, True), (["e1"], empty, True)],
		)

		stored = frappe.get_doc("Books Price List", retail)
		self.assertEqual((stored.is_enabled, stored.is_sales, stored.is_purchase), (1, 1, 0))
		self.assertEqual(
			[(row.item, row.unit, row.rate) for row in stored.price_list_item],
			[(self.pen, "Kg", 1.5), (self.ink, "Gram", 2.25), (self.loose, None, 3)],
		)
		stored = frappe.get_doc("Books Price List", trade)
		self.assertEqual((stored.is_enabled, stored.is_sales, stored.is_purchase), (1, 0, 1))
		self.assertEqual(frappe.db.get_value("Books Price List", retail, "owner"), "Administrator")
		self.assertFalse(frappe.get_doc("Books Price List", empty).price_list_item)

	def test_an_existing_price_list_name_fails_and_the_list_stays(self):
		# covers: spec 0030 AC-5
		existing = frappe.get_doc(
			{
				"doctype": "Books Price List",
				"__newname": unique_name("Retail"),
				"price_list_item": [{"item": self.pen, "rate": 4}],
			}
		).insert()
		frappe.db.commit()
		rows = [price_row("a1", existing.name, self.pen, "9"), price_row("a2", existing.name, self.ink, "8")]

		_body, response = self.preview(rows)
		self.assertFalse([warning for warning in signed_json(response)["warnings"] if warning["blocking"]])
		ref = new_ref()
		_body, response = self.start(ref, rows)
		self.assertEqual(response.status_code, 200)
		[log] = self.logs(ref)
		self.assertEqual((log["row_ids"], log["success"]), (["a1", "a2"], False))
		self.assertTrue(log["message"])
		stored = frappe.get_doc("Books Price List", existing.name)
		self.assertEqual([(row.item, row.rate) for row in stored.price_list_item], [(self.pen, 4)])

	def test_a_duplicate_item_and_unit_passes_the_dry_run_and_fails_its_whole_list(self):
		# covers: spec 0030 AC-6
		twice, fine = unique_name("Twice"), unique_name("Fine")
		rows = [
			price_row("d1", twice, self.pen, "1"),
			price_row("f1", fine, self.pen, "1"),
			price_row("d2", twice, self.ink, "2"),
			price_row("d3", twice, self.pen, "3", **{"price_list_item.unit": "Kg"}),
		]
		_body, response = self.preview(rows)
		self.assertFalse([warning for warning in signed_json(response)["warnings"] if warning["blocking"]])

		ref = new_ref()
		self.start(ref, rows)
		failed, saved = self.logs(ref)
		self.assertEqual((failed["row_ids"], failed["success"]), (["d1", "d2", "d3"], False))
		self.assertIn(f"Row 3: {self.pen} already has a price in Kg.", failed["message"])
		self.assertEqual((saved["row_ids"], saved["docname"], saved["success"]), (["f1"], fine, True))
		self.assertFalse(frappe.db.exists("Books Price List", twice))

		# The control site sends again only the rows without a success, fixed (spec 0025 AC-10).
		again = new_ref()
		fixed = [row for row in rows if row["id"] != "d3"]
		self.start(again, [row for row in fixed if row["id"] != "f1"])
		self.assertEqual([log["success"] for log in self.logs(again)], [True])
		# The import saved on the test client's connection: end this one's read snapshot to see it.
		frappe.db.commit()
		self.assertEqual(len(frappe.get_doc("Books Price List", twice).price_list_item), 2)

	def test_a_known_type_not_offered_answers_409_before_any_write(self):
		# covers: spec 0030 AC-8
		set_gate(self, "enable_price_list", 0)
		set_gate(self, "enable_inventory", 0)
		rows = [price_row("a1", unique_name("Retail"), self.pen, "1")]
		cases = {
			"Books Price List": rows,
			"Books Stock Movement": [{"id": "a1", "cells": {"name": "SM-1"}}],
			# Checked before the rows, so even rows that aren't the type's shape get the 409.
			"Books Shipment": [{"id": "a1", "cells": {"owner": "x"}}],
		}
		before = counts()
		for doctype, type_rows in cases.items():
			for method, call in {"preview_import": self.preview, "start_import": self.start}.items():
				with self.subTest(doctype=doctype, method=method):
					args = (
						(type_rows, doctype)
						if method == "preview_import"
						else (new_ref(), type_rows, doctype)
					)
					_body, response = call(*args)
					self.assertEqual(response.status_code, 409)
					answer = signed_json(response)
					self.assertEqual(answer["status"], "type_not_offered")
					# The body carries only the status, no row values.
					self.assertNotIn(
						type_rows[0]["cells"]["name" if "name" in type_rows[0]["cells"] else "owner"],
						response.get_data(as_text=True),
					)
		self.assertEqual(counts(), before)

		# A type the site never imports, or a known one with bad rows while offered, is still a bad request.
		_body, response = self.start(new_ref(), rows, doctype="User")
		self.assertEqual(response.status_code, 400)
		set_gate(self, "enable_price_list", 1)
		_body, response = self.preview([{"id": "a1", "cells": {"owner": "x"}}])
		self.assertEqual(response.status_code, 400)
		self.assertEqual(counts(), before)

	def test_a_list_takes_each_check_from_its_last_non_empty_cell(self):
		# covers: spec 0030 AC-3, AC-4
		mixed, other = unique_name("Mixed"), unique_name("Other")
		rows = [
			price_row("m1", mixed, self.pen, "1", **{"is_sales": "1", "is_purchase": "1"}),
			price_row("o1", other, self.pen, "5"),
			# A later "0" is a value, so it wins over the earlier "1"; a later blank cell keeps the earlier value.
			price_row("m2", mixed, self.ink, "2", **{"is_enabled": "0", "is_sales": "0", "is_purchase": ""}),
			price_row("m3", mixed, self.loose, "3"),
		]
		ref = new_ref()
		_body, response = self.start(ref, rows)
		self.assertEqual(response.status_code, 200)
		self.assertEqual(
			[(log["row_ids"], log["success"]) for log in self.logs(ref)],
			[(["m1", "m2", "m3"], True), (["o1"], True)],
		)
		frappe.db.commit()
		stored = frappe.get_doc("Books Price List", mixed)
		self.assertEqual((stored.is_enabled, stored.is_sales, stored.is_purchase), (0, 0, 1))
		self.assertEqual([row.item for row in stored.price_list_item], [self.pen, self.ink, self.loose])
		# The other list's rows never borrow this list's cells.
		stored = frappe.get_doc("Books Price List", other)
		self.assertEqual((stored.is_enabled, stored.is_sales, stored.is_purchase), (1, 1, 0))


PRICE_LIST_FIELD = {"label": "Price Test Region", "fieldname": "priceTestRegion", "fieldtype": "Data"}
PRICE_ITEM_FIELD = {"label": "Price Test Note", "fieldname": "priceTestNote", "fieldtype": "Data"}
REGION, NOTE = "custom_books_pricetestregion", "custom_books_pricetestnote"


class IntegrationTestBulkImportPriceListCustomFields(SubscriptionTestMixin, IntegrationTestCase):
	"""A site's own fields on a price list and its rows are grid columns (spec 0030 AC-4, spec 0025).

	Adding a custom field alters the table, and Frappe commits around that DDL, so this class keeps to itself
	and undoes what it committed, as `test_custom_fields.py` does."""

	def setUp(self):
		super().setUp()
		for patcher in (
			managed_site(),
			patch("frappe_books.subscription.remote.site_secret", return_value=TEST_SECRET),
		):
			patcher.__enter__()
			self.addCleanup(patcher.__exit__, None, None, None)
		frappe.cache.delete_keys("rl:")
		unlock_site()
		set_gate(self, "enable_price_list", 1)
		self.addCleanup(self.remove_custom_fields)
		frappe.db.set_single_value("Books Accounting Settings", "enable_form_customization", 1)
		for doctype, field in (
			("Books Price List", PRICE_LIST_FIELD),
			("Books Price List Item", PRICE_ITEM_FIELD),
		):
			frappe.get_doc(
				{"doctype": "Books Custom Form", "name": doctype, "custom_fields": [dict(field)]}
			).insert()
		frappe.db.commit()
		frappe.clear_cache(doctype="Books Price List")
		frappe.clear_cache(doctype="Books Price List Item")

	def remove_custom_fields(self):
		frappe.db.set_single_value("Books Accounting Settings", "enable_form_customization", 0)
		for name in frappe.get_all("Books Price List", filters={"name": ["like", "Region%"]}, pluck="name"):
			frappe.delete_doc("Books Price List", name, force=True)
		for doctype, column in (("Books Price List", REGION), ("Books Price List Item", NOTE)):
			if frappe.db.exists("Books Custom Form", doctype):
				frappe.delete_doc("Books Custom Form", doctype)
			if column in frappe.db.get_table_columns(doctype):
				frappe.db.sql_ddl(f"alter table `tab{doctype}` drop column `{column}`")
		frappe.db.commit()  # nosemgrep
		frappe.clear_cache(doctype="Books Price List")
		frappe.clear_cache(doctype="Books Price List Item")

	def test_custom_fields_follow_their_parent_or_table_columns_and_import(self):
		# covers: spec 0030 AC-4
		_body, response = site_call("import_columns")
		[price_list] = [
			kind for kind in signed_json(response)["types"] if kind["doctype"] == "Books Price List"
		]
		columns = {column["key"]: column for column in price_list["columns"]}
		self.assertEqual(
			[column["key"] for column in price_list["columns"]],
			[
				"name",
				"is_enabled",
				"is_sales",
				"is_purchase",
				REGION,
				"price_list_item.name",
				"price_list_item.item",
				"price_list_item.unit",
				"price_list_item.rate",
				f"price_list_item.{NOTE}",
			],
		)
		self.assertEqual(columns[REGION]["label"], "Price Test Region")
		self.assertEqual(columns[f"price_list_item.{NOTE}"]["label"], "Price Test Note (Item Prices)")

		income = make_account("Region Income", root_type="Income", account_type="Income Account").name
		expense = make_account("Region Expense", root_type="Expense", account_type="Expense Account").name
		item = make_item(income, expense).name
		frappe.db.commit()
		name = unique_name("Region")
		ref = new_ref()
		_body, response = site_call(
			"start_import",
			{
				"import_ref": ref,
				"import_type": "Books Price List",
				"submit": 0,
				"rows": [
					price_row("c1", name, item, "4", **{REGION: "Coast", f"price_list_item.{NOTE}": "Bulk"})
				],
			},
		)
		self.assertEqual(response.status_code, 200)
		frappe.db.commit()
		stored = frappe.get_doc("Books Price List", name)
		self.assertEqual(stored.get(REGION), "Coast")
		self.assertEqual([row.get(NOTE) for row in stored.price_list_item], ["Bulk"])
