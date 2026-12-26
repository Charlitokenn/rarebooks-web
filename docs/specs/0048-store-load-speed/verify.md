# Verify: Store load speed on cheap phones · spec 0048 · updated 2026-12-26

_Steps derived from spec 0048 acceptance criteria and its Value sourcing table. `/check verify` runs these; `/test` locks the durable ones._

Before you start: open the store on a site with a queue worker running (the long queue), a banner, a logo, 3 groups of 8 or more items and one group of 24 or more, all with real phone photos. Browse the store signed out.

## On public staging, before you deploy this work

These numbers can't be taken once the new code is there.

- [ ] Run Lighthouse mobile 3 times with `--throttling-method=devtools` on home, a group and an item page, with no pixel set → write down the median LCP, CLS and TBT → AC-1 (today's numbers)
- [ ] Time the same three pages with `curl` (`time_starttransfer` minus `time_appconnect`, median of 5 after one warming call) → write it down → AC-2 (today's numbers)

## UI / manual

- [ ] Publish an item with a 4 MB phone photo and look at it before and after the job runs → the full photo first, then a `small-` picture on its card and a `medium-` one on its page → AC-5, AC-6, AC-10 (card and item page picture sources)
- [ ] Put that item in the cart → the line shows the `small-` picture → AC-10 (cart line source)
- [ ] Set a logo, then open and close the store → the header, the closed page and the browser tab use the `logo-` copy → AC-10, AC-14 (logo source)
- [ ] Open home at 375 px and at 1280 px wide → the 720 px banner copy, then the 1440 px one; nothing jumps → AC-10, AC-11 (banner addresses and size sources)
- [ ] View the source of home with a banner, home without one, a group and an item page → exactly one `fetchpriority="high"` on each, never on a lazy picture → AC-12 (first to load source)
- [ ] Change an item's photo → the old copies' addresses stop working and the new ones show → AC-6, AC-10
- [ ] Look at the facts block and the preview tags of an item → the facts name the full photo and full logo, the tags still use the `share-` copy → AC-13 (facts source)
- [ ] Upload a sideways phone photo with a place in it, and open the picture the store shows → it is upright and holds no place, for a private and for a public photo → AC-15, AC-16 (which way up source)
- [ ] Try a file that isn't a real JPEG, PNG or WebP as an item's photo and publish it → a clear message, and nothing broken on the store → AC-17
- [ ] Delete an item's photo, then the logo → every copy goes offline → AC-8

## Commands

- [ ] `cd frontend && yarn test:ui online-store-speed` on a test bench → home, a group and an item page are at most 300 KB, jump at most 0.1 and ask for no full size picture → AC-4, AC-18 (bytes source)
- [ ] Remove one `small-` file from the disk, then run `bench --site <site> execute frappe_books.store.sharing.update_missing_share_images` → the copy comes back → AC-7
- [ ] Update a site that has items published before this work with `bench migrate`, and let the worker run → those items get small copies → AC-7
- [ ] Send `store_image_small` for an item through the API → the stored value stays → AC-9
- [ ] Publish 50 items with 5 MB photos in one go → it ends well inside the web request's limit → AC-16

## On public staging, after you deploy

- [ ] Run the same Lighthouse and `curl` steps again → LCP at most 2.5 s, CLS at most 0.1, TBT at most 200 ms, server time at most 800 ms. If the server is slower, take the extra off LCP and open a follow up on hosting → AC-1, AC-2
- [ ] Set both pixels and run Lighthouse again → no ad network request before `load`, LCP and CLS still pass, TBT written down → AC-3
- [ ] Look at the headers of a page and of a `/files/` picture → write down whether the page comes compressed, and the picture's `Cache-Control`, `ETag` and `Last-Modified` → AC-19

## Staging numbers

| Page | When | LCP | CLS | TBT | Server time |
|---|---|---|---|---|---|
| Home | before | | | | |
| Group | before | | | | |
| Item | before | | | | |
| Home | after | | | | |
| Group | after | | | | |
| Item | after | | | | |
| Home | after, pixels on | | | | |
| Group | after, pixels on | | | | |
| Item | after, pixels on | | | | |
