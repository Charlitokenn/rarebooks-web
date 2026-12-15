# 0037. Campaign attribution: rationale

## Context

RareBooks is starting offline marketing: printed flyers with QR codes, handed out shop to shop, next to WhatsApp and social posts. The QR links already carry UTM tags (campaign labels in a link's query string, such as `utm_source=flyer&utm_content=back`), and spec 0022's PostHog setup on rarebooks.cc records them on the landing pageview. A "Flyer QR scans" trend (`J6eM84T3`) counts those scans.

Spec 0027 joined the marketing site to the control site: `signup.ts` reads the visitor's anonymous PostHog id from the `ph_<key>_posthog` cookie and stores it on Books Signup, and the control site sends `site_requested`, `site_ready` and `payment_confirmed` under that same id. So a scan and a sign up can already meet on one PostHog person. Two things are still missing. The tags themselves never reach the shop: they live only on the marketing pageview, so paying shops can't be broken down by flyer, side or area, and nothing survives if the PostHog cookie is blocked or lost. And the first sale in the app happens under a different person: `/books` identifies each shop user by a keyed hash (spec 0027 AC-2), which meets the marketing person only through the `site` group.

The forces: a solo founder with one paying shop so far, who needs a cheap, boring way to know which campaign works before spending more on print; three repos that must change in the right order; a sign up flow that must never fail because of analytics; untrusted values coming from links anyone can craft; and Tanzania's Personal Data Protection Act 2022, which asks for honesty about what a site keeps. Without this, every flyer decision is a guess.

## Options considered

### Option 1: A first touch cookie set by the rarebooks.cc server, stored on Books Signup, joined through the site group

The site's middleware (the Cloudflare Worker) keeps the first tagged visit in an `HttpOnly` `rb_attr` cookie for up to 90 days; an inline script covers only pages that skip the middleware. `signup.ts` sends the tags to `request_site`, which stores them once on Books Signup. The control site puts them on `site_requested` and as `acquisition_*` properties on the `site` group, so funnels counted by site can be filtered and broken down by source.

**Pros**:
- Works with PostHog blocked or off; the desk always knows a shop's source.
- Uses only documented browser and PostHog features; no dependence on another product's cookie layout.
- A server set cookie keeps its lifetime in Safari, which cuts cookies written by page scripts to 7 days.
- No change to `/books`; group properties carry the source to every later event.

**Cons**:
- A new cookie, a privacy line, an uncached response on first tagged visits, and the same cleaning rule in two repos.
- Cross device journeys lose the tags.

### Option 2: Read the tags from PostHog's own cookie

`signup.ts` already parses the `ph_<key>_posthog` cookie for the distinct id. posthog-js also keeps the first landing URL in it (`$initial_person_info`), so the tags could be parsed from there with no new landing code.

**Pros**:
- No new cookie and no new script on the landing pages.
- One cookie read in `signup.ts`.

**Cons**:
- `$initial_person_info` is an internal posthog-js detail, not a documented contract; an SDK update can rename or reshape it and silently break attribution.
- Blocked or refused PostHog means no tags at all.

### Option 3: Read the tags only from the sign up page link

The sign up page passes its own query string to `signup.ts`.

**Pros**:
- The least code; no cookie.

**Cons**:
- Lost the moment a visitor clicks to another page before signing up, which is the normal path from a flyer to pricing to sign up.

### Option 4: Merge the /books person into the marketing person

Call `posthog.alias` in `/books` to merge the hashed shop user into the anonymous marketing person, so one person funnel runs from scan to payment.

**Pros**:
- One funnel, one person, end to end.

**Cons**:
- The marketing id would have to be passed into `/books`, undoing spec 0027's separation of the shop's people from marketing data.
- A shop has several users; merging one of them into the marketing person is arbitrary, and site level counting is what the question really needs.

## Rationale

The question the founder asks is "which campaign brings paying shops", a question about sites, not people. Option 1 answers it with the parts the project already runs: the marketing site already has middleware and a cookie read in `signup.ts`, the control site already builds a `$group_set` for every event, and `/books` events already carry `$groups.site`. Putting the source on the site group makes every later event, the first sale and the first payment included, countable by source without touching `/books`. Storing it on Books Signup keeps the answer in the founder's own database, where it outlives PostHog changes and blocked scripts.

Option 2 looked cheaper but ties attribution to an undocumented field of another product's cookie; when it breaks, it breaks silently, and that is the worst failure for a metric you base print runs on. Option 3 loses the common path. Option 4 reverses a privacy decision spec 0027 made on purpose and solves a person problem the business does not have.

Setting the cookie on the server rather than with a page script was a correction from the cross check: Safari caps script written cookies at 7 days, which would quietly lose most iPhone scans that sign up a week later. The person level `$set_once` and the tags on `site_ready` were dropped for the same reason of simplicity: the site group already carries the source to every later event, and `site_requested` alone gives a trend that needs no person link.

First touch over last touch, because a flyer that starts the journey should not lose credit to a later search or chat; the 90 day cookie and the 45 day funnel window match the trial (21 days, pay by day 30) with room to spare. The person funnel from scan to sign up rests on PostHog linking an earlier personless pageview to the person the control site later creates under the same id; that is plausible but not proven here, so AC-12 checks it on staging and names a trend fallback that needs no linking at all.
