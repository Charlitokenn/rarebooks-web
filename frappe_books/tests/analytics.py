"""For the analytics browser tests (spec 0027): `bench execute` these to turn PostHog on or off.

The test key is never sent anywhere: the browser test catches every request to a PostHog host.
"""

import frappe
from frappe.installer import update_site_config

TEST_ANALYTICS_CONFIG = {
	"books_posthog_key": "phc_browser_test",
	"books_posthog_salt": "browser-test-salt-0123456789abcdef",
}


def turn_analytics_on():
	"""Test keys in this site's own config, and the shop's opt out left on. The site must be hosted too
	(`subscription.set_hosted_phase`)."""
	for key, value in TEST_ANALYTICS_CONFIG.items():
		update_site_config(key, value)
	frappe.db.set_single_value("Books System Settings", "share_usage_analytics", 1)
	# The boot is cached per user, so drop it for the next page load.
	frappe.clear_cache()


def turn_analytics_off():
	for key in TEST_ANALYTICS_CONFIG:
		update_site_config(key, "None")
	frappe.clear_cache()
