# 0039. TikTok ads conversions through the Events API

**Date**: 2026-12-14
**Status**: Proposed

## Summary

This spec sends three of RareBooks' real business moments to TikTok from the control site, so TikTok ads can learn which clicks turn into shops: a sign up (CompleteRegistration), a shop that is ready and starts its trial (StartTrial), and a shop's first payment (Subscribe). To match an event to the person who clicked the ad, each event carries the ad click id and the TikTok cookie from the visit, plus the owner's email as a one way hash (a scrambled fingerprint TikTok can compare but never read back). The browser pixel stays on rarebooks.cc for page views only, now loading only in production. Everything stays off until its keys are configured, and a TikTok failure never touches a sign up, a payment or PostHog.

## Requirements

**User stories**:
- As the founder, I want TikTok to know which ad clicks became sign ups, trials and paying shops, so that it shows my ads to people like the ones who convert.
- As the founder, I want to test the events before they count, so that a mistake never trains my ads on bad data.
- As a visitor, I want the privacy page to say what goes to TikTok, so that I can trust the site.

**Acceptance criteria**:

*Marketing site (rarebooks-site)*

- **AC-1**: Pixel in production only. `src/components/TiktokPixel.astro` reads `PUBLIC_TIKTOK_PIXEL_ID` with `import { env } from "cloudflare:workers"` inside a `try`/`catch` (as `Layout.astro` reads `PUBLIC_POSTHOG_KEY`), and renders nothing when it is empty or missing. When set, it renders TikTok's base code with that id passed through `define:vars`, calling only `ttq.load(id)` and `ttq.page()`. No page calls `ttq.track`, `ttq.identify` or any conversion event: conversions come only from the control site. `PUBLIC_TIKTOK_PIXEL_ID` is added to `wrangler.toml` (production only, like `PUBLIC_POSTHOG_KEY`) and to `worker-configuration.d.ts`.
- **AC-2**: Click id cookie, set by the server, last click wins. The middleware step that sets `rb_attr` (spec 0037 AC-1, same page `GET` requests, same error handling) also looks for a `ttclid` query parameter. When its trimmed value matches the click id rule (AC-4), the response gets `Set-Cookie: rb_ttclid=<value>; Max-Age=2419200; Path=/; Secure; HttpOnly; SameSite=Lax` with no `Domain` attribute, and `Cache-Control: private, no-store`. Unlike `rb_attr`, an existing `rb_ttclid` is replaced, because TikTok credits the latest click. 2419200 seconds is 28 days, TikTok's longest click window. A missing or bad `ttclid` sets nothing and never removes an existing cookie. Every spec 0037 rule for `rb_attr` applies here too: only page `GET` requests (not `HEAD`, `/api/*`, `/ingest/*` or static files), every landing page server rendered, and `tests/marketing/attribution-coverage.test.ts` extended so it also fails on a layout whose pages would skip the `rb_ttclid` step.
- **AC-3**: Sign up sends the matching data. `src/pages/api/onboarding/signup.ts` adds a `tiktok` object to the `request_site` JSON body, next to `attribution` and `posthog_distinct_id`, holding only the keys that pass AC-4: `ttclid` (from the `rb_ttclid` cookie), `ttp` (from the `_ttp` cookie the TikTok pixel sets on rarebooks.cc), `ip` (the `CF-Connecting-IP` header the route already reads) and `user_agent` (the `User-Agent` header, cut to its first 512 characters). With no key left, no `tiktok` field is sent. Reading these never fails a sign up and there is no retry; `request_site` ignores unknown body keys, so an older control site still accepts the request. The Worker signs exactly the JSON string it sends (spec 0014 AC-8 is unchanged).

*Control site (rarebooks_control)*

