import csv
import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase

from frappe_books import translation_review
from frappe_books.translation_review import COLUMNS, CSV_FILE, PO_FILE, apply_sheet, export_sheet


class UnitTestTranslationReview(UnitTestCase):
	"""The review sheet round trip (spec 0033 AC-15), on copies of both files."""

	def setUp(self):
		self.dir = Path(tempfile.mkdtemp())
		for file in (PO_FILE, CSV_FILE):
			(self.dir / file).parent.mkdir(parents=True, exist_ok=True)
			shutil.copy(translation_review.APP_PATH / file, self.dir / file)
		self.where = self.dir / "where.json"
		self.where.write_text('{"Save": ["/edit/Item/:name", "/pos"]}', encoding="utf-8")
		patcher_app = patch.object(translation_review, "APP_PATH", self.dir)
		patcher_where = patch.object(translation_review, "WHERE_PATH", self.where)
		patcher_app.start()
		patcher_where.start()
		self.addCleanup(patcher_app.stop)
		self.addCleanup(patcher_where.stop)
		self.addCleanup(shutil.rmtree, self.dir)
		self.sheet = str(self.dir / "sheet.csv")

	def read_bytes(self):
		return {file: (self.dir / file).read_bytes() for file in (PO_FILE, CSV_FILE)}

	def read_sheet(self):
		with open(self.sheet, newline="", encoding="utf-8") as f:
			return list(csv.DictReader(f))

	def write_sheet(self, rows):
		with open(self.sheet, "w", newline="", encoding="utf-8") as f:
			writer = csv.DictWriter(f, fieldnames=COLUMNS)
			writer.writeheader()
			writer.writerows(rows)

	def find(self, rows, file, source, context=""):
		return next(
			r for r in rows if r["file"] == file and r["source"] == source and r["context"] == context
		)

	# covers: AC-15
	def test_export_has_a_row_per_string_of_both_files_with_where(self):
		count = export_sheet(self.sheet)
		rows = self.read_sheet()
		self.assertEqual(count, len(rows))
		self.assertEqual(list(rows[0].keys()), list(COLUMNS))
		save = self.find(rows, PO_FILE, "Save")
		self.assertEqual(save["draft"], "Hifadhi")
		self.assertEqual(save["where"], "/edit/Item/:name /pos")
		self.assertEqual(self.find(rows, CSV_FILE, "Today")["draft"], "Leo")
		self.assertEqual(self.find(rows, PO_FILE, "Draft", "language picker")["context"], "language picker")
		self.assertEqual(save["fix"], "")

	# covers: AC-15
	def test_a_sheet_with_no_fixes_changes_nothing(self):
		before = self.read_bytes()
		export_sheet(self.sheet)
		self.assertEqual(apply_sheet(self.sheet), {"changed": 0})
		self.assertEqual(self.read_bytes(), before)

	# covers: AC-15
	def test_fixes_go_back_to_the_file_each_row_came_from(self):
		export_sheet(self.sheet)
		rows = self.read_sheet()
		self.find(rows, PO_FILE, "Save")["fix"] = "Hifadhi sasa"
		self.find(rows, CSV_FILE, "Today")["fix"] = "Siku ya leo"
		self.find(rows, PO_FILE, "Draft", "language picker")["fix"] = "Rasimu ya lugha"
		self.write_sheet(rows)

		self.assertEqual(apply_sheet(self.sheet), {"changed": 3})
		export_sheet(self.sheet)
		rows = self.read_sheet()
		self.assertEqual(self.find(rows, PO_FILE, "Save")["draft"], "Hifadhi sasa")
		self.assertEqual(self.find(rows, CSV_FILE, "Today")["draft"], "Siku ya leo")
		self.assertEqual(self.find(rows, PO_FILE, "Draft", "language picker")["draft"], "Rasimu ya lugha")
		# The status "Draft" keeps its own translation.
		self.assertNotEqual(self.find(rows, PO_FILE, "Draft")["draft"], "Rasimu ya lugha")

	# covers: AC-15
	def test_a_placeholder_mismatch_refuses_the_whole_sheet(self):
		before = self.read_bytes()
		export_sheet(self.sheet)
		rows = self.read_sheet()
		self.find(rows, PO_FILE, "Save")["fix"] = "Hifadhi sasa"
		self.find(rows, PO_FILE, "Cr. {0}")["fix"] = "Kr."
		self.write_sheet(rows)

		with self.assertRaises(frappe.ValidationError) as raised:
			apply_sheet(self.sheet)
		self.assertIn("Kr.", str(raised.exception))
		self.assertEqual(self.read_bytes(), before)

	def test_a_row_matching_no_string_refuses_the_sheet(self):
		before = self.read_bytes()
		self.write_sheet([{"file": PO_FILE, "source": "No such string", "context": "", "fix": "Hapana"}])
		with self.assertRaises(frappe.ValidationError):
			apply_sheet(self.sheet)
		self.assertEqual(self.read_bytes(), before)
