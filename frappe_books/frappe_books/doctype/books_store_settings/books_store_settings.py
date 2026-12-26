# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import re
from urllib.parse import urlsplit, urlunsplit

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, cstr, flt, validate_email_address

from frappe_books.accounting.money import company_currency
from frappe_books.permissions import check_preview_permission
from frappe_books.store import ads, catalogue, images, sharing
from frappe_books.store import settings as store_settings

HOLD_HOURS = (1, 336)
INSTRUCTIONS_LENGTH = 500
ADDRESS_LENGTH = 500
URL_LENGTH = 500
POLICY_LENGTH = 5000
# Frappe checks a Data field's length only for tables, not for a single, so these are checked here.
TEXT_LENGTHS = {
	"store_name": 140,
	"store_tagline": 140,
	"contact_address": ADDRESS_LENGTH,
	"instagram_url": URL_LENGTH,
	"tiktok_url": URL_LENGTH,
	"facebook_url": URL_LENGTH,
	"delivery_policy": POLICY_LENGTH,
	"return_policy": POLICY_LENGTH,
	"privacy_policy": POLICY_LENGTH,
}
IMAGE_FIELDS = ("logo", "banner")
TEXT_FIELDTYPES = ("Data", "Small Text", "Color", "Attach Image")
# White text on the brand colour must stay readable: WCAG AA for normal text (AC-10).
MIN_CONTRAST = 4.5
# The links a buyer follows from the store footer, and the sites each may point at (AC-14).
SOCIAL_HOSTS = {
	"instagram_url": "instagram.com",
	"tiktok_url": "tiktok.com",
	"facebook_url": "facebook.com",
}
# What a WhatsApp number may be written with; stored as the digits alone (AC-14).
PHONE_PUNCTUATION = re.compile(r"[\s\-()]")


