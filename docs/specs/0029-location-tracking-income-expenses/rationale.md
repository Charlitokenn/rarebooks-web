# 0029. Location tracking for income and expenses: rationale

The decision record behind [index.md](index.md). `/develop` builds from index.md and can skip this file.

## Context

Slice 16 turns RareBooks into a multi location shop: spec 0028 gave each POS profile its own location, counter cash and shift, and stock is already tracked per Books Location. Money is not. `Books Ledger Entry` has `account`, `party`, `voucher_type` and `voucher_no` but no location. Its five writers (`LedgerPosting` from expenses, journal entries, payments, invoices through payment and stock posting) know nothing about one. Sales Invoice, Purchase Invoice, Expense, Payment and Journal Entry have no location field. Only a POS invoice knows one, through its profile.

An owner with two shops therefore gets one P&L for both and can't tell which shop pays its way. The scope (feature 30) asks for P&L, the sales and purchase lists and their reports to filter by one location or all. The balance sheet stays combined, because shared bank accounts, payables and capital don't belong to one shop. A user should see only the locations they are allowed to.

The forces: reports must keep reading through `frappe.get_list` with read rights applied (no raw SQL, no `ignore_permissions`). Business rules live in the Python controllers. Most sites have one shop and must not get extra steps. History already exists without a location. And income and expense come from several paths, some of them indirect: COGS from stock postings, write offs from payments, cash differences from the POS close journal.

If nothing is decided, each report would invent its own way to guess a location from the voucher, and the numbers would disagree between screens.

## Options considered

### What a location is

**Option A: Reuse Books Location.** The shop is the Books Location its POS profile and stock already use. *Pros*: no new doctype; POS invoices and stock already know it; one word for one thing. *Cons*: a shop with a storeroom and a floor as two stock locations reports as two P&L locations.

**Option B: A new Books Branch that groups locations.** *Pros*: handles several stock locations per shop cleanly. *Cons*: a new doctype, a link on Books Location, and a mapping step in every posting and report, for a case no current site has.

**Option C: Books Location with a "reports under" parent.** *Pros*: no new doctype; a storeroom rolls up into its shop. *Cons*: a two level lookup on every posting, and a tree to keep valid.

### Where the location is recorded

**Option 1: A `location` column on every ledger row, stamped at posting (chosen).** *Pros*: reports filter one indexed column with `get_list`; User Permissions apply to the ledger directly; per row values make journal splits and per stock location COGS exact. *Cons*: a backfill for history; every ledger writer must pass it.

**Option 2: Derive it at report time from the voucher.** Join each ledger row to its document's location. *Pros*: no ledger change and no backfill of the ledger. *Cons*: five voucher types with different shapes, journal splits impossible, stock postings with no single answer, and `get_list` can't express the join with permissions applied.

**Option 3: Only income and expense rows carry it.** *Pros*: exactly the scope's words. *Cons*: a root type lookup at posting, and a second backfill when a per location balance sheet comes.

### Access

**Option X: Frappe User Permissions on Books Location (chosen), set from a Users table on the location.** *Pros*: every list, form and `get_list` report is filtered by Frappe itself, now and for future reports; "is default" gives the user's default. *Cons*: it reaches every doctype linking a location (POS profiles, stock); empty links stay visible unless hidden by a hook.

**Option Y: Our own Users table checked in code**, as spec 0028 did for POS profiles. *Pros*: precise, no cascade. *Cons*: every report, list and dashboard query must remember the check, and lists aren't filtered for free.

**Option Z: Follow POS profile users.** *Pros*: no new setup. *Cons*: back office users without a profile get nothing or everything, and reporting is tied to the POS.

## Rationale

Option A with Option 1 and Option X. The engineer chose each in the design conversation, and they fit the forces above.

Reusing Books Location keeps one meaning of "location" across stock, POS and money. Spec 0028 already made "one profile, one location, one shop" the model, so a sale's income, its COGS and its stock all point at the same record with no mapping. The storeroom case is real but hypothetical today. The switch (AC-1) means a site with Shop plus Storeroom isn't forced into tracking.

Stamping the ledger is the only option that keeps reports on plain `get_list` filters with read rights applied, which is a project rule. Stamping every row, not only income and expense, costs nothing extra at posting time, removes a root type lookup, and means the deferred balance sheet per location needs no second migration. Header level location on invoices, expenses and payments keeps data entry to one field. The journal entry is the one place where per row matters (shared rent), so it alone goes per row. Stock postings split by the stock ledger's own location, so COGS follows the goods. Transfers net to zero and still post nothing, as today.

Spec 0028 rejected User Permissions for POS profiles because of their cascade and because "no rows means everything" didn't fit a default counter. Here those same properties are what we want. Hiding other shops' stock moves from a shop manager is the intent, and an owner with no rows seeing everything is right. The remaining gap, empty location rows showing to limited users, is closed by a narrow permission query hook instead of site wide strict permissions, which would hide unrelated empty links. Refusing the Balance Sheet and Trial Balance to limited users avoids a balance sheet that silently doesn't balance, without breaking the no `ignore_permissions` rule.

The switch, off by default, is the guard for the many one shop sites. POS and stock values are stamped even when it is off, because they are always known, so turning it on later has a fuller history. The backfill runs only when tracking is turned on, not at upgrade. Stamping a one shop site's whole history with its only location at upgrade would put it at that shop for good, with no trace that nobody chose it, once a second shop is added.

A cross check on a second model found 17 gaps in the first draft, for example the empty location hooks hiding a limited user's own documents while tracking was off, lists of child row doctypes leaking past User Permissions, and a backfill that could not split old stock postings. All were resolved with the engineer before acceptance.