- **AC-4**: One cleaning rule on both sides. `ttclid` and `ttp` are trimmed and kept only if they fully match `[A-Za-z0-9._~+/=-]{1,1000}` (Python uses `fullmatch`, so a trailing newline fails). `ip` is kept only if it is a plain IPv4 or IPv6 address with no zone id (`fe80::1%eth0` fails): Python checks `ipaddress.ip_address` and refuses any `%`; the Worker checks the same with its own parser. `user_agent` is ASCII `0x20` to `0x7E` only: the Worker cuts it to its first 512 characters and then checks it; Python drops any value over 512 characters or with any other character. A failed value drops that one key, never the sign up. The rule lives in `rarebooks-site/src/lib/tiktok.ts` and `rarebooks_control/ads.py`, both tested against one fixture `tiktok-cases.json`, kept byte for byte identical in `rarebooks-site/tests/onboarding/` and `rarebooks_control/rarebooks_control/tests/` (its first entry names both paths), and listed with the other identical fixtures in both repos' AGENTS.md. Cases include a real looking click id, an empty string, a value with a space, a trailing newline, a 1001 character value, a bad IP, an IPv6 address, an IPv6 zone id and a non ASCII user agent.
- **AC-5**: Stored once on Books Signup. `onboarding.request_site` accepts an optional `tiktok` as a dict or its JSON text, cleans it with AC-4, and stores `ttclid` in the new field `tiktok_click_id` and `ttp` in `tiktok_ttp`, in the same insert as the row. `ip` and `user_agent` are never stored: they are used only to build the CompleteRegistration event (AC-8). A repeat call that returns the existing row (spec 0014 AC-9) never adds or changes these fields, and nothing writes them after the insert. In the desk both fields are read only, in the collapsible "Source" section that spec 0037 added.
- **AC-6**: One provider. `rarebooks_control/providers/tiktok.py` is the only module that talks to TikTok. Its `send(events: list[dict])` makes one `POST` to `https://business-api.tiktok.com/open_api/v1.3/event/track/` with `requests`, a 10 second timeout and no redirect followed, headers `Access-Token: <tiktok_access_token>` and `Content-Type: application/json`, and the body `{"event_source": "web", "event_source_id": <tiktok_pixel_id>, "data": events}`, plus `"test_event_code": <tiktok_test_event_code>` when that is set. `is_configured()` is true only when both `tiktok_pixel_id` and `tiktok_access_token` are in the site config. The call counts as sent only when the answer is HTTP 200 and its JSON `code` is `0`; anything else, or a network error, is a failure (AC-7). Tests patch `send` and `is_configured`.
- **AC-7**: After commit, never in the way. `ads.queue_conversion(event, signup=None, site=None, props=None, moment=..., ip=None, user_agent=None)` returns at once when `tiktok.is_configured()` is false. `site` is a Books Hosted Site row or its name; a name is read with `frappe.get_doc` inside the guard, as `analytics.queue_event` does. `signup` is the Books Signup row when the caller holds it (`request_site`, `mark_ready`); otherwise it is found with `attribution.site_signup(site.name)` and its `email`, `tiktok_click_id` and `tiktok_ttp` are read by name with `frappe.db.get_value`, so `attribution.py` and `analytics.py` do not change. Call sites need no `try` of their own, since `queue_conversion` catches its own errors. Otherwise it builds the one event as plain JSON (AC-8) right away, inside the caller's transaction and from the rows the caller holds, then calls `frappe.enqueue("rarebooks_control.ads.send_event", queue="short", enqueue_after_commit=True, job_id=f"tiktok:{event_id}", deduplicate=True, event=...)`. The job re-reads nothing. A rolled back transaction sends nothing. Any error while building or queuing, and any failed send, logs one warning line with the `rarebooks_control.ads` logger naming the event, the error type and, when TikTok answered, its `code` and the first 200 characters of its `message` (never the token, the request body, a hash, an IP or a user agent), is not retried, writes no Error Log, and never changes a signed answer, a billing write, an operator email or a PostHog event. It does not depend on PostHog being configured.
- **AC-8**: The event fields. Each event in `data` is:
  - `event`: `CompleteRegistration`, `StartTrial` or `Subscribe` (AC-9);
  - `event_time`: the moment as whole Unix seconds, computed as `calendar.timegm(moment.utctimetuple())`, because every moment here is a naive UTC datetime and `.timestamp()` would read it as server local time;
  - `event_id`: `uuid5` over `"<event>:<Books Signup name>:<moment in ISO 8601>"` with a fixed namespace in `ads.py`, so a rerun is dropped by TikTok;
  - `user.email`: SHA256 hex of the Books Signup `email`, trimmed and lowercased first;
  - `user.external_id`: SHA256 hex of the Books Signup `name`, the same for one person across all three events;
  - `user.ttclid` and `user.ttp`: from `tiktok_click_id` and `tiktok_ttp` when set;
  - `user.ip` and `user.user_agent`: on CompleteRegistration only, from the sign up request, when they passed AC-4;
  - `page.url`: `https://rarebooks.cc/welcome` on CompleteRegistration only (the page where the sign up happens);
  - `properties`: `{}` for CompleteRegistration and StartTrial. For Subscribe: `value` (the amount paid as a JSON number, `float(Decimal(analytics.amount_text(amount, currency)))`: whole TZS, or USD with 2 decimals rounded half up), `currency` (`TZS` or `USD`), and `contents: [{"content_id": <plan name>, "content_type": "product"}]`.
  Only `user.email` and `user.external_id` are hashed (SHA256, lowercase hex). `ttclid`, `ttp`, `ip` and `user_agent` are sent exactly as cleaned, never hashed. No event carries the owner's name, the company name, the shop's address or any amount from a shop's books.
