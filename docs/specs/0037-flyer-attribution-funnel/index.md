# 0037. Campaign attribution from first click to first payment

**Date**: 2026-12-12
**Status**: Accepted
**Amended**: 2026-12-12, by the founder after the cross check: no paid group analytics (a `site_key` breakdown instead, AC-7 and AC-11), and no retry in `signup.ts` (AC-4).

## Summary

This spec lets you see, for any tagged link (the flyer QR codes first), how many people scanned, how many signed up, how many made a first sale in the app and how many paid. When a visitor first arrives through a tagged link, the rarebooks.cc server keeps the campaign tags in a small cookie for up to 90 days. The sign up sends them to the control site, which stores them on the Books Signup record, adds them to the `site_requested` event and to every later control event of the shop as `acquisition_*` properties, next to the shop's `site_key`. Counting by shop uses a `site_key` breakdown, not PostHog's paid group analytics. It amends spec 0027, needs no change in the `/books` app, and never blocks a sign up.

## Requirements

**User stories**:
- As the founder, I want to know how many shops each flyer, side and area brought in, from scan to first payment, so that I print and hand out more of what works.
- As the founder, I want a shop's source on its sign up record in the desk, so that I can see it even when PostHog is off or blocked.
- As a visitor, I want the site to be honest about what it remembers about my visit, so that I can trust it.

**Acceptance criteria**:

*Marketing site (rarebooks-site)*
- **AC-1**: First touch cookie, set by the server. `src/middleware.ts` handles every page `GET` (not `/api/*`, not `/ingest/*`, not static files). When the URL carries at least one of `utm_source`, `utm_medium`, `utm_campaign`, `utm_content`, `utm_term`, and the request has no `rb_attr` cookie, the response gets `Set-Cookie: rb_attr=<value>; Max-Age=7776000; Path=/; Secure; HttpOnly; SameSite=Lax` with no `Domain` attribute (the cookie stays on the one host that served it). `<value>` is `encodeURIComponent(JSON.stringify({...tags, first_seen}))`, holding only the tags that pass AC-3, and `first_seen` is the server's current time in ISO 8601 UTC. An existing `rb_attr` is never replaced (first touch wins). A response that sets the cookie also gets `Cache-Control: private, no-store`, so a cache never hands one visitor's cookie to another. A URL with no tags, or tags that all fail AC-3, sets nothing. Any error in this step is caught and the page is served unchanged.
- **AC-2**: Every landing path reaches the middleware. The build checks, on the deployed Cloudflare Worker, that `/`, `/pricing`, `/auth/sign-up`, `/welcome`, `/compare/*` and `/alternatives/*` all run `src/middleware.ts`. Any page that is served without passing through it (for example a prerendered page served as a static file) carries the fallback partial `src/components/AttributionCookie.astro`: the same rule as AC-1 as an inline script at parse time, without `HttpOnly`, under 600 bytes, wrapped in `try`/`catch`. A guard test lists every layout in `src/layouts/` and fails if a layout that serves a page skipping the middleware does not include the partial. The site also redirects `www.rarebooks.cc` to `rarebooks.cc` with a 301, so a visitor never splits across two hosts.
- **AC-3**: One cleaning rule, used everywhere a tag is written or read. A tag value is trimmed and lowercased, then kept only if it matches `^[a-z0-9._-]{1,100}$`; anything else drops that one tag. `first_seen` is kept only if it parses as an ISO 8601 UTC time no more than 1 day in the future and no more than 120 days in the past. Reading the cookie: `decodeURIComponent` once, then `JSON.parse`; anything that is not a JSON object means no tags, and keys other than the five tags and `first_seen` are ignored. The rule lives once in each repo (`src/lib/attribution.ts` in rarebooks-site, `rarebooks_control/attribution.py` in rarebooks_control). Both test it against one fixture, `attribution-cases.json`, kept byte for byte identical in both repos (`tests/onboarding/` in rarebooks-site, where `npm test` finds it, and `rarebooks_control/tests/`), whose first entry names both copies' paths. Both AGENTS.md files list it with the other byte for byte fixtures.
- **AC-4**: Sign up sends the tags. The start form on `/welcome` (`WelcomeLayout`, spec 0023) posts to `src/pages/api/onboarding/signup.ts` on the same host, so the cookie arrives with it. `signup.ts` reads `rb_attr` with the AC-3 rule and adds the surviving values as an `attribution` object (`utm_source`, `utm_medium`, `utm_campaign`, `utm_content`, `utm_term`, `first_seen`) inside the JSON body of `request_site`, next to `posthog_distinct_id` (spec 0027 AC-17). The Worker signs exactly the JSON string it sends (spec 0014 AC-8 is unchanged). There is no retry: `request_site` ignores body keys it does not know, so a control site without this spec still accepts the request, and the AC-5 rule drops a bad `attribution` instead of refusing. A missing, broken or empty cookie sends no `attribution`.

