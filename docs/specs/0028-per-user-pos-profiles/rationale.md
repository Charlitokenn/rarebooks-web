# 0028. Per user POS profiles: rationale

The decision record behind [index.md](index.md). `/develop` builds from index.md and can skip this file.

## Context

A shop with two locations wants each counter to sell from its own stock and count its own cash. In version 16 the POS profile is one Link field on Books Pos Settings, a Single DocType (one record for the whole site). Every POS read goes through it: the stock location (`inventory/invoice_transfer.py` `_pos_location`), the POS customer (`commerce/pos.py` `pos_customer`), the pricing switches (`commerce/pricing.py` `pos_setting`), the print template (`PrintView.vue`) and the frontend's `getPOSProfile`. Whatever a manager sets there applies to every user at once.

Shifts are global as well. `open_shift_name()` returns the one submitted opening shift with no submitted closing shift, and `before_submit` on the opening shift refuses a second one. The counter cash account is one POS Settings field, used by both shift journals and by `counter_payment_account` for every cash sale. The close finds its sales by time window (`transacted_amounts(opening_date, closing_date)`), not by any link. If two counters were open at once, each close would count the other's sales.

Stock per location already works: every Books Stock Ledger Entry has a `location`, and the stock reports filter by it. What's missing is a way for each user to get their own profile (and so their own location), for shifts and cash to be kept per counter, and for each POS invoice to record where it was sold. Feature 30 (location tracking for income and expenses) needs that last part as its source of location for POS sales.

The constraints: Frappe 16 on MariaDB, business rules in the Python controllers and checked on the server (AGENTS.md), the three Books roles unchanged, and existing one counter sites must keep working with no setup after the upgrade. The POS runs on shared shop tablets as well as personal phones.

## Options considered

### Option 1: Users table on the profile, shifts keyed by profile, invoices linked to their shift

A Books Pos Profile User child table lists who may use each profile. The server works out the allowed profiles per request (listed ones, else the POS Settings default, all for managers). Opening shifts carry `pos_profile` and the counter account they used; invoices carry `pos_profile` and `pos_opening_shift`, and the close counts by that link.

**Pros**:
- Managed in /books on the profile form, where the profile's other settings already live.
- One query answers "may this user use this profile", so the server check is cheap and explicit.
- Linking invoices to their shift makes the close exact even with several counters open.
- Fully backward compatible: no listed users means today's behavior.

**Cons**:
- Every POS code path must take a profile, a wide (if shallow) change.
- A backfill patch is needed to link old invoices to shifts.

### Option 2: Frappe User Permissions on Books Pos Profile

Use Frappe's built in User Permission rows to limit which profiles each user sees; the allowed list is whatever `frappe.get_list` returns.

**Pros**:
- No new DocType; Frappe enforces it on reads and links automatically.

**Cons**:
- Managed in Desk, not /books, so shop owners would need a second UI.
- It also hides those profiles from the user everywhere (reports, print), and User Permissions on one DocType cascade to linked documents in ways that are hard to predict.
- "Unlisted users use the default" doesn't fit: a user with no User Permission sees every profile.

### Option 3: One default profile field per user

Store a single POS profile against each user (on User, or a small Books user settings record).

**Pros**:
- The simplest model, with no picker.

**Cons**:
- A cashier who covers either shop needs a manager to change their profile each time.
- It doesn't help with shifts or cash on its own; those changes are needed anyway.

### Option 4: Profile plus date range for the close

Keep Option 1's assignment, but store only `pos_profile` on invoices and filter today's time window by profile.

**Pros**:
- No shift link field and a lighter patch.

**Cons**:
- A sale submitted near a shift boundary (clock skew, a slow request) still lands in the wrong shift.
- Two code paths for "which sales belong to this shift" would linger.

## Rationale

Option 1 is chosen because it puts the rule where the business rule belongs (the server, per AGENTS.md) and the setting where the manager already works (the profile form in /books). Option 2 enforces access well but fights the "default for unlisted users" requirement and drags managers into Desk. Option 3 fails the cashier who works at either shop, which you confirmed is a real case.

The exact shift link (over Option 4) matters because the whole point of this feature is several counters open at once. A time window is only correct when one counter is open at a time; once two overlap, filtering by profile helps, but a boundary sale can still be miscounted, and money reconciliation is the one place that error isn't acceptable. Storing the counter cash account on the opening shift follows the same logic: the close must credit exactly what the open debited, even if someone edits the profile (AC-12 blocks that too, as a second guard).

The device remembered pick (over saving it on the server per user) fits shared shop tablets: the tablet stays on its shop whoever logs in. The server still checks every write, so the client choice is a convenience, not a trust boundary. Returns under the refunding till and drafts kept on their own profile both follow "cash and stock move where the till is", which keeps each shift's count honest.

Recommended details decided while writing (you can override any):
- Managers are "users with write on Books Pos Settings", reusing the test `is_held_to_pos_limits` already uses (runner up: a role check on Books Manager, which would miss System Manager).
- The Users table stays editable during an open shift (only location and cash account are frozen), so a cashier can be added mid day. During the interview the model table listed the Users table as frozen too; that was relaxed here because removing or adding a user can't corrupt a shift count, and the server check catches a removed user at once.
- The current pick is stored per user in the browser (`books:pos-profile:<user>`), so two people sharing a browser don't inherit each other's profile.
- The profile helpers live in a new `commerce/pos_profiles.py`, keeping `commerce/pos.py` about shifts and cash (runner up: grow `pos.py`).

## Evidence: where the single profile is read today

| Place | What it reads |
|---|---|
| `commerce/pos.py` `pos_customer`, `counter_cash_account`, `lock_pos_settings`, `open_shift_name`, `transacted_amounts` | Settings profile, Settings cash account, the one open shift, sales by time window |
| `commerce/pricing.py` `pos_setting` | Profile, else Settings, for pricing switches |
| `inventory/invoice_transfer.py` `_pos_location` | Profile `inventory`, else Settings |
| `accounting/invoice.py` `_populate_pos_defaults` | POS customer and Settings `default_account` |
| `accounting/payment.py` `_default_payment_account` | Counter cash account for POS cash |
| `books_pos_opening_shift.py`, `books_pos_closing_shift.py` | Lock, one open shift, Settings cash and write off accounts |
| `books_sales_invoice.py` `before_submit` | "Open a POS shift" check |
| `books_inventory_settings.py` | Blocks turning POS off while the shift is open |
| `frontend/src/utils/posSetup.ts`, `POS.vue`, `PrintView.vue` | `fyo.singles.POSSettings.pos_profile` |
