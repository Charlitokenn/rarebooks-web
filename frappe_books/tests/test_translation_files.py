import re

from babel.messages.pofile import read_po
from frappe.tests import UnitTestCase

from frappe_books.translation_review import APP_PATH, placeholders, read_catalog, read_csv_rows

# `import { t as translate } from 'fyo'`
RENAMED_TAG = re.compile(r"import\s*\{[^}]*\bt as \w+[^}]*\}")


def pot_keys():
	with open(APP_PATH / "locale/main.pot", "rb") as f:
		return {(m.id, m.context) for m in read_po(f) if m.id}


class UnitTestSwahiliFiles(UnitTestCase):
	"""The two Swahili files /books reads (spec 0033 AC-10, AC-17)."""

	# covers: AC-10, AC-17
	def test_every_books_string_has_swahili(self):
		catalog = read_catalog()
		swahili = {(m.id, m.context) for m in catalog if m.id and m.string}
		missing = pot_keys() - swahili
		self.assertFalse(missing, f"main.pot strings with no Swahili in sw.po: {sorted(missing)[:20]}")

	# covers: AC-10
	def test_core_strings_live_only_in_sw_csv(self):
		pot = pot_keys()
		both = [
			row[0] for row in read_csv_rows() if (row[0], (row[2] if len(row) > 2 else "") or None) in pot
		]
		self.assertFalse(both, f"In both sw.csv and main.pot (keep them in sw.po): {both}")

	def test_csv_rows_have_a_translation(self):
		bad = [row for row in read_csv_rows() if len(row) not in (2, 3) or not row[1].strip()]
		self.assertFalse(bad, f"sw.csv rows without a translation: {bad}")

	def test_csv_has_each_string_once(self):
		keys = [(row[0], row[2] if len(row) > 2 else "") for row in read_csv_rows()]
		self.assertEqual(len(keys), len(set(keys)))

	# covers: AC-15
	def test_placeholders_match_their_source(self):
		mismatched = [
			(m.id, m.string)
			for m in read_catalog()
			if m.id and m.string and placeholders(m.id) != placeholders(m.string)
		]
		mismatched += [
			(row[0], row[1]) for row in read_csv_rows() if placeholders(row[0]) != placeholders(row[1])
		]
		self.assertFalse(mismatched, f"Placeholders differ: {mismatched}")

	# covers: AC-17
	def test_the_t_tag_is_never_renamed(self):
		# The extractor finds only t`...`, so a string under another name never reaches main.pot.
		frontend = APP_PATH.parent / "frontend"
		renamed = [
			str(path.relative_to(frontend))
			for folder in ("src", "models", "fyo", "reports")
			for path in (frontend / folder).rglob("*")
			if path.suffix in (".ts", ".vue") and RENAMED_TAG.search(path.read_text(encoding="utf-8"))
		]
		self.assertFalse(renamed, f"Import t under its own name: {renamed}")