*Control site (rarebooks_control)*
- **AC-5**: Stored once on Books Signup. `onboarding.request_site` accepts an optional `attribution` as a dict or as its JSON text, cleans it with AC-3, and stores the survivors in the new Books Signup fields `utm_source`, `utm_medium`, `utm_campaign`, `utm_content`, `utm_term` and `utm_first_seen` (stored as naive UTC) in the same insert as the row. Unknown keys and bad values are ignored, never a refusal. The first insert wins: a repeat call for the same Clerk user that returns the existing row (spec 0014 AC-9) never adds or changes tags, and nothing writes these fields after the insert. In the desk the fields are read only, in a collapsible "Source" section, and `utm_source` and `utm_campaign` are standard filters in the Books Signup list.
- **AC-6**: On the sign up event. `site_requested` (spec 0027 AC-14) carries `signup_utm_source`, `signup_utm_medium`, `signup_utm_campaign`, `signup_utm_content`, `signup_utm_term` for each field the Books Signup has, plus `signup_days_from_first_seen` when `utm_first_seen` is set: whole days from `utm_first_seen` to the row's `creation` (converted to UTC with the system time zone), rounded down, never below 0; a 0 is sent as 0. Empty fields are left out. No person properties are set, and `site_ready` and the other events are unchanged.
- **AC-7**: On every site event. `analytics.build_batch` (spec 0027 AC-16) looks up the site's Books Signup once per batch: rows with `hosted_site = <site>`, the Ready one first, else the newest; the same row gives the batch's `distinct_id`. It adds `acquisition_source`, `acquisition_medium`, `acquisition_campaign`, `acquisition_content`, `acquisition_term` as event properties, next to `site_key`, for each field that row has. A site with no Books Signup, or one whose Books Signup has no `utm_source`, sends `acquisition_source: "none"` and leaves the other four out. If the lookup itself fails, the event is sent with no `acquisition_*` key at all. The `$groupidentify` and its `$group_set` are unchanged and carry no `acquisition_*` (group analytics is not bought; spec 0027 Follow-up).
- **AC-8**: Tags outlive anonymization. The six `utm_*` fields carry the description "Campaign source. Kept when the row is anonymized", and the scope's open follow-up "Anonymize Books Signup rows some time after their site is removed" is amended to say those six fields are kept. This is a note for the future anonymizer; nothing anonymizes rows today.

*Privacy, PostHog and safety*
- **AC-9**: Privacy line. `src/pages/privacy.astro` gets one line under the marketing analytics part: "rarebooks.cc keeps a small cookie (`rb_attr`) for up to 90 days that remembers which campaign link first brought you here, for example a flyer. It holds no name or contact details. When you sign up, the campaign goes with your sign up and to our analytics (PostHog), so we can count shops by campaign." There is no consent banner, the same call as for the PostHog cookie (spec 0022).
- **AC-10**: The 0027 privacy rule gets its exception written down. Spec 0027's key invariant "No event … carries … a URL with … query string" gains: "except the marketing site's own pageviews (spec 0022), whose landing URL keeps its campaign tags; the `/books` app and the control site still send none."
- **AC-11**: The PostHog dashboard. A dashboard "Campaign funnel" in the RareBooks PostHog project (372817) holds:
  - "Flyer QR scans" (`J6eM84T3`, already saved): `$pageview` with event property `utm_source = flyer`, per week, broken down by the event property `utm_content`;
  - "Scan to sign up", a person funnel in sequential order: `$pageview` with `utm_source = flyer`, then `site_requested`, then `site_ready`, 45 day window, broken down by the event property `utm_content` of step 1;
  - "Signed up to paid, by source", a SQL insight (HogQL, no group analytics) with one row per `acquisition_source`, `acquisition_content` and `acquisition_term`: shops with `site_ready` in the period, how many of them sent a `pos_sale_completed` within 45 days (joined on `site_key`, which `/books` events carry through `$groups.site`), and how many a `payment_confirmed` with `is_renewal = false` within 45 days. The source comes from the shop's `site_ready` event properties;
  - "New paying shops by source", a trend of `payment_confirmed` with `is_renewal = false`, counted by unique values of the event property `site_key` per week, broken down by the event property `acquisition_source`.