class BooksStoreSettings(Document):
	"""The online store's setup (spec 0040). Only Books Manager and System Manager read or write it (AC-1)."""

	@property
	def store_url(self) -> str:
		"""Where buyers open the store, worked out on every read and never stored (AC-19)."""
		return store_settings.store_url()

	def update_single(self, d):
		# Frappe writes a single's virtual fields with the rest, so a stored copy would go stale (AC-19).
		d.pop("store_url", None)
		super().update_single(d)

	@frappe.whitelist()
	def preview(self):
		"""Fill the name, logo and privacy text for a store never saved, where they are empty (AC-11).

		Reads `prefilled` from the database, since the screen doesn't send it. The first save stores the
		values, so they never follow Print Settings or a language change again.
		"""
		check_preview_permission(self)
		if frappe.db.get_single_value(self.doctype, "prefilled"):
			return
		print_settings = frappe.db.get_singles_dict("Books Print Settings")
		if not (self.store_name or "").strip():
			self.store_name = print_settings.get("company_name")
		if not self.logo:
			# The private upload; the save makes its public copy (AC-9).
			logo = print_settings.get("logo")
			# One the store can't show would refuse a save over an image the Manager never picked.
			self.logo = logo if images.is_usable(logo) else None
		if not (self.privacy_policy or "").strip():
			self.privacy_policy = store_settings.default_privacy_policy()

	def validate(self):
		# A sent address is ignored: left in place, Frappe's URL check would judge it (AC-19).
		self.__dict__.pop("store_url", None)
		self.prefilled = 1
		self.cast_values()
		self.set_ever_opened()
		self.validate_hold_hours()
		self.validate_payment_options()
		self.validate_pickup_points()
		self.validate_brand_color()
		self.validate_delivery_fee()
		self.validate_pickup_locations()
		self.validate_delivery_fee_item()
		self.validate_price_list()
		self.validate_contact()
		self.validate_ad_tracking()
		for fieldname, limit in TEXT_LENGTHS.items():
			check_length(self, fieldname, limit)
		if self.store_enabled:
			self.validate_turn_on()
		# Last, so a check above that refuses the save never leaves a public copy behind (AC-9).
		self.set_public_images()
		sharing.keep_stored_fields(self)

	def on_update(self):
		catalogue.clear_catalogue()
		sharing.queue_for(self)
		if self.flags.first_opened:
			# Each user's kept boot says the store never opened (spec 0045 AC-20).
			frappe.db.after_commit.add(frappe.clear_cache)
		# Frappe remembers a 404 by its URL before it asks the store, so a store page visited before the store
		# first opened would stay missing (spec 0041 AC-2).
		frappe.db.after_commit.add(lambda: frappe.cache.delete_value("website_404"))

	def set_ever_opened(self):
		"""Once on, the root address belongs to the store for good, closed page included (spec 0041 AC-3).

		Worked out from the stored value, so nothing a client sends can set or clear it.
		"""
		stored = frappe.db.get_singles_dict(self.doctype).get("store_ever_opened")
		self.store_ever_opened = 1 if self.store_enabled or cint(stored) else 0
		self.flags.first_opened = self.store_ever_opened and not cint(stored)

	def cast_values(self):
		"""An API caller may send numbers and checks as text, or text as a number; Frappe casts neither
		before `validate`, and "0" would read as on."""
		for doc in (self, *self.get_all_children()):
			doc._fix_numeric_types()
			for df in doc.meta.get("fields", {"fieldtype": ("in", TEXT_FIELDTYPES)}):
				value = doc.get(df.fieldname)
				if value is not None and not isinstance(value, str):
					doc.set(df.fieldname, cstr(value))

	def kept_while_turning_off(self, *fieldnames, row=None) -> bool:
		"""Whether this save turns the store off and leaves `fieldnames` as they were, on `row` when given.

		A record changed since the last save must never keep the store open, so these values are checked
		again on the next save; one picked in this save is still checked (AC-3).
		"""
		before = self.get_doc_before_save()
		if not (before and before.store_enabled and not self.store_enabled):
			return False
		doc = self
		if row:
			doc = row
			before = next((old for old in before.get(row.parentfield) if old.name == row.name), None)
		return bool(before) and all(
			(before.get(fieldname) or None) == (doc.get(fieldname) or None) for fieldname in fieldnames
		)

	def validate_brand_color(self):
		"""Stored as lowercase `#rrggbb`, dark enough for white text on it (AC-10). Empty means the default."""
		value = (self.brand_color or "").strip()
		if not value:
			self.brand_color = None
			return
		color = normalize_color(value)
		if not color:
			frappe.throw(_("{0} must be a colour like #1f2937.").format(self.label("brand_color")))
		if contrast_with_white(color) < MIN_CONTRAST:
			frappe.throw(_("Pick a darker colour so white text on it stays readable."))
		self.brand_color = color

	def validate_delivery_fee(self):
		"""A fee is 0 or more, and names the item it is billed as (AC-12)."""
		if flt(self.delivery_fee) < 0:
			frappe.throw(_("{0} can't be below 0.").format(self.label("delivery_fee")))
		if not (self.offer_delivery and flt(self.delivery_fee) > 0):
			return
		if not self.delivery_fee_item:
			frappe.throw(_("Pick the item the {0} is billed as.").format(self.label("delivery_fee")))

	def validate_delivery_fee_item(self):
		"""The fee is billed as a sold service item with no stock (AC-12)."""
		if not (self.offer_delivery and flt(self.delivery_fee) > 0):
			return
		if self.kept_while_turning_off("offer_delivery", "delivery_fee_item"):
			return
		item = frappe.db.get_value(
			"Books Item", self.delivery_fee_item, ["item_type", "item_usage", "track_item"], as_dict=True
		)
		if not item:
			return  # Frappe's link check names the missing item.
		if item.item_type != "Service" or item.item_usage not in ("Sales", "Both"):
			frappe.throw(
				_("{0} must be a service item that is sold.").format(self.label("delivery_fee_item"))
			)
		if item.track_item:
			frappe.throw(
				_("{0} must not track stock, since a delivery fee has none.").format(
					self.label("delivery_fee_item")
				)
			)

	def validate_price_list(self):
		"""A newly picked list must be enabled and for sales; one disabled since only warns (AC-16)."""
		if not (self.price_list and store_settings.price_lists_on()):
			return
		if self.kept_while_turning_off("price_list"):
			return
		price_list = frappe.db.get_value(
			"Books Price List", self.price_list, ["is_enabled", "is_sales"], as_dict=True
		)
		if not price_list:
			return  # Frappe's link check names the missing list.
		before = self.get_doc_before_save()
		newly_picked = not before or before.price_list != self.price_list
		if not price_list.is_sales:
			frappe.throw(_("Price List {0} is not for {1}.").format(self.price_list, _("Sales")))
		if price_list.is_enabled:
			return
		if newly_picked:
			frappe.throw(_("Price List {0} is disabled.").format(self.price_list))
		frappe.msgprint(
			_("Price list {0} is disabled, so the store shows item rates.").format(self.price_list),
			indicator="orange",
		)

	def validate_contact(self):
		"""Buyers reach the shop from these, so each must work as typed into WhatsApp or a browser (AC-14)."""
		self.whatsapp_number = whatsapp_digits(self.whatsapp_number)
		if self.whatsapp_number and not re.fullmatch(r"[1-9][0-9]{7,14}", self.whatsapp_number):
			frappe.throw(_("Enter the number with its country code, for example 255712345678."))
		self.email = (self.email or "").strip() or None
		# One plain address: Frappe's own check also takes a list, or a name with `<address>`.
		if self.email and (re.search(r"[,<>]", self.email) or not validate_email_address(self.email)):
			frappe.throw(_("{0} is not a valid email address.").format(self.email))
		for fieldname, site in SOCIAL_HOSTS.items():
			value = (self.get(fieldname) or "").strip()
			if not value:
				self.set(fieldname, None)
				continue
			url = social_url(value, site)
			if not url:
				frappe.throw(
					_("{0} must be a link to your page on {1}, like https://{1}/yourshop.").format(
						self.label(fieldname), site
					)
				)
			self.set(fieldname, url)

	def validate_ad_tracking(self):
		"""Only a pixel's id is stored, never the code it was pasted in (spec 0046 AC-2). With a network that doesn't
		take the shop's currency, a missing dollar rate only warns (AC-3)."""
		for key, network in ads.NETWORKS.items():
			if self.kept_while_turning_off(network.field):
				continue
			pixel = ads.read_id(key, self.get(network.field))
			if pixel is None:
				frappe.throw(
					_(
						"We couldn't find a pixel ID in {0}. Copy the ID from Events Manager in your ad account."
					).format(self.label(network.field))
				)
			self.set(network.field, pixel or None)
		if flt(self.usd_rate) < 0:
			frappe.throw(_("{0} can't be below 0.").format(self.label("usd_rate")))
		if flt(self.usd_rate):
			return
		currency = company_currency() if ads.checked_ids(self) else None
		unsure = [key for key in ads.checked_ids(self) if not ads.takes_currency(key, currency)]
		if unsure:
			frappe.msgprint(
				_("{0} may not take {1}. Fill in {2} so your ad reports show amounts.").format(
					ads.names_of(unsure), currency, self.label("usd_rate")
				),
				indicator="orange",
			)

	def set_public_images(self):
		"""`logo` and `banner` hold a public copy's URL, made when the value changes (AC-9)."""
		before = self.get_doc_before_save()
		for fieldname in IMAGE_FIELDS:
			if before and before.get(fieldname) == self.get(fieldname):
				continue
			self.set(fieldname, images.public_url(self, self.get(fieldname), self.label(fieldname)))

	def validate_hold_hours(self):
		low, high = HOLD_HOURS
		if not low <= (self.hold_hours or 0) <= high:
			frappe.throw(
				_("{0} must be a whole number from {1} to {2}.").format(self.label("hold_hours"), low, high)
			)

	def validate_payment_options(self):
		"""Each option is complete and named once; pay on delivery says how it is recorded (AC-13)."""
		check_unique_labels(self.payment_options, _("Payment option {0} is listed more than once."))
		for row in self.payment_options:
			check_length(row, "instructions", INSTRUCTIONS_LENGTH)
		if self.pay_on_delivery and not self.pay_on_delivery_method:
			frappe.throw(
				_("{0} is needed while {1} is on.").format(
					self.label("pay_on_delivery_method"), self.label("pay_on_delivery")
				)
			)

	def validate_pickup_points(self):
		"""Buyer facing names once each, and each location at most once (AC-23)."""
		check_unique_labels(self.pickup_points, _("Pickup point {0} is listed more than once."))
		locations = set()
		for row in self.pickup_points:
			check_length(row, "address", ADDRESS_LENGTH)
			if row.location and row.location in locations:
				frappe.throw(_("Location {0} is used by more than one pickup point.").format(row.location))
			locations.add(row.location)

	def validate_pickup_locations(self):
		"""With inventory on, each point a buyer can pick says where its stock is (AC-23)."""
		if not (self.offer_pickup and inventory_on()):
			return
		for row in self.pickup_points:
			# With no label to name the row by, Frappe's required field check refuses it instead.
			if row.enabled and row.label and not row.location:
				if self.kept_while_turning_off("offer_pickup") and self.kept_while_turning_off(
					"enabled", "location", row=row
				):
					continue
				frappe.throw(
					_("Pickup point {0} needs a location, so its orders know where their stock is.").format(
						row.label
					)
				)

	def validate_turn_on(self):
		"""The store can't open without what a buyer needs to order (AC-3). Turning it off is always allowed."""
		for fieldname in ("store_name", "whatsapp_number"):
			if not (self.get(fieldname) or "").strip():
				frappe.throw(self.needed(fieldname))
		paid_online = any(row.enabled for row in self.payment_options)
		if not paid_online and not (self.pay_on_delivery and self.pay_on_delivery_method):
			frappe.throw(
				_("Add a payment option or turn on {0} before turning the store on.").format(
					self.label("pay_on_delivery")
				)
			)
		if not (self.offer_delivery or self.offer_pickup):
			frappe.throw(
				_("Turn on {0} or {1} before turning the store on.").format(
					self.label("offer_delivery"), self.label("offer_pickup")
				)
			)
		if self.offer_delivery and inventory_on() and not self.delivery_location:
			frappe.throw(self.needed("delivery_location"))
		if self.offer_pickup and not any(row.enabled for row in self.pickup_points):
			frappe.throw(
				_("Add an enabled pickup point, or turn off {0}.").format(self.label("offer_pickup"))
			)

	def label(self, fieldname):
		return _(self.meta.get_label(fieldname))

	def needed(self, fieldname):
		return _("{0} is needed to turn the store on.").format(self.label(fieldname))


