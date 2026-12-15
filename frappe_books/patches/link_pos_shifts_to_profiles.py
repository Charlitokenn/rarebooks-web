import frappe
from frappe.utils import create_batch

from frappe_books.commerce.pos_profiles import SETTINGS

BATCH_SIZE = 1000


def execute():
	"""Give the shifts and POS invoices from before spec 0028 their profile, counter account and shift.

	Before the upgrade every sale used the POS Settings profile and cash account, and a close counted the
	sales whose `date` fell inside its shift. Recording that link on each invoice keeps a shift open during
	the upgrade closing with the same expected amounts (spec 0028 AC-14). Direct SQL, no document saves,
	and only empty fields are filled, so running it again changes nothing.
	"""
	profile = frappe.db.get_single_value(SETTINGS, "pos_profile") or None
	cash_account = frappe.db.get_single_value(SETTINGS, "cash_account") or None
	fill_opening_shifts(profile, cash_account)
	fill_closing_shifts()
	link_invoices_to_shifts()


def fill_opening_shifts(profile, cash_account):
	frappe.db.sql(
		"""
		update `tabBooks Pos Opening Shift`
		set pos_profile = %(profile)s, cash_account = %(cash_account)s
		where ifnull(cash_account, '') = '' and ifnull(pos_profile, '') = ''
		""",
		{"profile": profile, "cash_account": cash_account},
	)


def fill_closing_shifts():
	"""A closing shift takes its opening shift's profile, as a new close does."""
	frappe.db.sql(
		"""
		update `tabBooks Pos Closing Shift` closing
		join `tabBooks Pos Opening Shift` opening on opening.name = closing.opening_shift
		set closing.pos_profile = opening.pos_profile
		where ifnull(closing.pos_profile, '') = '' and ifnull(opening.pos_profile, '') != ''
		"""
	)


def link_invoices_to_shifts():
	"""Link each POS invoice to the shift whose range holds its `date`, the latest opening first, so a
	sale inside two ranges goes to the later shift (AC-14). Ends are included, as the old `between`."""
	for shift in shift_ranges():
		conditions = "and invoice.date <= %(end)s" if shift.end_date else ""
		names = frappe.db.sql_list(
			f"""
			select invoice.name from `tabBooks Sales Invoice` invoice
			where invoice.is_pos = 1 and invoice.docstatus = 1
				and ifnull(invoice.pos_opening_shift, '') = ''
				and invoice.date >= %(start)s {conditions}
			""",
			{"start": shift.start_date, "end": shift.end_date},
		)
		for batch in create_batch(names, BATCH_SIZE):
			frappe.db.sql(
				"""
				update `tabBooks Sales Invoice`
				set pos_opening_shift = %(shift)s, pos_profile = %(profile)s
				where name in %(names)s and ifnull(pos_opening_shift, '') = ''
				""",
				{"shift": shift.name, "profile": shift.pos_profile, "names": tuple(batch)},
			)


def shift_ranges():
	"""Submitted opening shifts, latest first, each ending at its submitted close (none while open)."""
	return frappe.db.sql(
		"""
		select opening.name, opening.pos_profile, opening.opening_date as start_date,
			closing.closing_date as end_date
		from `tabBooks Pos Opening Shift` opening
		left join `tabBooks Pos Closing Shift` closing
			on closing.opening_shift = opening.name and closing.docstatus = 1
		where opening.docstatus = 1
		order by opening.opening_date desc, opening.creation desc
		""",
		as_dict=True,
	)
