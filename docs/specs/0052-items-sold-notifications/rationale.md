# Rationale: 0052. Items sold notifications

The decision record behind [index.md](index.md). You don't need it to build or check the feature.

## Context

Push notifications (spec 0026) tell an owner that money came in: "{party} paid {amount}", once per POS sale. They do not say what was sold, what is left, or what discount the cashier gave. An owner away from the shop has to open /books to find out, and hears about stock only when an item reaches its reorder level.

Forces on the design:

- **Pictures.** Chrome, Edge, Opera and Samsung Internet show a large picture in a notification. Safari on iPhone, iPad and Mac shows neither a large picture nor a custom icon, and Firefox shows only the icon. macOS system notifications show no large picture in any browser. A web page can't change this.
- **Item pictures are private files**, often several megabytes straight from a phone camera.
- **Payload size.** A push message holds at most 4096 bytes, so a picture can't travel inside it.
- **Checkout speed.** Adding up an item's stock with a locking read during checkout would make two tills selling the same item wait for each other.
- **Volume.** One sale can hold 30 items, sent to every manager on every device.

## Options considered

### Option 1: Extend the current push path, and let the service worker load a small private copy (chosen)

A job after the sale builds the item pushes. Each carries the address of a small picture on the shop's own site, which the service worker (the script that shows pushes) loads with the user's sign in.

**Pros**:
- Reuses the devices, recipients, languages, sending and logging of spec 0026.
- Checkout gains no lock and no slow work.
- Nothing private becomes public.

**Cons**:
- No picture once the sign in has expired.
- One new address on the server that makes pictures.

### Option 2: Fix in place, inside the checkout

Build every message in the submit, as today's payment push does.

**Pros**:
- The stock count is exact at the moment of the sale.
- One job fewer.

**Cons**:
- Adds up the stock of every item in the cart during checkout, with locks if the count must be exact, so busy tills wait or fail.
- Preparing pictures there would slow the sale down.

### Option 3: Public picture copies in the push

Give each item a public copy, as the online store does, and put its address in the push.

**Pros**:
- Simplest for the device, and works with an expired sign in.

**Cons**:
- Makes public the pictures of items the shop never published.
- Needs copies stored and cleaned up for every item.

### Option 4: One push per sale that lists the items

**Pros**:
- The fewest notifications.

**Cons**:
- Room for one picture and about one line of text, which is what you asked to get away from.

## Rationale

Most of what this needs exists: devices, recipients, languages, the sender and its logs. What is new is per item content and a picture. Both are heavy for a checkout and neither has to be exact to the second, so they belong in a job after the sale is saved. The cost is that the stock count can already include a sale made in the same moment, which is still true when you read it.

The picture is loaded by the worker, not simply named in the notification, because the worker can then check the answer and fall back to the RareBooks icon. A browser given a picture address that fails shows a blank or default icon. Loading with the user's sign in keeps private pictures private, at the price of no picture after the sign in expires.

The limit of 5, and the total that doubles as the summary, keep a big sale to 6 notifications. The total stays on the path it uses today, apart from the item job, so an error in the new code can't take the payment notification with it, except for a sale of one item, where the item push replaces it.