- **AC-12**: Proven on staging, with fallbacks. One tagged scan on a phone followed by a sign up on staging shows: the cookie on the response; the tags on Books Signup and on `site_requested`; `acquisition_*` on that site's `site_ready`; a `pos_sale_completed` from that site whose `$groups.site` equals the control site's `site_key` (without it step 2 of "Signed up to paid" stays at zero); and the `$pageview` and `site_requested` on the same PostHog person. If PostHog keeps those two apart (the marketing pageview is sent without a person profile), "Scan to sign up" is replaced by an event trend that needs no person link: flyer `$pageview`s against `site_requested` with `signup_utm_source = flyer`, per week. The result is recorded in this spec's Follow-up.
- **AC-13**: Never in the way. With no `PUBLIC_POSTHOG_KEY` on the marketing site, AC-1 to AC-5 still work, so the source still reaches the desk. With no `posthog_project_key` on the control site, AC-6 and AC-7 send nothing (spec 0027 AC-19). Every existing test and CI run passes unchanged.

## Decision

**Chosen option**: Option 1: A first touch cookie set by the rarebooks.cc server, stored on Books Signup and joined by `site_key`.

The marketing site's middleware keeps the first tagged visit in an `HttpOnly` cookie, the control site stores it once on Books Signup, sends it on `site_requested` and as `acquisition_*` properties on every later site event, and the steps from first sale to payment are counted by site, not by person.

**Implementation skills**: `frappe-app-dev` (the Books Signup fields, `request_site` and the analytics queue) · `code-style` (`frappe/skills`, `.agents/skills/code-style/`) · `instrument-product-analytics` (`PostHog/skills`, `.agents/skills/instrument-product-analytics/`, the event and group properties)

## Rationale

Reasoning and options: see [rationale.md](rationale.md).

## Feature design

**Data model sketch**:

| DocType | Repo | New field | Type | Required | Notes |
|---|---|---|---|---|---|
| Books Signup | rarebooks_control | `utm_source` | Data (100) | nullable | read only; set once by `request_site`; standard list filter; kept on anonymization |
| Books Signup | rarebooks_control | `utm_medium` | Data (100) | nullable | read only; set once; kept on anonymization |
| Books Signup | rarebooks_control | `utm_campaign` | Data (100) | nullable | read only; set once; standard list filter; kept on anonymization |
| Books Signup | rarebooks_control | `utm_content` | Data (100) | nullable | read only; set once; kept on anonymization |
| Books Signup | rarebooks_control | `utm_term` | Data (100) | nullable | read only; set once; kept on anonymization |
| Books Signup | rarebooks_control | `utm_first_seen` | Datetime | nullable | read only; set once; naive UTC; the first tagged visit |

No new DocType and no new relationship: Books Signup already links to Books Hosted Site through `hosted_site`, which is how AC-7 finds a site's tags. No index is needed: PostHog does the counting, and the desk filters scan one small table.

The browser cookie `rb_attr` (not a database table): URL encoded JSON with up to five tags and `first_seen`, `HttpOnly`, host only, up to 90 days, first touch.

**Tagging convention** (for links you create; the code accepts any value that passes AC-3):

