# Verify: Store search engines and link sharing · spec 0047 · updated 2026-12-26

_Steps derived from spec 0047 acceptance criteria and its Value sourcing table. `/check verify` runs these; `/test` locks the durable ones._

Before you start: open the store on a site with a queue worker running (the long queue), a banner, a logo, a tagline, a written policy and social links. Have one item with a photo, price, unit and description, one with no price, one sold out and one with no description. Browse the store signed out. For the last group you also need a public staging store, a phone with WhatsApp and Instagram, and a Facebook account.

## UI / manual

- [ ] Open the store, close it, then use its temporary address → only the open store on its final address can be found → AC-1 (findable source)
- [ ] View the source of every kind of page → `noindex` on the closed, search, cart, checkout, order and missing pages, and on no other → AC-2
- [ ] Open an item with `?fbclid=x`, then page 2 of a group → a clean canonical address on the store's own address; page 2 keeps `?page=2` → AC-3 (address source)
- [ ] Look at the preview tags on an item, then close the store and look again → the item's details, then only the shop's name and picture → AC-7
- [ ] Look at an item with a unit, one with no price, one sold out and one with no description → the words match the page, and the tagline fills in for a missing description → AC-8 (price, text and sold out sources)
- [ ] Remove an item's photo, then the shop's banner → the preview uses the shop's picture, then the logo → AC-9 (item and shop picture sources)
- [ ] Upload a sideways phone photo with a place in it, and a see through PNG → the copy is upright, on white, at most 300 KB, holds no place, and the tags give its real size → AC-10 (size source)
- [ ] Publish many items at once, then change one photo → one job runs; the new copy replaces the old one, whose address stops working → AC-11
- [ ] Use a cut off photo → one Error Log entry, no retry, and the page and the save still work → AC-12
- [ ] Delete an item's public photo, then the banner with a logo set → the copy goes offline; the logo's copy takes over → AC-15
- [ ] Compare the facts block of an item and of home with the pages → same price, currency, stock, picture, logo and social links; an item with no price has only its trail → AC-16 (price, currency, picture, logo and social sources)
- [ ] Name an item with `</script>` in it → nothing runs and the page draws as before → AC-17
- [ ] Read the facts for private details → no phone, email or address → AC-18

## Commands

- [ ] Ask for `/sitemap.xml` and `/robots.txt`, with GET and HEAD, with the store open, closed, never opened and on its temporary address → each answers as the AC-4 table says → AC-4
- [ ] Unpublish an item, wait a minute and read the sitemap → it is gone, and a group left empty goes too; other items, groups and written policies are listed → AC-5 (groups, items and policies sources)
- [ ] Type robots text in Website Settings → your text shows, with the Sitemap line added once → AC-6 (typed text source)
- [ ] Stop the worker, save a photo, then run `bench --site <site> execute frappe_books.store.sharing.update_missing_share_images` → the copy appears → AC-13
- [ ] Lock the site and run the same job → nothing is written and pages still answer; after unlocking, the next run catches up → AC-12, AC-13
- [ ] Send `share_image` for an item through the API, and call the job's address as a guest → the stored value stays; the guest is refused → AC-14

## On public staging

- [ ] Share an item link on WhatsApp and Instagram → photo, name and price show → AC-19
- [ ] Run the item through Facebook's Sharing Debugger and Google's Rich Results Test → no errors → AC-19
- [ ] On Frappe Cloud, check `/robots.txt` and the `X-Robots-Tag` header of a store page → nothing blocks search → AC-19
