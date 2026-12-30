"""Push notifications through Firebase Cloud Messaging (spec 0026).

Hooks, the boot and `bench execute` reach these through `frappe_books.notifications.<name>`.
Only `notifications/fcm.py` talks to Google.
"""

from frappe_books.notifications.devices import (
	boot_block,
	delete_stale_devices,
	get_permission_query_conditions,
	has_permission,
	register_device,
	unregister_device,
)
from frappe_books.notifications.events import (
	check_low_stock,
	item_saved,
	notify_low_stock_daily,
	notify_subscription_phase,
	payment_submitted,
	pos_sale_paid,
)
from frappe_books.notifications.item_pictures import item_picture
from frappe_books.notifications.items_sold import (
	online_order_fulfilled,
	pos_sale_submitted,
	send_items_sold,
)
from frappe_books.notifications.online_orders import (
	online_order_paid,
	online_order_placed,
	send_order_paid,
	send_order_placed,
)
from frappe_books.notifications.sending import notify, send_job

__all__ = [
	"boot_block",
	"check_low_stock",
	"delete_stale_devices",
	"get_permission_query_conditions",
	"has_permission",
	"item_picture",
	"item_saved",
	"notify",
	"notify_low_stock_daily",
	"notify_subscription_phase",
	"online_order_fulfilled",
	"online_order_paid",
	"online_order_placed",
	"payment_submitted",
	"pos_sale_paid",
	"pos_sale_submitted",
	"register_device",
	"send_items_sold",
	"send_job",
	"send_order_paid",
	"send_order_placed",
	"unregister_device",
]