| Tag | Values |
|---|---|
| `utm_source` | `flyer`, `whatsapp`, `instagram`, `tiktok`, `facebook`, `partner` |
| `utm_medium` | `print`, `social`, `chat`, `referral` |
| `utm_campaign` | one per offer or season, for example `rarebooks-offer` |
| `utm_content` | which piece: `front`, `back`, `post-1` … |
| `utm_term` | the area or batch, for example `kariakoo`, `sinza` |

**State transitions**: none. The tags are written once at sign up and never change. `acquisition_*` event properties are read again for every site event and always hold the same values.

**API surface**:

| Surface | Method | Key inputs | Key outputs | Auth | Key errors |
|---|---|---|---|---|---|
| `src/middleware.ts` (existing, extended) | every page `GET` | URL query, `Cookie` header | `Set-Cookie: rb_attr` and `Cache-Control: private, no-store` on first touch | none (public page) | caught; page served unchanged |
| `AttributionCookie.astro` (fallback, only where AC-2 needs it) | inline at parse | `location.search`, `document.cookie` | `rb_attr` (not `HttpOnly`) | none | wrapped in `try`/`catch` |
| `attribution.ts` `cleanTag(value)`, `readAttribution(cookieHeader)`, `buildCookieValue(url, now)` | TS functions | a raw value; the request `Cookie` header; the URL | a cleaned value or nothing; the `attribution` object or nothing; the cookie value or nothing | n/a | never throw |
| `signup.ts` (existing) | POST from the `/welcome` start form | unchanged form, plus the `rb_attr` cookie | adds `attribution` to the signed `request_site` JSON; one retry without it on a failed answer | unchanged | unchanged |
| `request_site` (existing) | POST, signed | new optional `attribution` (dict or JSON text) | unchanged | `marketing_secret` signature (spec 0014 AC-8) | a bad value is dropped, never a refusal |
| `attribution.py` `clean(attribution)`, `days_from_first_seen(row)`, `acquisition_for_site(site)` | Python | the raw value; a Books Signup row; a site | cleaned fields; an int or nothing; the `acquisition_*` dict, `{"acquisition_source": "none"}`, or `None` on a failed lookup | internal | never raise |
| `analytics.queue_event` and `build_batch` (existing, spec 0027) | Python | unchanged | `signup_utm_*` and `signup_days_from_first_seen` on `site_requested`; `acquisition_*` on every site event | internal | unchanged |

**Value sourcing**:

| Action | Value produced | Source |
|---|---|---|
| Middleware | the five tags | the request URL's query, cleaned by AC-3 |
| Middleware | `first_seen` | the Worker's clock at the first tagged request (`new Date().toISOString()`) |
| Middleware | "first touch" | presence of `rb_attr` in the request `Cookie` header |
| Fallback partial | the same values | `location.search`, the browser clock, `document.cookie` |
| `signup.ts` | `attribution` | the `rb_attr` cookie on the `/welcome` form post |
| `request_site` | Books Signup `utm_*`, `utm_first_seen` | the request's `attribution`, cleaned by `attribution.clean`; `first_seen` stored as naive UTC |
| `site_requested` | `signup_utm_*` | the Books Signup row `queue_event` is given (`signup`) |
| `site_requested` | `signup_days_from_first_seen` | the row's `creation` converted to UTC with the system time zone, minus `utm_first_seen`; days, rounded down, at least 0 |
| Every site event | `acquisition_*` | `attribution.acquisition_for_site(site)`: Books Signup with `hosted_site = <site>`, Ready first, else newest |
| "Scan to sign up" | step 1 and its breakdown | marketing `$pageview` events with event properties `utm_source` and `utm_content`, autocaptured by posthog-js from the landing URL |
| "Signed up to paid" | source columns | event properties `acquisition_source`, `acquisition_content`, `acquisition_term` of the shop's `site_ready` |
| "Signed up to paid" | first sale | `pos_sale_completed` from `/books`, joined on `$groups.site` = `site_key` (checked on staging, AC-12) |
| Group funnel | step 3 | `payment_confirmed` with `is_renewal = false` (spec 0027 AC-14) |
| Funnel window | 45 days | decided here: the 21 day trial, paying by day 30, plus slack |

