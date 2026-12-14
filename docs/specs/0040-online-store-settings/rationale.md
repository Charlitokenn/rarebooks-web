# 0040. Online store settings: rationale

The decision record behind [index.md](index.md). `/develop` builds from the index; this file explains why.

## Context

Slice 25 gives every hosted shop a public online store on its own address, where guests browse published items, fill a cart and check out without an account. Six features (41 to 45, then 46 to 48) all read settings from one place: whether the store is open, which items are listed, what price to show, how buyers pay, how they receive goods, and what the shop says about delivery, returns and privacy. If that place is vague, each later feature invents its own answer, and the most dangerous gaps are about what a guest may see: a cost price, an income account, a location name or an unpublished item leaking onto a public page.

The data already in Books does not cover the store's needs. Books Payment Method has an account and a type but nothing a buyer can read, such as a Lipa Namba number. Item images upload as private files (frappe-ui's uploader defaults to private), which a guest can't load. Prices may come from the item rate or a price list (spec 0030). Stock is tracked per location, and location tracking (spec 0029) changes how sales post. A hosted site can be locked by the subscription clock (spec 0005), and the shop then can't work orders in Books.

Who may change these settings matters. The scope says only a Books Manager turns the store on and sets it up, and that the server, not only the UI, must refuse everyone else. Books Users can write items today, so a publish flag on the Item needs its own protection. The existing Settings dialog saves every settings single together and then asks to reload, and it was built for short lists of switches, not for a table of payment options and image uploads on a phone.

## Options considered

### Option 1: A new tab in the Settings dialog, with a published items table inside the single

Add Books Store Settings to `SETTINGS_SCHEMAS` as an Online Store tab, and keep the list of published items as a child table in the single.

**Pros**:
- Least new UI: the dialog already renders singles by section, including tables.
- Every store setting, published items included, sits in one record.

**Cons**:
- The dialog saves all singles together and asks to reload; a store setup with uploads and a payment table is cramped on a phone.
- A table of hundreds of items inside one single is slow to load and save, duplicates the Item list, and two Managers editing it overwrite each other.
- Publishing can't be done from the Item list or its filters.

### Option 2: A dedicated Online Store screen for a new single, and a publish flag on Books Item (chosen)

A new single Books Store Settings (with a payment options child table) shown on its own /books screen, plus `show_in_store` at permission level 1 on Books Item with bulk actions on the Item list, plus a small `store` module exposing `store_is_open`, `public_settings` and `store_price`.

**Pros**:
- Scales to large catalogues: publishing is a property of the item, filterable and bulk editable.
- Permission level 1 reuses the mechanism that already keeps item accounts Manager only.
- One function decides "open" (switch plus lock) and one fixed list decides what guests see, so later features can't leak by accident.
- The screen saves on its own, works on a phone, and has room for images and a table.

**Cons**:
- A new screen, route and sidebar entry to build, test and translate.
- Frappe drops a Books User's permission level 1 change quietly instead of raising, so the form must make that field read only to them.

### Option 3: Publish whole item groups

The settings list which item groups are on the store; every sellable item in them is listed.

**Pros**:
- Very fast to set up for a shop already organised in groups.
- No change to Books Item.

**Cons**:
- A single item can't be hidden without moving it to another group, which also changes its tax and reports.
- Feature 41's "only published items" rule becomes a join on groups, easy to get wrong when an item changes group.

## Rationale

The store is a public surface built on private accounting data, so the deciding forces are leak safety and scale, not the amount of UI to build. Option 2 puts the publish decision on the Item, where it scales and where Frappe's permission levels already give Managers sole control, which meets the scope's "permission error from the server" rule with a mechanism the codebase already relies on. Option 1 would make a big catalogue unmanageable and ties the store to the Settings dialog's save everything and reload behaviour. Option 3 is too coarse for shops that want to hide one item.

The two helper functions are the real safety net. `store_is_open` joins the on switch with the subscription lock, so a lapsed shop can't take orders it can't work. `public_settings` is an allow list with a test that pins its keys, so a field added later is private unless someone deliberately makes it public. Payment options carry both buyer text and a private Books Payment Method, because spec 0045 needs an account to record the payment when staff mark an order paid, and Books Payment Method has nowhere to hold buyer instructions.

Two of your choices carry a cost worth naming. Buyers see a total stock figure until they pick a pickup point, then that point's own stock; this keeps the listing simple and makes the promise exact where it matters, at the place the buyer will go, at the cost of a buyer occasionally learning in the cart that their chosen point lacks an item. Pickup points are a table the shop writes rather than every Books Location, so a warehouse stays hidden and each point gets a name buyers recognise. Delivery orders keep one default location staff can change, since the buyer does not care where a parcel starts. Making public copies of images doubles storage for published images, but it never turns a file that may be attached elsewhere (for example to an invoice) public, and it keeps image loads off Python.

