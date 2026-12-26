# 0048. Rationale: Store load speed on cheap phones

## Context

Buyers reach a store from TikTok and Meta ads and from WhatsApp links, mostly on cheap Android phones with mobile data they pay for by the megabyte. A slow first page wastes the ad that brought them.

The pages themselves are light by design (spec 0041): HTML drawn on the server, inline styles, one inline script, no web font and no Frappe file. The pictures are not. Every card, item page and cart line loads the shop's original upload, which may be 5 MB, into a box about 160 pixels wide. The banner is also full size and says nothing about its shape, so the page jumps when it arrives.

The forces:
- **Owners upload straight from a phone** and won't resize anything.
- **Saves and bulk publishing must stay fast** and never fail over a copy nobody asked for (specs 0040, 0047).
- **Pages are public.** Any work done during a guest's visit can be set off by anyone.
- **Hosting is shared.** Frappe Cloud's web server sends the files and sets their headers, and part of the wait is its answer time.
- **Some shops host themselves**, so a feature that needs an outside service leaves them out.
- **Photos can carry a place.** Frappe removes EXIF from uploaded JPEGs by default, but a site can turn that off, and it leaves other kinds of hidden data (XMP, a second picture) and PNG and WebP files alone. Spec 0047 left this open for here.

The store isn't released yet, so there are no old shop pictures to repair.

## Measurements

These come from a mock built with the store's real styles, on a 412 by 823 screen at 1.75 density, 1.47 Mbps, 562 ms delay per request and a processor slowed 4 times. They are not staging numbers: connection set up isn't included, there was one run of each, and one very detailed photo was used throughout.

| Page | Pictures | Server | LCP | CLS | Data |
|---|---|---|---|---|---|
| Home | 1.9 MB originals | 400 ms | 62.2 s | 0.268 | over 11 MB, still loading |
| Home | copies, 10 KB cards | 800 ms | 1.96 s | 0 | 262 KB |
| Group, 24 items | copies, 10 KB cards | 800 ms | 1.66 s | 0 | 231 KB |
| Item | copies, 50 KB main picture | 800 ms | 1.93 s | 0 | 103 KB |

What they changed:
- **Home asked for 25 files on the slow connection and 17 on a quick one.** Chrome loads lazy pictures further ahead when the connection is slow. An early guess of 14 cards at 15 KB would have broken the 300 KB limit, so the card limit became 10 KB, and the guard must slow the connection.
- **Quality alone wasn't enough.** At 360 px the detailed photo was still 18 KB at quality 30, so sizes step down too. A plain picture was 5 KB at quality 75.
- **WebP's gain over JPEG varies**: 7 to 10% on the detailed photo, over half on plain images.

## Options considered

### Option 1: Small copies made ahead by the background job

The job that makes the share picture also makes WebP copies of each photo, the banner and the logo.

**Pros**:
- Guests only load plain files, with no work on their visit.
- Reuses the queue, lock, race and clean up rules already built and tested in spec 0047.
- Works the same on hosted and self hosted sites.

**Cons**:
- Nine fields and up to three more files per item.
- Full pictures show until the job has run.

### Option 2: Resize on the first request

An address with a size in it makes the copy when it is first asked for, then keeps it.

**Pros**:
- No fields and no backfill; only sizes that are seen get made.

**Cons**:
- The first buyer waits, and a home page asks for over 20 at once from a few Python workers.
- Anyone can make the server do heavy work.

### Option 3: Cloudflare image resizing

An image service resizes, picks the format and caches near the buyer.

**Pros**:
- The best result for the least code, with AVIF and close caches.

**Cons**:
- Shop traffic would have to pass through Cloudflare, with a cost per picture.
- Self hosted shops get nothing.

### Option 4: Shrink in the browser at upload

/books makes the photo smaller before sending it.

**Pros**:
- Saves the owner's data as well.

**Cons**:
- Misses imports, API uploads and pictures already on the site, and trusts the client for a rule the server should hold.

## Rationale

The pictures are the whole problem, and the pages need no redesign, so the smallest honest fix is to serve smaller pictures. Option 1 puts the work where no buyer or owner waits for it, and most of its hard parts (races, locks, lost files, deleting) are already solved next door. Option 2 moves the cost to the worst moment, and Option 3 ties a core page to a service that not every shop can use. It can still sit in front later, since every copy has its own unchanging address. Option 4 can be added for owners' sake, but can't be the rule.

The engineer chose a data limit beside the timing because timing can only be checked by hand, while a test can count bytes on every change. The time target is set with pixels off, since the ad networks' code can't be changed here; with them on, what the buyer sees first must still pass.

Showing the full picture until the copy is ready was preferred to a placeholder: an item that looks unfinished costs more than a few slow seconds, and a picture that can't be resized would otherwise never show.

Cleaning photos isn't about speed, but the store will never have fewer old pictures than now, and the same code path is being changed anyway.