**Key invariants**:
- A sign up never fails, waits or changes because of attribution: every read, clean and write around it is guarded and optional, and `signup.ts` retries once without it.
- First touch: once `rb_attr` exists it is not replaced until it expires; once Books Signup has its tags they never change.
- Only the five tag values and `first_seen` are kept: never the full URL, the referrer, an ad click id or anything a visitor typed.
- Every stored or sent tag value passes AC-3, in both repos.
- A failed lookup never overwrites a site's known source in PostHog.
- The `/books` app is unchanged: its person stays the hashed id of spec 0027 AC-2, and it meets the funnel only through `site_key` (its `$groups.site`).

**Security model**: tag values come from anyone who can craft a link, so they are untrusted. AC-3 limits them to a short, safe character set before they reach the cookie, the database or PostHog, and the desk shows them as plain Data fields (escaped). The cookie is `HttpOnly`, `Secure` and host only. The `request_site` signature check is unchanged, so only rarebooks-site can send `attribution`. The cookie holds no personal data. Under Tanzania's Personal Data Protection Act 2022 a campaign tag is not personal data, but it travels with a sign up that is, so the AC-9 privacy line says so plainly.

**Configuration required**: none new. The existing `PUBLIC_POSTHOG_KEY` (rarebooks-site) and `posthog_project_key` (control site config) from specs 0022 and 0027 drive the PostHog side; the cookie and the Books Signup fields work without them. The `www` to apex redirect (AC-2) is a Cloudflare rule if it does not exist yet.

**Critical test scenarios**:
- Happy path: open `/?utm_source=flyer&utm_medium=print&utm_campaign=rarebooks-offer&utm_content=back&utm_term=kariakoo`, browse to `/pricing`, sign up through `/welcome`; the Books Signup shows the five tags and `utm_first_seen`, `site_requested` carries `signup_utm_*`, and the site group shows `acquisition_source = flyer`, verifies **AC-1**, **AC-4**, **AC-5**, **AC-6**, **AC-7**
- First touch: a visitor lands from `utm_source=flyer`, later from `utm_source=instagram`, then signs up; the stored source is `flyer`, verifies **AC-1**
- Cache safety: the response that sets `rb_attr` is `private, no-store`; a second visitor to the same tagged URL gets their own cookie, verifies **AC-1**
- Hostile value: `utm_source=<script>` or a 300 character value sets no tag and stores nothing for it, and the sign up succeeds, verifies **AC-3**, **AC-13**
- Broken cookie: an `rb_attr` that is not a JSON object sends no `attribution`, and the sign up succeeds, verifies **AC-3**, **AC-4**
- Old control site: a `request_site` without this spec gets `attribution`, ignores it, and the sign up succeeds; `signup.ts` sends one request only, verifies **AC-4**
- Repeat call: a second `request_site` for the same Clerk user with different tags leaves the first tags in place, verifies **AC-5**
- Same day: a sign up on the day of the scan sends `signup_days_from_first_seen: 0`, verifies **AC-6**
- Old site: a site with no Books Signup gets `acquisition_source: "none"`; a lookup that raises sends no `acquisition_*` and the event still goes, verifies **AC-7**
- Same rule in both repos: `attribution-cases.json` gives identical results in `attribution.ts` and `attribution.py`, verifies **AC-3**
- Layout guard: a layout that serves a page skipping the middleware without the fallback partial fails the guard test, verifies **AC-2**
- PostHog off: with no keys anywhere, the tags still reach Books Signup and no event is sent, verifies **AC-13**
- Staging proof: the AC-12 checklist passes, or the fallback trend is built, verifies **AC-11**, **AC-12**

## Build plan

The project builds Tracer Bullet: a thin thread end to end first, then the rest on top of it.