- **AC-9**: Where the events fire.
  - CompleteRegistration: in `onboarding.request_site`, right after the `site_requested` PostHog call and before `frappe.db.commit()`, with the new row, its `requested_on`, and `ip` and `user_agent` from the cleaned `tiktok` body.
  - StartTrial: in `onboarding.mark_ready`, right after the `site_ready` PostHog call, with the row and its `ready_on`. It runs only after the `status != "Preparing"` guard, so a repeat sends nothing.
  - Subscribe: inside `billing.queue_payment_confirmed`, right after its `analytics.queue_event` call, only when `is_renewal` is false, with the payment time (`paid_on`) as the moment. Every provider path that reaches it sends (ClickPesa, PayPal, Lipa Namba through `apply_yearly`); a Mismatch branch never reaches it. No Subscribe is sent when the amount is missing or not above 0 (a ClickPesa answer with no amount, a PayPal trial payment), when the currency is neither `TZS` nor `USD`, or when the payment time is more than 7 days before now (an old Lipa Namba statement line), since TikTok refuses web events that old.
  - For StartTrial and Subscribe the Books Signup is `attribution.site_signup(site.name)` (Ready first, else newest). No event is sent when the site has `exempt` set, when its `pool_status` is set and is not `Claimed` (an unclaimed warm pool site), or when the site has no Books Signup (there is no email to match).
  - Your own sign ups: no event of any kind is sent for a Books Signup whose trimmed, lowercased `email` is in the site config list `tiktok_skip_emails`, so test and demo sign ups (which have no exempt site yet at CompleteRegistration) never train the ads.
- **AC-10**: Privacy. `rarebooks-site/src/pages/privacy.astro` gets a line: "TikTok: when you visit rarebooks.cc, TikTok's pixel records the pages you view. If you came from a TikTok ad, we keep the ad's click id in a cookie (`rb_ttclid`) for up to 28 days. When you sign up, when your shop is ready and when you first pay, we tell TikTok, with your email as a one way hash (TikTok can match it but cannot read it), so we can measure our ads. Your name, your shop's name and anything in your books are never sent." Spec 0027's rule that no email leaves the control site gains one written exception: "except the hashed email in TikTok conversion events (spec 0039); PostHog still never receives an email in any form."
- **AC-11**: Off by default. With no `PUBLIC_TIKTOK_PIXEL_ID`, no pixel loads. With no `tiktok_pixel_id` or no `tiktok_access_token` on the control site, nothing is sent to TikTok, and no job is queued. Every existing test and CI run passes with none set.
- **AC-12**: Proven on staging first. With `tiktok_test_event_code` set on the staging control site, one sign up from a URL carrying a `ttclid`, then the shop becoming ready, then a first ClickPesa payment, shows all three events in TikTok Events Manager's Test events tab, each with the hashed email received and the click id on all three. `ttp` is not proven on staging (the pixel loads only in production, AC-1); it is checked on the first production sign up from an ad. If TikTok refuses `TZS` as a currency for Subscribe, a TZS payment is sent in USD instead: `value` is the TZS amount divided by the site config number `tiktok_tzs_per_usd`, rounded half up to cents, and with no rate set no Subscribe is sent for a TZS payment. The result is recorded in this spec's Follow-up.

## Decision

**Chosen option**: Option 1: Server events from the control site, through one provider module and an after commit queue of its own, with click id and hashed email matching.

The control site already knows the three moments that matter and already sends them to PostHog after commit; TikTok gets the same moments from a separate small module, so the two never block each other and only TikTok receives a hashed email.

**Implementation skills**: `frappe-app-dev` (the Books Signup fields, `request_site`, the queue) · `code-style` (`frappe/skills`, `.agents/skills/code-style/`) · `workers-best-practices` (`cloudflare/skills`, `rarebooks-site/.agents/skills/workers-best-practices/`, the cookie in the middleware and the reads in `signup.ts`)

