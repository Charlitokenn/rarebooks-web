# 0047. Rationale: Store search engines and link sharing

## Context

Shops sell through links sent on WhatsApp, Instagram and Facebook, and through ads. Today a store page carries only a title, so a shared link shows bare text with no photo or price. Search engines get no description, no product facts and no list of pages.

The forces:
- **Photos are heavy.** An item photo can be up to 5 MB and WebP or PNG. Meta asks for a preview picture under 600 KB, at least 300 pixels wide and no wider than 4 to 1, and warns not to count on anything else.
- **Previews are kept.** Apps hold on to what they drew first, and the store can't change it.
- **One address, several owners.** `/` belongs to Frappe until a shop opens a store, then to the store. Frappe already answers `/robots.txt` and `/sitemap.xml`, without any item.
- **New shops move.** A hosted shop starts on a temporary Frappe Cloud address and moves to its `rarebooks.cc` address later (spec 0038).
- **The store is strict on purpose.** Specs 0041 to 0046 allow one script, no outside file and only public facts. TikTok's file reads whatever a page's tags say.
- **Publishing comes in bulk**, up to 500 items at once, and a save must never fail over a picture nobody asked for.

Without this, the store works only for people who already have a reason to open a link.

## Options considered

### Option 1: The store's renderer draws it all, with one small copy made in the background

Tags, facts, sitemap and robots come from the same code that draws the pages. A job makes one light JPEG for each picture.

**Pros**:
- Always matches what the page shows, from the same values.
- Saves stay fast, and a bad photo can't stop one.

**Cons**:
- Four more fields on two doctypes, and a job to look after.
- For a few seconds after publishing, a link shows the shop's picture.

### Option 2: Tags only, with the full photo

The simplest: add the tags and point them at the photo buyers already see.

**Pros**:
- No new field, job or file.

**Cons**:
- A heavy photo, common from a phone, can give a preview with no picture, which misses the point of the feature.

### Option 3: Make the picture when it is asked for

An address such as `/share/<item>.jpg` shrinks the photo on the first request and keeps the result.

**Pros**:
- No backfill, and nothing is made for items nobody shares.

**Cons**:
- WhatsApp asks once and gives up if it is slow, and the first request is the one that counts.
- Any guest could make the server do heavy work.

### Option 4: Frappe's own tags and sitemap

Turn items into Frappe web pages with its meta tags and sitemap.

**Pros**:
- Less code of our own.

**Cons**:
- Brings back Frappe's page frame, scripts and permission rules that spec 0041 left out, and its sitemap gives today's date to pages that didn't change.

## Rationale

The preview picture decides whether this feature works, and heavy phone photos are the normal case, so Option 2 fails where it matters. Option 3 puts the slow step at the worst moment, in front of an app that won't wait. Making the copy in the background keeps bulk publishing fast, and the marker field lets one job cover saves, old items, crashes and a locked site.

The engineer chose to show the price in both the title and the text, knowing old previews keep an old price, because some apps show only the title. There is no switch for search: an owner who wants a store closes it or opens it, and one more setting would need explaining. Listing waits for the final address so that search engines never learn one that is about to change.

Pages kept out of search are marked with `noindex` and left open to crawlers, since a crawler that is blocked can't read the mark. Sold out items stay listed so a shop keeps its place while it restocks. An item with no price gives no product facts, because Google asks for a price above zero.

An earlier note in spec 0046 asked for the item's name as its product id. That holds, in `productID`: Google's `sku` may not contain spaces, and most item names do.