1. [x] Control site thread: `attribution.py` (`clean`, `days_from_first_seen`, `acquisition_for_site`) tested against `attribution-cases.json`; the six Books Signup fields (via `bench migrate`) with the AC-8 descriptions, the "Source" section and the two list filters; `request_site` accepting `attribution` as a dict or JSON text and storing it on insert only, satisfies **AC-3**, **AC-5**, **AC-8**
2. [x] Marketing site thread: `src/lib/attribution.ts` with the same fixture; the middleware cookie on first touch with `private, no-store`; `signup.ts` adding `attribution` to the signed JSON (no retry); node tests for each, satisfies **AC-1**, **AC-3**, **AC-4**, **AC-13**
3. [x] Landing coverage: check on the deployed Worker which paths run the middleware; add `AttributionCookie.astro` only to layouts that serve pages skipping it, the layout guard test, and the `www` to apex redirect; a Lighthouse run that the spec 0022 budgets still pass, satisfies **AC-2**
4. [x] Events: `signup_utm_*` and `signup_days_from_first_seen` on `site_requested`; `acquisition_*` on every site event, from the same row as the `distinct_id`, with the `"none"` default and the skip on a failed lookup; tests patching `send`, satisfies **AC-6**, **AC-7**, **AC-13**
5. [x] Words: the AC-9 privacy line; the AC-10 exception in spec 0027's invariants; the AC-8 amendment of the anonymization follow-up in `docs/scope/scope.md`, satisfies **AC-8**, **AC-9**, **AC-10**
6. [x] Staging proof: deploy the control site, then rarebooks-site; run the AC-12 checklist with a real phone scan of a tagged test QR, satisfies **AC-12**, **AC-13**
7. [x] Production and PostHog: deploy in the same order; build the "Campaign funnel" dashboard and its insights through the PostHog MCP, reusing `J6eM84T3`, satisfies **AC-11**

## Migration plan

**Strategy**: no data migration. New nullable fields; old Books Signup rows keep them empty, and their sites report `acquisition_source: "none"` with no backfill.
**Phases**:
1. Deploy rarebooks_control (fields, `request_site` accepting `attribution`, the event changes). Old marketing code keeps working: it sends no `attribution`.
2. Deploy rarebooks-site (middleware cookie, any fallback partial, `signup.ts`, privacy line).
**Rollback**: revert rarebooks-site first (it stops setting the cookie and sending `attribution`), then the control site if needed. The fields can stay; they are harmless when empty.
**Risks**: rarebooks-site deployed before the control site sends a field the old `request_site` ignores; the sign up works, but those tags are lost. Phase 1 before phase 2 avoids it.

## Consequences

**Positive**:
- You can count scans, sign ups, first sales and first payments per flyer, side and area, and compare flyers with WhatsApp, social and partner links using the same tags.
- The source of every shop sits in the desk, so it survives PostHog being off, blocked or changed.
- A server set, `HttpOnly` cookie keeps its full lifetime in Safari, where script set cookies are cut to 7 days.
- No change to `/books`, and no new service or vendor.

**Negative / tradeoffs**:
- First touch only: a shop that first came from a flyer and was later convinced by a WhatsApp message counts as flyer.
- Flyer numbers are a floor, not exact: tags are lost when a visitor scans on one device and signs up on another, when a scan opens inside an app's own browser (WhatsApp, Instagram) and the sign up happens in the phone's main browser, and when a QR app strips the link's query string.
- The first sale and payment steps are counted by site, not person, so they can't be chained into one funnel with the anonymous scan; you read the two funnels side by side.
- Shops that signed up before this ships show as `"none"` forever; there is no backfill.
- One more cookie, one more privacy line, an uncached response on first tagged visits, and a cleaning rule kept the same in two repos through a copied fixture.

**Neutral**:
- Links you hand out need the tagging convention to be useful; untagged sign ups count as `none`.
- The flyer QR codes already carry `utm_source=flyer`, `utm_medium=print`, `utm_campaign=rarebooks-offer` and `utm_content=front` or `back`.

## Follow-up

