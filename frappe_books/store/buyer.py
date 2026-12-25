"""Who is ordering: the details typed at checkout, their phone number, and their customer record
(spec 0044 AC-4, AC-5, AC-12).
"""

import re
import unicodedata

import frappe
import phonenumbers
from frappe import _
from phonenumbers import PhoneNumberFormat, PhoneNumberType

from frappe_books.settings import company_country

PARTY = "Books Party"
# The end of a number that is the same however it is written: with a 0, with the country code, or with spaces.
MATCHED_DIGITS = 7
# The fields that keep their line breaks.
LONG_FIELDS = ("directions", "note")
FIELDS = ("name", "phone", "second_phone", "area", *LONG_FIELDS)
NAME_LENGTH = (2, 100)
AREA_LENGTH = (3, 200)
DIRECTIONS_LENGTH = 300
NOTE_LENGTH = 500
# No field may be near this long, so a longer text is refused as it is and never read through.
MAX_TYPED = 5000


def read_buyer(typed: dict, is_delivery: bool) -> tuple[dict, dict[str, str]]:
	"""What the buyer typed, cleaned, and a message for each field that can't be used (AC-4)."""
	buyer = {field: _clean(typed.get(field), field in LONG_FIELDS) for field in FIELDS}
	errors = {}
	region = shop_region()

	shortest, longest = NAME_LENGTH
	if len(buyer["name"]) < shortest:
		errors["name"] = _("Enter your name.")
	elif len(buyer["name"]) > longest:
		errors["name"] = _too_long(longest)

	for field in ("phone", "second_phone"):
		number = read_phone(buyer[field], region)
		if not number and (buyer[field] or field == "phone"):
			errors[field] = _phone_message(buyer[field], region)
		buyer[field] = number

	if is_delivery:
		shortest, longest = AREA_LENGTH
		if len(buyer["area"]) < shortest:
			errors["area"] = _("Tell us where to deliver.")
		elif len(buyer["area"]) > longest:
			errors["area"] = _too_long(longest)
		if len(buyer["directions"]) > DIRECTIONS_LENGTH:
			errors["directions"] = _too_long(DIRECTIONS_LENGTH)
	else:
		buyer["area"] = buyer["directions"] = ""
	if len(buyer["note"]) > NOTE_LENGTH:
		errors["note"] = _too_long(NOTE_LENGTH)
	return buyer, errors


def shop_region() -> str | None:
	"""The shop's country as `phonenumbers` names it, so a number can be typed as people there write it (AC-5)."""
	country = company_country()
	code = ((country and frappe.db.get_value("Country", country, "code")) or "").upper()
	return code if code in phonenumbers.SUPPORTED_REGIONS else None


def read_phone(text: str | None, region: str | None) -> str | None:
	"""`text` as an E.164 number such as `+255712345678`; None when it can't be one (AC-5).

	Only the length and a left over 0 are checked: number ranges change, and a new one must not turn a buyer
	away.
	"""
	text = (text or "").strip()
	if text.startswith("00"):
		text = f"+{text[2:]}"
	try:
		number = phonenumbers.parse(text, region)
	except phonenumbers.NumberParseException:
		return None
	if not phonenumbers.is_possible_number(number):
		return None
	# Where a number is dialled with a 0 in front, a 0 that is still there means a digit is missing.
	home = phonenumbers.region_code_for_country_code(number.country_code)
	if number.italian_leading_zero and phonenumbers.ndd_prefix_for_region(home, True) == "0":
		return None
	return phonenumbers.format_number(number, PhoneNumberFormat.E164)


def customer_for(name: str, phone: str) -> str:
	"""The customer with this phone number, else a new one named after the buyer (AC-12).

	A record that matches is never changed, and the buyer is told nothing about it.
	"""
	region = shop_region()
	# `phone` is free text on a party, so the database only narrows the list by the last digits.
	parties = frappe.db.sql(
		"""select name, phone from `tabBooks Party`
		where role in ('Customer', 'Both')
			and right(regexp_replace(phone, '[^0-9]', ''), %(length)s) = %(digits)s
		order by creation, name""",
		{"length": MATCHED_DIGITS, "digits": phone.removeprefix("+")[-MATCHED_DIGITS:]},
		as_dict=True,
	)
	for party in parties:
		if read_phone(party.phone, region) == phone:
			return party.name
	customer = frappe.get_doc(
		{"doctype": PARTY, "name": _free_name(name, phone), "role": "Customer", "phone": phone}
	)
	return customer.insert(ignore_permissions=True).name


def _free_name(name: str, phone: str) -> str:
	if not frappe.db.exists(PARTY, name):
		return name
	free = with_phone = f"{name} ({phone})"
	number = 2
	while frappe.db.exists(PARTY, free):
		free = f"{with_phone} {number}"
		number += 1
	return free


def _clean(value, keep_lines: bool) -> str:
	"""Without control characters, half characters no database takes, and `<` and `>`: Frappe rewrites a text
	that looks like HTML, and a name must be stored as it was typed."""
	if not isinstance(value, str):
		return ""
	if len(value) > MAX_TYPED:
		return value
	value = re.sub(r"\r\n?", "\n", value)
	return "".join(
		char
		for char in value
		if char not in "<>"
		and (unicodedata.category(char) not in ("Cc", "Cs") or (keep_lines and char == "\n"))
	).strip()


def _too_long(limit: int) -> str:
	return _("Use at most {0} characters.").format(limit)


def _phone_message(text: str, region: str | None) -> str:
	if region:
		example = phonenumbers.example_number_for_type(region, PhoneNumberType.MOBILE)
		if example:
			return _("Enter a phone number we can reach you on, for example {0}.").format(
				phonenumbers.format_number(example, PhoneNumberFormat.NATIONAL)
			)
	elif not text.startswith(("+", "00")):
		return _("Start the number with + and your country code.")
	return _("Enter a phone number we can reach you on.")