## Rationale

Reasoning and options: see [rationale.md](rationale.md).

## Feature design

**Data model sketch**:

| DocType | Repo | New field | Type | Required | Notes |
|---|---|---|---|---|---|
| Books Signup | rarebooks_control | `tiktok_click_id` | Small Text | nullable | read only; set once by `request_site`; in the "Source" section; cleared by a future anonymizer |
| Books Signup | rarebooks_control | `tiktok_ttp` | Small Text | nullable | read only; set once; in the "Source" section; cleared by a future anonymizer |

No new DocType, no relationship, no index (both are read only through the row's own name). Small Text, not Data, because TikTok does not publish a maximum length for either id. TikTok is the store for events; nothing about a sent event is kept in MariaDB.

The browser cookie `rb_ttclid` (not a table): the raw click id, `HttpOnly`, host only, 28 days, last click wins.

**State transitions**: none. Each event is sent once, at a transition that already exists: Books Signup inserted (CompleteRegistration), Books Signup Preparing → Ready (StartTrial), Books Hosted Site's first confirmed payment (Subscribe).

**API surface**:

| Endpoint or function | Method | Key inputs | Key outputs | Auth | Key errors |
|---|---|---|---|---|---|
| `POST /api/onboarding/signup` (rarebooks-site, existing) | POST | reads cookies `rb_ttclid`, `_ttp`; headers `CF-Connecting-IP`, `User-Agent` | unchanged | Clerk session (unchanged) | unchanged; a bad TikTok value is dropped, never an error |
| `onboarding.request_site` (control, existing, signed) | POST | `tiktok`: `{ttclid?, ttp?, ip?, user_agent?}` (opt, dict or JSON text) | unchanged | marketing secret signature (spec 0014 AC-8, unchanged) | unchanged; a bad `tiktok` is ignored, never a refusal |
| `ads.queue_conversion(event, signup, site, props, moment, ip, user_agent)` | function | as named | none; queues one job | internal | never raises |
| `ads.send_event(event)` | job | the built event dict | none | internal (short queue) | logs one warning on failure |
| `providers.tiktok.send(events)` | function | list of event dicts | none | `Access-Token` header | raises on non 200 or `code != 0`, caught by `send_event` |
| `https://business-api.tiktok.com/open_api/v1.3/event/track/` | POST | `event_source`, `event_source_id`, `data`, `test_event_code?` | `{code, message}` | `Access-Token` | 401 bad token, `code != 0` bad payload |

**Value sourcing**:

| Action | Value produced | Source |
|---|---|---|
| Pixel | pixel id | `PUBLIC_TIKTOK_PIXEL_ID` Worker var |
| Middleware | `rb_ttclid` value | the `ttclid` query parameter of the landing URL |
| `signup.ts` | `ttclid` | `rb_ttclid` cookie |
| `signup.ts` | `ttp` | `_ttp` cookie, written by TikTok's pixel on rarebooks.cc |
| `signup.ts` | `ip` | `CF-Connecting-IP` header |
| `signup.ts` | `user_agent` | `User-Agent` header, first 512 characters |
| All events | `event_time` | CompleteRegistration: Books Signup `requested_on`; StartTrial: `ready_on`; Subscribe: the provider payment time passed to `queue_payment_confirmed` |
| All events | `event_id` | derived: `uuid5(ads.NAMESPACE, "<event>:<signup name>:<moment ISO>")` |
| All events | `user.email` | derived: SHA256 of Books Signup `email`, trimmed, lowercased |
| All events | `user.external_id` | derived: SHA256 of Books Signup `name` |
| All events | `user.ttclid`, `user.ttp` | Books Signup `tiktok_click_id`, `tiktok_ttp` |
| CompleteRegistration | `user.ip`, `user.user_agent` | the cleaned `tiktok` body of that `request_site` call (never stored) |
| CompleteRegistration | `page.url` | constant `https://rarebooks.cc/welcome` in `ads.py` |
| StartTrial, Subscribe | which Books Signup | `attribution.site_signup(site.name)`, Ready first, else newest |
| Subscribe | `value` | the payment `amount` through `analytics.amount_text`, as a number |
| Subscribe | `currency` | the payment `currency` (`TZS` or `USD`, anything else sends nothing); USD fallback rate from site config `tiktok_tzs_per_usd` (AC-12) |
| Subscribe | `contents[0].content_id` | the plan name passed to `queue_payment_confirmed` |
| Subscribe | too old to send | `paid_on` against `signing.utc_now()`, 7 days |
| StartTrial, Subscribe | email and TikTok ids | `frappe.db.get_value("Books Signup", <site_signup name>, ["email", "tiktok_click_id", "tiktok_ttp"])` |
| All events | skip list | site config `tiktok_skip_emails` (list of emails) |
| Subscribe | first payment or not | `is_renewal` already computed in `billing` (whether `last_payment_on` was set before the update) |
| Exclusion | exempt | Books Hosted Site `exempt` |
| Provider | endpoint, token, pixel id, test code | constant URL in `providers/tiktok.py`; site config `tiktok_access_token`, `tiktok_pixel_id`, `tiktok_test_event_code` |

**Key invariants**:
- Only `providers/tiktok.py` talks to TikTok; only `ads.py` builds TikTok events.
- No plain email, name, company name, shop address or shop books amount ever goes to TikTok; the email only as a SHA256 hash.
- PostHog never receives an email in any form; nothing in `analytics.py` changes.
- `tiktok_click_id` and `tiktok_ttp` are written once, in the `request_site` insert, and never after.
- IP and user agent are never stored on the control site.
- A rolled back transaction sends nothing; the same moment is never sent twice with a different `event_id`.
- Exempt sites send no StartTrial and no Subscribe.
- A TikTok failure never changes a sign up, a payment, an email or PostHog.

**Security model**: No new endpoint and no new role. `request_site` stays a signed guest endpoint for the Worker only (spec 0014 AC-8). The two new Books Signup fields follow the doctype's existing permissions (System Manager and Billing Manager read; nobody edits, as the fields are read only). The TikTok access token lives only in the control site's site config, never in either repo, never in a log line, never in the desk. Hashed email is personal data under GDPR and Tanzania's Personal Data Protection Act 2022, so the privacy line (AC-10) names it plainly. No consent banner, the same call as spec 0022 and spec 0037.

**Configuration required**:
- `PUBLIC_TIKTOK_PIXEL_ID` (rarebooks-site, `wrangler.toml` production var): the pixel id `DCFECLJC77U3TBBAFI10`; unset in dev and previews.
- `tiktok_pixel_id` (control site config): the same pixel id, as `event_source_id`.
- `tiktok_access_token` (control site config): the Events API token generated in TikTok Events Manager (step 1 of TikTok's email). TikTok shows it once, so copy it straight into the site config.
- `tiktok_test_event_code` (control site config, staging only): from the Test events tab; remove it in production.
- `tiktok_tzs_per_usd` (control site config): only if AC-12 finds TZS refused.
- `tiktok_skip_emails` (control site config): your own and demo sign up emails, never sent to TikTok.

**Critical test scenarios**:
- Happy path: a sign up with `rb_ttclid` and `_ttp` cookies queues one CompleteRegistration after commit, whose body has the hashed email, external id, click id, ttp, IP, user agent and `page.url`, and stores the two ids on Books Signup; `mark_ready` then queues a StartTrial and a first payment queues a Subscribe with value and currency, verifies **AC-3**, **AC-5**, **AC-8**, **AC-9**
- Failure case: `providers.tiktok.send` raises (timeout, 401, `code != 0`): the sign up answer, the payment write, the receipt email and the PostHog job are unchanged, one warning is logged without the token or body, verifies **AC-7**
- Failure case: a transaction that rolls back after `queue_conversion` sends nothing, verifies **AC-7**
- Edge: `event_time` for a naive UTC moment equals its true Unix time whatever the server time zone; a payment 8 days old, with no amount, with amount 0 or in another currency sends no Subscribe; an email in `tiktok_skip_emails` sends nothing, verifies **AC-8**, **AC-9**
- Edge: a renewal sends no Subscribe; an exempt site sends no StartTrial or Subscribe; a second `mark_ready` sends nothing; a repeat `request_site` does not change stored ids, verifies **AC-5**, **AC-9**
- Edge: bad `ttclid` (space, 1001 characters), bad IP, missing cookies: that key is dropped and the sign up succeeds, verifies **AC-2**, **AC-3**, **AC-4**
- Edge: a newer ad click replaces `rb_ttclid`; a URL with no `ttclid` keeps the old one, verifies **AC-2**
- Off: no TikTok config sends and queues nothing; no `PUBLIC_TIKTOK_PIXEL_ID` renders no pixel, verifies **AC-1**, **AC-11**
- Privacy: no event body contains the plain email, the owner's name, the company name or the shop address, verifies **AC-8**, **AC-10**

## Build plan

Ordered as tracer bullets: first one real event end to end into TikTok's Test events tab, then the matching data, then the other two events, then the polish.

1. Thin thread, control site: `providers/tiktok.py` (`is_configured`, `send`), `ads.py` (`queue_conversion`, `send_event`, the hashing, `event_id` and the cleaning rule), and the CompleteRegistration call in `request_site` with hashed email and external id only. Tests patch `send`. Set the staging site config with the token, pixel id and test event code, sign up once, and see the event in Test events, satisfies **AC-6**, **AC-7**, **AC-8**, **AC-9**, **AC-11**
2. Matching data from the Worker: `src/lib/tiktok.ts` (the cleaning rule and the cookie reads), the `rb_ttclid` step in the middleware, the `tiktok` body in `signup.ts`, the shared `tiktok-cases.json` fixture and the extended coverage test, with node tests, satisfies **AC-2**, **AC-3**, **AC-4**
3. Control site side of matching: the two Books Signup fields (one migration), `request_site` storing them and passing `ip` and `user_agent` to CompleteRegistration, the same cleaning cases in Python tests, satisfies **AC-4**, **AC-5**, **AC-8**
4. StartTrial in `mark_ready` and Subscribe in `queue_payment_confirmed` (first payment only, exempt and no signup skipped), satisfies **AC-8**, **AC-9**
5. Pixel gate: `TiktokPixel.astro` reads `PUBLIC_TIKTOK_PIXEL_ID`; add it to `wrangler.toml` production vars and `worker-configuration.d.ts`, satisfies **AC-1**, **AC-11**
6. Privacy line on `privacy.astro`, and edit spec 0027's own text (its AC-16 and key invariants) to add the written exception, satisfies **AC-10**
7. Staging proof: the full run of AC-12 with a `ttclid` URL and a real ClickPesa test payment; record the TZS result in Follow-up and add the USD fallback if needed, then remove `tiktok_test_event_code` and set the production config, satisfies **AC-12**
8. Update the control repo `AGENTS.md` rules with the TikTok provider line (only `providers/tiktok.py` talks to TikTok, token from site config, never logged) through /sync, satisfies **AC-6**

## Consequences

**Positive**:
- TikTok optimizes on real sign ups and paying shops, not on page views, which is what makes ad spend efficient.
- Server events survive ad blockers and browsers that block third party scripts, which the pixel alone does not.
- Same shape as PostHog's control events, so it is one more provider, not a new system.

**Negative / tradeoffs**:
- The email now leaves the control site, hashed. A hash of an email is still personal data; the privacy page must say so, and it breaks the clean "no email leaves" rule of spec 0027 (now with one written exception).
- Two more ids sit on Books Signup and must be cleared by the future anonymizer.
- Ads only reach a few sign ups a week at first, which may be too few for TikTok to optimize on StartTrial or Subscribe; CompleteRegistration carries the early learning.
- No retry: a TikTok outage during a sign up loses that one conversion for good.

**Neutral**:
- One Books Signup migration in the control repo; no change in `/books`.
- One new production var on the marketing Worker and four site config keys on the control site.

## Follow-up

- [ ] Generate the Events API access token in TikTok Events Manager and put it in the staging control site config (`tiktok_access_token`), with `tiktok_pixel_id` and `tiktok_test_event_code`, before build step 1.
- [ ] In TikTok Ads Manager, optimize campaigns on CompleteRegistration first; move to Subscribe once it reaches roughly 50 events a week (TikTok's usual learning threshold, verify in Ads Manager).
- [ ] Record the AC-12 result here: whether TikTok accepts `TZS` for Subscribe.
- [ ] Amend the scope's open follow-up "Anonymize Books Signup rows some time after their site is removed" to clear `tiktok_click_id` and `tiktok_ttp` (unlike the `utm_*` fields, which are kept).
- [ ] Confirm the payload against TikTok's Payload Helper during build step 1; the field names above (including `properties.contents` and the 7 day limit) follow Events API v1.3 as of this writing.
- [ ] Revisit StartTrial once there is volume: it fires minutes after CompleteRegistration, so its value is that it leaves out failed sign ups. Drop it if Ads Manager never uses it.
- [ ] Revisit no retry: `event_id` makes one retry on a network error or a 5xx safe, if lost events turn out to matter.