- [x] Record the AC-12 result here. Proven on production 2026-12-12 (no separate marketing staging; demo-us stood in for the `/books` join): a phone scan of the front flyer, then a sign up (Books Signup `SU-00008`, shop `rb-d0e509e3.frappe.cloud`). The Books Signup holds `flyer`, `print`, `rarebooks-offer`, `front` and `utm_first_seen` 15:48:27 UTC; `site_requested` carries the same `signup_utm_*` and `signup_days_from_first_seen: 0`; `site_ready` carries `acquisition_*` = `flyer`, `print`, `rarebooks-offer`, `front` next to `site_key`, and its `$groupidentify` carries no `acquisition_*`. The flyer `$pageview`s, `site_requested` and `site_ready` sit on one PostHog person, so "Scan to sign up" stays the person funnel (no fallback). No layout needed the fallback partial. `site_ready` reached PostHog's query a few minutes after capture (ingestion lag, not a drop). Side notes for other specs: the shop took 33 minutes in the Domain step (Frappe Cloud verifying `marketing-test.rarebooks.cc`, spec 0012), and its first `$groupidentify` says `phase: lapsed` because the trial date arrives only when `/books` first calls the control site (spec 0027).
- [ ] Spec 0036 names the Tanzanian offer "Funga Daftari" while the current flyers carry only RareBooks; tag each offer's links with its own `utm_campaign` so the dashboard can tell them apart.
- [ ] Once there are enough shops, add a PostHog alert on "New paying shops by source".

## Build notes (2026-12-12)

- Accepted 2026-12-12 by the founder as is: the Lighthouse TBT miss (221 to 264 ms against 200 ms) moves to spec 0022 (feature 22); the control site half of AC-13 and the edge cases left open in `verify.md` are owed to `/test`.

- Step 3 is partly done: a local build shows only Starlight docs pages are static files, so every landing path runs the middleware and no layout needs `AttributionCookie.astro` (not created). `tests/marketing/attribution-coverage.test.ts` is the guard and checks the build. The `www` to apex redirect is live (below). Still to do: the same check on the deployed Worker, and the Lighthouse run.
- AC-6 uses `requested_on` (naive UTC, set in the same insert) instead of converting `creation`: the same moment, no time zone step.
- `analytics._distinct_id` is gone: `build_batch` reads the site's Books Signup once (`attribution.site_signup`, Ready first, else newest) for both the `distinct_id` and `acquisition_*`. On a failed read the event goes as `site:<site>` with no `acquisition_*`.
- Control site (phase 1) is deployed: Frappe Cloud reports `rarebooks-control.frappe.cloud` on `v16-dashboard-features` at `d42b762`, and the live Books Signup has the six `utm_*` fields, read only, in the collapsible "Source" section, with `utm_source` and `utm_campaign` as standard filters. No site event has fired since the deploy, so `acquisition_*` is not yet seen in PostHog.
- `www` redirect (AC-2): a Cloudflare Page Rule `www.rarebooks.cc/*` → `https://rarebooks.cc/$1` (301) plus a proxied `AAAA www 100::` record, created through the API (the DNS token cannot edit Redirect Rules, so it is a Page Rule). `https://www.rarebooks.cc/pricing?utm_source=flyer&utm_content=back` answers 301 to `https://rarebooks.cc/pricing?utm_source=flyer&utm_content=back`.
- Dashboard (AC-11): "Campaign funnel" (PostHog dashboard 1205373) holds "Flyer QR scans" (`J6eM84T3`), "Scan to sign up" (`iXbGI3Kg`, the person funnel for now, breakdown attributed to step 1), "Signed up to paid, by source" (`Fw4g4lqI`, HogQL, sales joined on `$group_0` = `site_key`, the `site` group being index 0) and "New paying shops by source" (`3TAiJRYF`, `count(distinct properties.site_key)` of first payments, by `acquisition_source`). Every tile runs; the paid tiles read zero until the marketing site ships and shops pay.
- Marketing site deployed 2026-12-12 (the founder promoted the `site-revamp` build in the Cloudflare dashboard; it also ships spec 0036). Live checks on `https://rarebooks.cc`: a tagged first visit gets `rb_attr` with `Max-Age=7776000; Path=/; Secure; HttpOnly; SameSite=Lax`, no `Domain`, and `Cache-Control: private, no-store, no-transform`; an existing (even broken) `rb_attr` blocks a new one; `<script>` and a 300 character value set nothing; ` Flyer ` is stored as `flyer`; two visitors get their own `first_seen`; `/api/*` never gets it. `/`, `/pricing`, `/auth/sign-up`, `/compare/freeagent`, `/alternatives/freeagent` and `/privacy` all run the middleware; signed out `/welcome` answers 307 to `accounts.rarebooks.cc/sign-in` with the tags only inside `redirect_url` (the cookie is set when the visitor comes back). A static Starlight page (`/transactions/sales-invoice/`) sets no cookie, as the open docs question expects. `/privacy` shows the AC-9 line. No layout needed `AttributionCookie.astro`.
- Lighthouse (mobile, simulated throttling, median of 3, untagged URLs): `/` LCP 2.15 s, TBT 944 ms, CLS 0; `/pricing` LCP 2.26 s, TBT 720 ms, CLS 0. LCP and CLS meet the spec 0022 budget; TBT does not (budget 200 ms). The top cost is Google Tag Manager served first party at `/163f/` (not in the repo, so a Cloudflare zone feature such as Google tag gateway adds it), then PostHog's `array.js`. This spec adds no client script, so the miss belongs to spec 0022 (feature 22), but step 3 stays open until the budget passes.
- The `/163f/` script was Cloudflare's Google tag gateway on the zone (container `GTM-W4VTMZRK`, one GA4 property `G-RBJERDS7F6`, no Ads tags; its `trial_interest` and `trial_signup` triggers no longer fire since spec 0022 removed `dataLayer`). Turned off 2026-12-12 on the founder's go, which spec 0022 AC-5 already required; a browser load of `/pricing` now makes no Google request. Lighthouse again (same method): `/` LCP 2.00 s, TBT 221 ms, CLS 0; `/pricing` LCP 1.84 s, TBT 264 ms, CLS 0. TBT is still just over 200 ms; the top costs are now unattributed work, the page itself, PostHog's `array.js` and Clerk's browser bundle (spec 0022 measures Clerk next).
- The tag cleaning trims ASCII whitespace only, so the Worker's `trim()` and Python's `strip()` can't disagree (a non breaking space or BOM drops the tag). The shared fixture locks this.