def normalize_color(value: str) -> str | None:
	"""`#rgb` or `#rrggbb` as lowercase `#rrggbb`; None for anything else, `rgba(...)` included."""
	match = re.fullmatch(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})", value)
	if not match:
		return None
	digits = match.group(1).lower()
	if len(digits) == 3:
		digits = "".join(digit * 2 for digit in digits)
	return f"#{digits}"


def contrast_with_white(color: str) -> float:
	"""The WCAG contrast ratio of white against `#rrggbb`, from its relative luminance."""

	def channel(hex_pair: str) -> float:
		value = int(hex_pair, 16) / 255
		return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4

	red, green, blue = (channel(color[i : i + 2]) for i in (1, 3, 5))
	luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
	return 1.05 / (luminance + 0.05)


def whatsapp_digits(value: str | None) -> str | None:
	"""Spaces, dashes, brackets and one leading plus dropped, the way a buyer's phone reads the number."""
	value = PHONE_PUNCTUATION.sub("", value or "")
	return value.removeprefix("+") or None


def social_url(value: str, site: str) -> str | None:
	"""`https://` on `site` or `www.site` with a path, host lowercased; None for anything else (AC-14).

	The whole host part is compared, so a user name or port (`site@evil.com`, `site:8080`) is refused.
	"""
	if "://" not in value:
		value = f"https://{value}"
	try:
		parts = urlsplit(value)
	except ValueError:
		return None
	host = parts.netloc.lower()
	if parts.scheme.lower() not in ("http", "https") or host not in (site, f"www.{site}"):
		return None
	if parts.path.strip("/") == "":
		return None
	return urlunsplit(("https", host, parts.path, parts.query, parts.fragment))


def inventory_on() -> bool:
	"""Stock is tracked, so delivery and pickup need a location to hold stock at (AC-3, AC-17)."""
	return bool(frappe.db.get_single_value("Books Accounting Settings", "enable_inventory"))


def check_unique_labels(rows, message):
	"""Labels are what buyers pick by, so two that differ only in case or outer spaces are refused.

	This runs before Frappe's required field check, which names each row whose label is missing.
	"""
	seen = set()
	for row in rows:
		key = (row.label or "").strip().casefold()
		if not key:
			continue
		if key in seen:
			frappe.throw(message.format(row.label.strip()))
		seen.add(key)


def check_length(row, fieldname, limit):
	if len(row.get(fieldname) or "") > limit:
		label = _(row.meta.get_label(fieldname))
		frappe.throw(_("{0} can be at most {1} characters.").format(label, limit))
