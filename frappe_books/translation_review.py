"""The Swahili review sheet (spec 0033 AC-15).

`export_sheet` writes one CSV with a row per Swahili string, from `locale/sw.po`
(Books strings) and `translations/sw.csv` (the Frappe core strings /books shows).
The reviewer fills `fix` and `note`; `apply_sheet` writes every non empty `fix`
back to the file the row came from. Both run with `bench execute`, never over
HTTP:

	bench --site <site> execute frappe_books.translation_review.export_sheet --kwargs "{'path': '<file>'}"
	bench --site <site> execute frappe_books.translation_review.apply_sheet --kwargs "{'path': '<file>'}"
"""

import csv
import json
import re
from pathlib import Path

import frappe
from babel.messages.catalog import Catalog
from babel.messages.pofile import read_po, write_po
from frappe import _

APP_PATH = Path(__file__).resolve().parent
PO_FILE = "locale/sw.po"
CSV_FILE = "translations/sw.csv"
# Written by the Swahili walk (frontend/tests/ui/translation-walk.spec.ts): each string's routes.
WHERE_PATH = APP_PATH.parent / "frontend/tests/ui/fixtures/translation-where.json"
COLUMNS = ("file", "source", "context", "draft", "where", "fix", "note")
PLACEHOLDER = re.compile(r"\{\d+\}")


def placeholders(text: str) -> list[str]:
	"""The `{0}` style placeholders of a string, sorted, so a translation may reorder them."""
	return sorted(PLACEHOLDER.findall(text or ""))


def read_catalog(path: Path | None = None) -> Catalog:
	with open(path or APP_PATH / PO_FILE, "rb") as f:
		return read_po(f)


def write_catalog(catalog: Catalog, path: Path | None = None):
	# Frappe's own options (frappe.gettext.translate.write_catalog), so a write
	# changes only the strings that changed and never reflows the file.
	with open(path or APP_PATH / PO_FILE, "wb") as f:
		write_po(f, catalog, sort_output=True, ignore_obsolete=True, width=None)


def read_csv_rows(path: Path | None = None) -> list[list[str]]:
	"""Frappe's `source,translation[,context]` rows."""
	with open(path or APP_PATH / CSV_FILE, newline="", encoding="utf-8") as f:
		return [row for row in csv.reader(f) if row]


def write_csv_rows(rows: list[list[str]], path: Path | None = None):
	with open(path or APP_PATH / CSV_FILE, "w", newline="", encoding="utf-8") as f:
		csv.writer(f, lineterminator="\n").writerows(rows)


def message_key(source: str, context: str | None) -> str:
	"""The key Frappe gives a string in its translation map, and the walk in `where`."""
	return f"{source}:{context}" if context else source


def _read_where() -> dict[str, list[str]]:
	if not WHERE_PATH.exists():
		return {}
	return json.loads(WHERE_PATH.read_text(encoding="utf-8"))


def sheet_rows() -> list[dict[str, str]]:
	"""One row per Swahili string of both files, keyed by (`source`, `context`)."""
	where = _read_where()
	rows = []

	def add(file: str, source: str, context: str | None, draft: str):
		routes = where.get(message_key(source, context), [])
		rows.append(
			{
				"file": file,
				"source": source,
				"context": context or "",
				"draft": draft,
				"where": " ".join(routes),
				"fix": "",
				"note": "",
			}
		)

	for message in read_catalog():
		if message.id:
			add(PO_FILE, message.id, message.context, message.string or "")
	for row in read_csv_rows():
		add(CSV_FILE, row[0], row[2] if len(row) > 2 else None, row[1] if len(row) > 1 else "")
	return rows


def export_sheet(path: str) -> int:
	"""Writes the review sheet to `path` and returns its number of rows."""
	rows = sheet_rows()
	with open(path, "w", newline="", encoding="utf-8") as f:
		writer = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
		writer.writeheader()
		writer.writerows(rows)
	return len(rows)


def _read_fixes(path: str) -> list[dict[str, str]]:
	with open(path, newline="", encoding="utf-8") as f:
		reader = csv.DictReader(f)
		missing = [
			column
			for column in ("file", "source", "context", "fix")
			if column not in (reader.fieldnames or [])
		]
		if missing:
			frappe.throw(_("The sheet has no {0} column.").format(", ".join(missing)))
		return [row for row in reader if (row.get("fix") or "").strip()]


def apply_sheet(path: str) -> dict[str, int]:
	"""Writes each non empty `fix` back to its file. Refuses the whole sheet if any
	fix's placeholders differ from its source or its row matches no string."""
	fixes = _read_fixes(path)
	catalog = read_catalog()
	csv_rows = read_csv_rows()
	csv_index = {(row[0], row[2] if len(row) > 2 else ""): row for row in csv_rows}

	refused = []
	targets = []
	for line, row in enumerate(fixes, start=2):
		source, context, fix = row["source"], row.get("context") or "", row["fix"].strip()
		if row["file"] == PO_FILE:
			target = catalog.get(source, context or None)
		elif row["file"] == CSV_FILE:
			target = csv_index.get((source, context))
		else:
			target = None
		if target is None:
			refused.append(_("row {0}: no such string in {1}").format(line, row["file"]))
		elif placeholders(fix) != placeholders(source):
			refused.append(_("row {0}: the placeholders of {1} differ from its source").format(line, fix))
		else:
			targets.append((target, fix))

	if refused:
		frappe.throw(_("The sheet was not applied: {0}").format("; ".join(refused)))

	changed = 0
	po_changed = csv_changed = False
	for target, fix in targets:
		if isinstance(target, list):
			if target[1] != fix:
				target[1] = fix
				changed += 1
				csv_changed = True
		elif target.string != fix:
			target.string = fix
			changed += 1
			po_changed = True

	if po_changed:
		write_catalog(catalog)
	if csv_changed:
		write_csv_rows(csv_rows)
	return {"changed": changed}