## Open questions from the cross check (2026-12-12)

Found by checking this spec against the three repos before the build. Each needs a decision or a spec change before its build step.

- [x] **Group analytics is not bought.** Decided: a `site_key` breakdown, AC-7 and AC-11 amended. AC-7 and AC-11 rely on `site` group properties and a funnel aggregated by group. Spec 0027 (Consequences and Follow-up) leaves the paid group analytics add on undecided. Buy it before step 7, or replace the group funnel with a `site_key` breakdown and put `acquisition_*` on the control events as event properties.
- [x] **AC-4 retry is too wide and has no case to cover.** Decided: no retry, AC-4 amended. `request_site` reads its body with `.get` and ignores unknown keys, so a control site without this spec already accepts `attribution`. As written, every real refusal (409 `already_used`, 422, 503 `paused`, 429) is sent twice. Drop the retry, or retry only on an answer that names `attribution`.
- [ ] **AC-2 cannot see the docs and blog.** Starlight's pages are prerendered and use no file in `src/layouts/`, so the layout guard never checks them. Decide whether tagged links may point at docs or blog pages; if they may, the guard must read the built routes too.
- [x] **AC-6 uses `creation` where `requested_on` is already naive UTC** Built with `requested_on` (see Build notes). for the same moment. Using `requested_on` removes the time zone conversion.
- [x] **AC-7's lookup and `analytics._distinct_id` can pick different rows.** Built as one shared lookup (see Build notes). Both filter Books Signup by `hosted_site`, but `_distinct_id` has no order. Share one lookup (Ready first, else newest) for both.
- [ ] **AC-9 cites spec 0022 for "no consent banner".** Spec 0022 says nothing about a banner or consent. Cite the decision where it was made, or record it here.
- [x] **AC-12's `/books` blocker looks already met.** Confirmed 2026-12-12: demo-us's `pos_sale_completed` carries `$groups.site` (`$group_0`) = `demo-us.frappe.cloud`, exactly its Books Hosted Site name on the control site. `frontend/src/utils/analytics.ts` calls `posthog.group('site', boot.site_key)`, with `site_key = frappe.local.site`. Staging must still show it equals the control site's Books Hosted Site name.
- [x] **rarebooks-site work is on `site-revamp`.** Built there. `main` has no onboarding, `/welcome`, `/pricing`, `/privacy` or PostHog code; everything this spec extends is on the unmerged `site-revamp` branch. Build there, or merge it first.
