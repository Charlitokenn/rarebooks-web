# 0039. Ad conversions for TikTok and Meta

**Date**: 2026-12-14
**Status**: Proposed
**Amended**: 2026-12-14, by the founder: Meta's Conversions API added next to TikTok's Events API, with the same three events, call sites and skip rules (was "TikTok ads conversions through the Events API").

## Summary

This spec sends three of RareBooks' real business moments from the control site to both TikTok and Meta (Facebook and Instagram ads), so their ad systems learn which clicks turn into shops: a sign up (CompleteRegistration), a shop that is ready and starts its trial (StartTrial), and a shop's first payment (Subscribe). To match an event to the person who clicked an ad, each event carries that network's ad click id and browser cookie from the visit, plus the owner's email as a one way hash (a scrambled fingerprint the network can compare but never read back). Both browser pixels stay on rarebooks.cc for page views only, loading only in production. Each network stays off until its keys are configured, and a failure at either never touches a sign up, a payment, PostHog or the other network.

## Requirements

**User stories**:
- As the founder, I want TikTok and Meta to know which ad clicks became sign ups, trials and paying shops, so that they show my ads to people like the ones who convert.
- As the founder, I want to test the events before they count, so that a mistake never trains my ads on bad data.
- As a visitor, I want the privacy page to say what goes to TikTok and Meta, so that I can trust the site.

**Acceptance criteria**:

*Marketing site (rarebooks-site)*

- **AC-1**: Pixels in production only. `src/components/TiktokPixel.astro` reads `PUBLIC_TIKTOK_PIXEL_ID` and `src/components/MetaPixel.astro` reads `PUBLIC_META_PIXEL_ID`, each with `import { env } from "cloudflare:workers"` inside a `try`/`catch` (as `Layout.astro` reads `PUBLIC_POSTHOG_KEY`), and each renders nothing when its id is empty or missing. When set, each renders its network's base code with the id passed through `define:vars` (the Meta `<noscript>` image uses the same id), calling only `ttq.load(id)` and `ttq.page()` for TikTok, and `fbq('init', id)` and `fbq('track', 'PageView')` for Meta. The Meta pixel id hardcoded in today's `MetaPixel.astro` (script and `<noscript>` image) and the TikTok id hardcoded in `TiktokPixel.astro` both move to these vars; `Layout.astro` and `WelcomeLayout.astro` need no change. Automatic advanced matching and automatic events (or their TikTok counterparts) are switched off in both Events Managers, so the pixels send page views and nothing else. No page calls `ttq.track`, `ttq.identify`, or `fbq('track')` with any other event: conversions come only from the control site. Both vars are added to `wrangler.toml` (production only, like `PUBLIC_POSTHOG_KEY`) and to `worker-configuration.d.ts`.
- **AC-2**: Click id cookies, set by the server, last click wins. The middleware step that sets `rb_attr` (spec 0037 AC-1, same page `GET` requests, same error handling) also looks for two query parameters. A `ttclid` whose trimmed value passes AC-4 gives `Set-Cookie: rb_ttclid=<value>; Max-Age=2419200` (28 days, TikTok's longest click window). An `fbclid` whose trimmed value passes AC-4 gives `Set-Cookie: rb_fbc=fb.1.<now in Unix milliseconds>.<fbclid>; Max-Age=7776000` (90 days, Meta's own `_fbc` lifetime), in the `fbc` format Meta's pixel writes. Both cookies also carry `Path=/; Secure; HttpOnly; SameSite=Lax` with no `Domain` attribute, and a response that sets either gets `Cache-Control: private, no-store`. Unlike `rb_attr`, an existing cookie is replaced by a newer click, because both networks credit the latest click. A click id equal to the one already stored (a reload of the same ad link) sets nothing, so the `rb_fbc` click time stays the time of the first visit. A missing or bad parameter sets nothing and never removes an existing cookie. Every spec 0037 rule for `rb_attr` applies here too: only page `GET` requests (not `HEAD`, `/api/*`, `/ingest/*` or static files), every landing page server rendered, and `tests/marketing/attribution-coverage.test.ts` extended so it also fails on a layout whose pages would skip this step.
- **AC-3**: Sign up sends the matching data. `src/pages/api/onboarding/signup.ts` adds an `ads` object to the `request_site` JSON body, next to `attribution` and `posthog_distinct_id`, holding only the keys that pass AC-4: `ttclid` (from `rb_ttclid`), `ttp` (from the `_ttp` cookie the TikTok pixel sets), `fbc` (from `rb_fbc`, else from the `_fbc` cookie the Meta pixel sets; when both exist and differ, `rb_fbc` wins), `fbp` (from the `_fbp` cookie the Meta pixel sets), `ip` (the `CF-Connecting-IP` header the route already reads) and `user_agent` (the `User-Agent` header, cut to its first 512 characters). With no key left, no `ads` field is sent. Reading these never fails a sign up and there is no retry; `request_site` ignores unknown body keys, so an older control site still accepts the request. The Worker signs exactly the JSON string it sends (spec 0014 AC-8 is unchanged).

*Control site (rarebooks_control)*

- **AC-4**: One cleaning rule on both sides. `ttclid`, `ttp` and `fbclid` are trimmed and kept only if they fully match `[A-Za-z0-9._~+/=-]{1,1000}`. `fbc` and `fbp` are trimmed and kept only if they fully match `fb\.[0-9]\.[0-9]{1,16}\.[A-Za-z0-9._~+/=-]{1,1000}`. Python uses `fullmatch`, so a trailing newline fails. `ip` is kept only if it is a plain IPv4 or IPv6 address with no zone id (`fe80::1%eth0` fails): Python checks `ipaddress.ip_address` and refuses any `%`; the Worker checks the same with its own parser. `user_agent` is ASCII `0x20` to `0x7E` only: the Worker cuts it to its first 512 characters and then checks it; Python drops any value over 512 characters or with any other character. A failed value drops that one key, never the sign up. The rule lives in `rarebooks-site/src/lib/ads.ts` and `rarebooks_control/ads.py`, both tested against one fixture `ads-cases.json`, kept byte for byte identical in `rarebooks-site/tests/onboarding/` and `rarebooks_control/rarebooks_control/tests/` (its first entry names both paths), and listed with the other identical fixtures in both repos' AGENTS.md. Cases include a real looking click id, a real looking `fbc` and `fbp`, an `fbc` with a bad prefix, an empty string, a value with a space, a trailing newline, a 1001 character value, a bad IP, an IPv6 address, an IPv6 zone id and a non ASCII user agent.
- **AC-5**: Stored once on Books Signup. `onboarding.request_site` accepts an optional `ads` as a dict or its JSON text, cleans it with AC-4, and stores `ttclid` in the new field `tiktok_click_id`, `ttp` in `tiktok_ttp`, `fbc` in `meta_fbc` and `fbp` in `meta_fbp`, in the same insert as the row. `ip` and `user_agent` are never stored: they are used only to build the CompleteRegistration events (AC-8). A repeat call that returns the existing row (spec 0014 AC-9) never adds or changes these fields, and nothing writes them after the insert. In the desk all four are read only, in the collapsible "Source" section that spec 0037 added.
- **AC-6**: One provider per network.
  - `rarebooks_control/providers/tiktok.py` is the only module that talks to TikTok. Its `send(events: list[dict])` makes one `POST` to `https://business-api.tiktok.com/open_api/v1.3/event/track/` with headers `Access-Token: <tiktok_access_token>` and `Content-Type: application/json`, and the body `{"event_source": "web", "event_source_id": <tiktok_pixel_id>, "data": events}`, plus `"test_event_code": <tiktok_test_event_code>` when set. It counts as sent only when the answer is HTTP 200 and its JSON `code` is `0`.
  - `rarebooks_control/providers/meta.py` is the only module that talks to Meta. Its `send(events: list[dict])` makes one `POST` to `https://graph.facebook.com/<GRAPH_VERSION>/<meta_pixel_id>/events` with `Content-Type: application/json` and the body `{"data": events, "access_token": <meta_access_token>}`, plus `"test_event_code": <meta_test_event_code>` when set. The token goes in the body, never in the URL, so it never shows in a proxy or request log. `GRAPH_VERSION` is a constant in that module, set to Meta's current Graph API version when it is built and changed only on purpose. `GRAPH_VERSION` is filled in during build step 2 with the newest version in Meta's Graph API changelog, written into this spec's Follow-up, and a test asserts the request URL uses it. It counts as sent only when the answer is HTTP 200 and its JSON has `events_received` equal to the number of events sent; a missing `events_received` is a failure.
  - Both use `requests` with a 10 second timeout and no redirect followed. Each has `is_configured()`, true only when its pixel id and access token are both in the site config (`tiktok_pixel_id` and `tiktok_access_token`, or `meta_pixel_id` and `meta_access_token`). Anything else, or a network error, is a failure (AC-7). Tests patch each provider's `send` and `is_configured`.
- **AC-7**: After commit, never in the way. `ads.queue_conversion(event, signup=None, site=None, props=None, moment=..., ip=None, user_agent=None)` returns at once when neither provider `is_configured()`. `site` is a Books Hosted Site row or its name; a name is read with `frappe.get_doc` inside the guard, as `analytics.queue_event` does. `signup` is the Books Signup row when the caller holds it (`request_site`, `mark_ready`); otherwise it is found with `attribution.site_signup(site.name)` and its `email`, `tiktok_click_id`, `tiktok_ttp`, `meta_fbc` and `meta_fbp` are read by name with `frappe.db.get_value`, so `attribution.py` and `analytics.py` do not change. Call sites need no `try` of their own, since `queue_conversion` catches its own errors. For each configured provider it builds that network's event as plain JSON (AC-8) right away, inside the caller's transaction and from the rows the caller holds, then calls `frappe.enqueue("rarebooks_control.ads.send_event", queue="short", enqueue_after_commit=True, job_id=f"{network}:{event_id}", deduplicate=True, network=network, event=...)`, one job per network, so one network failing never stops the other. The body is serialized with `json.dumps(..., allow_nan=False)`, so a bad number fails while building and logs a warning instead of sending invalid JSON. The job re-reads nothing. A rolled back transaction sends nothing. Any error while building or queuing, and any failed send, logs one warning line with the `rarebooks_control.ads` logger naming the network, the event, the error type and, when the network answered, its error code, the first 200 characters of its message and, for Meta, `fbtrace_id` (never a token, the request body, a hash, an IP or a user agent), is not retried, writes no Error Log, and never changes a signed answer, a billing write, an operator email, a PostHog event or the other network's job. It does not depend on PostHog being configured.
- **AC-8**: The event fields. Both networks get the same `event_id`: `uuid5` over `"<event>:<Books Signup name>:<moment in ISO 8601>"` with a fixed namespace in `ads.py`, so a rerun is dropped. The event time is the moment as whole Unix seconds, computed as `calendar.timegm(moment.utctimetuple())`, because every moment here is a naive UTC datetime and `.timestamp()` would read it as server local time; it is capped at the current time, so a provider clock running ahead never sends a future time. A missing or non datetime moment, or a Books Signup `email` that is blank after trimming, skips the event with one warning. Only the email and the external id are hashed (SHA256, lowercase hex: the Books Signup `email` trimmed and lowercased first, and the Books Signup `name`); click ids, browser cookies, IP and user agent are sent exactly as cleaned, never hashed. No event carries the owner's name, the company name, the shop's address or any amount from a shop's books.
  - TikTok, each item in `data`: `event` (`CompleteRegistration`, `StartTrial` or `Subscribe`), `event_time`, `event_id`, `user.email`, `user.external_id`, `user.ttclid` and `user.ttp` when stored, `user.ip` and `user.user_agent` on CompleteRegistration only, `page.url` = `https://rarebooks.cc/welcome` on CompleteRegistration only, and `properties`: `{}` for CompleteRegistration and StartTrial; for Subscribe, `value`, `currency` and `contents: [{"content_id": <plan name>, "content_type": "product"}]`.
  - Meta, each item in `data`: `event_name` (the same three names, all Meta standard events), `event_time`, `event_id`, `user_data.em` = `[<email hash>]`, `user_data.external_id` = `[<name hash>]` (the pixel never sets an external id, so nothing in the browser can disagree with it), `user_data.fbc` and `user_data.fbp` when stored, and `custom_data` as below. CompleteRegistration has `action_source: "website"`, `event_source_url: "https://rarebooks.cc/welcome"`, and `user_data.client_ip_address` and `user_data.client_user_agent` from the sign up request (Meta requires a user agent for a website event, so a CompleteRegistration with no cleaned `user_agent` is sent with `action_source: "system_generated"` and no `event_source_url` instead, still with `client_ip_address` when the IP passed). StartTrial and Subscribe have `action_source: "system_generated"`, since they happen on the control site after the visit and no user agent is stored. `custom_data` is `{}` for CompleteRegistration and StartTrial; for Subscribe, `value`, `currency`, `content_ids: [<plan name>]` and `content_type: "product"`.
  - `value` for both is the amount paid as a JSON number, `float(Decimal(analytics.amount_text(amount, currency)))`, called only after the amount is known to be present (`Decimal(None)` would raise): whole TZS, or USD with 2 decimals rounded half up; `currency` is the uppercase ISO code `TZS` or `USD`.
- **AC-9**: Where the events fire.
  - CompleteRegistration: in `onboarding.request_site`, right after the `site_requested` PostHog call and before `frappe.db.commit()`, with the new row, its `requested_on`, and `ip` and `user_agent` from the cleaned `ads` body.
  - StartTrial: in `onboarding.mark_ready`, right after the `site_ready` PostHog call, with the Books Signup row `mark_ready` already holds (passed as `signup`, never looked up again) and its `ready_on`. It runs only after the `status != "Preparing"` guard, so a repeat sends nothing.
  - Subscribe: inside `billing.queue_payment_confirmed`, right after its `analytics.queue_event` call, only when `is_renewal` is false, with the payment time (`paid_on`) as the moment. Every provider path that reaches it sends (ClickPesa, PayPal, Lipa Namba through `apply_yearly`); a Mismatch branch never reaches it. No Subscribe is sent when the amount is missing or not above 0 (a ClickPesa answer with no amount, a PayPal trial payment), when the currency is neither `TZS` nor `USD`, or when the payment time is more than 7 days before now (an old Lipa Namba statement line), since both networks refuse events that old.
  - For Subscribe the Books Signup is `attribution.site_signup(site.name)` (Ready first, else newest). For StartTrial and Subscribe, no event is sent when the site has `exempt` set, when its `pool_status` is set and is not `Claimed` (an unclaimed warm pool site), or when the site has no Books Signup (there is no email to match).
  - Your own sign ups: no event of any kind, to either network, is sent for a Books Signup whose trimmed, lowercased `email` is in the site config list `ads_skip_emails`, so test and demo sign ups (which have no exempt site yet at CompleteRegistration) never train the ads.
- **AC-10**: Privacy. `rarebooks-site/src/pages/privacy.astro` gets a line: "TikTok and Meta (Facebook and Instagram): when you visit rarebooks.cc, their pixels record the pages you view. If you came from one of their ads, we keep the ad's click id in a cookie (`rb_ttclid` for up to 28 days, `rb_fbc` for up to 90 days). When you sign up, when your shop is ready and when you first pay, we tell them, with your email as a one way hash (they can match it but cannot read it), so we can measure our ads. Your name, your shop's name and anything in your books are never sent." Spec 0027's rule that no email leaves the control site gains one written exception: "except the hashed email in TikTok and Meta conversion events (spec 0039); PostHog still never receives an email in any form."
- **AC-11**: Off by default, each network on its own. With no `PUBLIC_TIKTOK_PIXEL_ID` or `PUBLIC_META_PIXEL_ID`, that pixel does not load. With no pixel id or no access token for a network on the control site, nothing is sent to that network and no job is queued for it; the other network works as configured. Every existing test and CI run passes with none set.
- **AC-12**: Proven on staging first. With `tiktok_test_event_code` and `meta_test_event_code` set on the staging control site, one sign up from a URL carrying both a `ttclid` and an `fbclid`, then the shop becoming ready, then a first ClickPesa payment, shows all three events in TikTok Events Manager's Test events tab and in Meta Events Manager's Test events tab, each with the hashed email received and that network's click id on all three. `ttp` and `fbp` are not proven on staging (the pixels load only in production, AC-1); they are checked on the first production sign up from an ad. A refused TZS is recognized by the answer, not guessed: TikTok a non zero `code` whose message names the currency, Meta a 400 whose `error.message` names the currency; any other refusal is an ordinary failure (AC-7). If either network refuses `TZS` as a currency for Subscribe, that network gets a TZS payment in USD instead: `value` is the TZS amount divided by the site config number `ads_tzs_per_usd`, rounded half up to cents, and with no rate set that network gets no Subscribe for a TZS payment. The result for each network is recorded in this spec's Follow-up.
- **AC-13**: No test code left in production. `ads.daily` (added to `scheduler_events["daily"]`) logs one warning with the `rarebooks_control.ads` logger for each network whose test event code is set while the site is not in developer mode, since every event carrying a test code is dropped from real ad optimization.

## Decision

**Chosen option**: Option 1: Server events from the control site, one shared builder (`ads.py`) and one provider module per network, each sent by its own after commit job, with click id and hashed email matching.

The control site already knows the three moments that matter and already sends them to PostHog after commit; TikTok and Meta get the same moments from a separate small module, so none of the three blocks another and only the ad networks receive a hashed email.

**Implementation skills**: `frappe-app-dev` (the Books Signup fields, `request_site`, the queue) · `code-style` (`frappe/skills`, `.agents/skills/code-style/`) · `workers-best-practices` (`cloudflare/skills`, `rarebooks-site/.agents/skills/workers-best-practices/`, the cookies in the middleware and the reads in `signup.ts`)

## Rationale

Reasoning and options: see [rationale.md](rationale.md).

## Feature design

**Data model sketch**:

| DocType | Repo | New field | Type | Required | Notes |
|---|---|---|---|---|---|
| Books Signup | rarebooks_control | `tiktok_click_id` | Small Text | nullable | read only; set once by `request_site`; in the "Source" section; cleared by a future anonymizer |
| Books Signup | rarebooks_control | `tiktok_ttp` | Small Text | nullable | read only; set once; "Source" section; cleared by a future anonymizer |
| Books Signup | rarebooks_control | `meta_fbc` | Small Text | nullable | read only; set once; "Source" section; cleared by a future anonymizer |
| Books Signup | rarebooks_control | `meta_fbp` | Small Text | nullable | read only; set once; "Source" section; cleared by a future anonymizer |

No new DocType, no relationship, no index (all four are read only through the row's own name). Small Text, not Data, because neither network publishes a maximum length for these ids. The networks are the store for events; nothing about a sent event is kept in MariaDB.

Browser cookies (not tables), both `HttpOnly`, host only, last click wins: `rb_ttclid` (the raw TikTok click id, 28 days) and `rb_fbc` (`fb.1.<ms>.<fbclid>`, 90 days).

**State transitions**: none. Each event is sent once, at a transition that already exists: Books Signup inserted (CompleteRegistration), Books Signup Preparing → Ready (StartTrial), Books Hosted Site's first confirmed payment (Subscribe).

**API surface**:

| Endpoint or function | Method | Key inputs | Key outputs | Auth | Key errors |
|---|---|---|---|---|---|
| `POST /api/onboarding/signup` (rarebooks-site, existing) | POST | reads cookies `rb_ttclid`, `_ttp`, `rb_fbc`, `_fbc`, `_fbp`; headers `CF-Connecting-IP`, `User-Agent` | unchanged | Clerk session (unchanged) | unchanged; a bad value is dropped, never an error |
| `onboarding.request_site` (control, existing, signed) | POST | `ads`: `{ttclid?, ttp?, fbc?, fbp?, ip?, user_agent?}` (opt, dict or JSON text) | unchanged | marketing secret signature (spec 0014 AC-8, unchanged) | unchanged; a bad `ads` is ignored, never a refusal |
| `ads.queue_conversion(event, signup, site, props, moment, ip, user_agent)` | function | as named | none; queues one job per configured network | internal | never raises |
| `ads.send_event(network, event)` | job | `"tiktok"` or `"meta"`, the built event dict | none | internal (short queue) | logs one warning on failure |
| `providers.tiktok.send(events)` | function | list of event dicts | none | `Access-Token` header | raises on non 200 or `code != 0`, caught by `send_event` |
| `providers.meta.send(events)` | function | list of event dicts | none | `access_token` in the body | raises on non 200 or a short `events_received`, caught by `send_event` |
| `https://business-api.tiktok.com/open_api/v1.3/event/track/` | POST | `event_source`, `event_source_id`, `data`, `test_event_code?` | `{code, message}` | `Access-Token` | 401 bad token, `code != 0` bad payload |
| `https://graph.facebook.com/<GRAPH_VERSION>/<meta_pixel_id>/events` | POST | `data`, `access_token`, `test_event_code?` | `{events_received, fbtrace_id}` | `access_token` | 400 with `error.message` for a bad payload or token |

**Value sourcing**:

| Action | Value produced | Source |
|---|---|---|
| Pixels | pixel ids | `PUBLIC_TIKTOK_PIXEL_ID`, `PUBLIC_META_PIXEL_ID` Worker vars |
| Middleware | `rb_ttclid` value | the `ttclid` query parameter of the landing URL |
| Middleware | `rb_fbc` value | `fb.1.` + the server's current Unix milliseconds + `.` + the `fbclid` query parameter |
| `signup.ts` | `ttclid`, `ttp` | `rb_ttclid` cookie; `_ttp` cookie, written by TikTok's pixel on rarebooks.cc |
| `signup.ts` | `fbc` | `rb_fbc` cookie, else `_fbc` cookie written by Meta's pixel |
| `signup.ts` | `fbp` | `_fbp` cookie, written by Meta's pixel |
| `signup.ts` | `ip` | `CF-Connecting-IP` header |
| `signup.ts` | `user_agent` | `User-Agent` header, first 512 characters |
| All events | event time (capped at now) | CompleteRegistration: Books Signup `requested_on`; StartTrial: `ready_on`; Subscribe: the provider payment time passed to `queue_payment_confirmed` |
| All events | `event_id` | derived: `uuid5(ads.NAMESPACE, "<event>:<signup name>:<moment ISO>")`, the same for both networks |
| All events | email hash | derived: SHA256 of Books Signup `email`, trimmed, lowercased |
| All events | external id hash | derived: SHA256 of Books Signup `name` |
| All events | click ids and browser cookies | Books Signup `tiktok_click_id`, `tiktok_ttp`, `meta_fbc`, `meta_fbp` |
| CompleteRegistration | IP and user agent | the cleaned `ads` body of that `request_site` call (never stored) |
| CompleteRegistration | page URL, `event_source_url` | constant `https://rarebooks.cc/welcome` in `ads.py` |
| Meta events | `action_source` | `website` for CompleteRegistration with a user agent; else `system_generated` |
| StartTrial | which Books Signup | the row `mark_ready` holds |
| Subscribe | which Books Signup | `attribution.site_signup(site.name)`, Ready first, else newest |
| Subscribe | email and stored ids | `frappe.db.get_value("Books Signup", <site_signup name>, ["email", "tiktok_click_id", "tiktok_ttp", "meta_fbc", "meta_fbp"])` |
| Subscribe | `value` | the payment `amount` through `analytics.amount_text`, as a number |
| Subscribe | `currency` | the payment `currency` (`TZS` or `USD`, anything else sends nothing); USD fallback rate from site config `ads_tzs_per_usd` (AC-12) |
| Subscribe | plan id | the plan name passed to `queue_payment_confirmed` (`contents[0].content_id` for TikTok, `content_ids[0]` for Meta) |
| Subscribe | too old to send | `paid_on` against `signing.utc_now()`, 7 days |
| Subscribe | first payment or not | `is_renewal` already computed in `billing` (whether `last_payment_on` was set before the update) |
| All events | skip list | site config `ads_skip_emails` (list of emails) |
| Exclusion | exempt, warm pool | Books Hosted Site `exempt`, `pool_status` |
| Providers | endpoint, version, tokens, pixel ids, test codes | constant URLs and `GRAPH_VERSION` in the provider modules; site config `tiktok_access_token`, `tiktok_pixel_id`, `tiktok_test_event_code`, `meta_access_token`, `meta_pixel_id`, `meta_test_event_code` |

**Key invariants**:
- Only `providers/tiktok.py` talks to TikTok and only `providers/meta.py` talks to Meta; only `ads.py` builds their events.
- No plain email, name, company name, shop address or shop books amount ever goes to either network; the email only as a SHA256 hash.
- PostHog never receives an email in any form; nothing in `analytics.py` changes.
- The four stored ids are written once, in the `request_site` insert, and never after.
- IP and user agent are never stored on the control site.
- A rolled back transaction sends nothing; the same moment is never sent twice with a different `event_id`.
- Exempt sites, unclaimed warm pool sites and skipped emails send nothing to either network.
- A failure at one network never changes a sign up, a payment, an email, PostHog or the other network.

**Security model**: No new endpoint and no new role. `request_site` stays a signed guest endpoint for the Worker only (spec 0014 AC-8). The four new Books Signup fields follow the doctype's existing permissions (System Manager and Billing Manager read; nobody edits, as the fields are read only). Both access tokens live only in the control site's site config, never in either repo, never in a URL, a log line or the desk. Hashed email is personal data under GDPR and Tanzania's Personal Data Protection Act 2022, so the privacy line (AC-10) names it plainly. No consent banner, the same call as spec 0022 and spec 0037.

**Configuration required**:
- `PUBLIC_TIKTOK_PIXEL_ID` (rarebooks-site, `wrangler.toml` production var): `DCFECLJC77U3TBBAFI10`; unset in dev and previews.
- `PUBLIC_META_PIXEL_ID` (rarebooks-site, `wrangler.toml` production var): `1070886146037940`; unset in dev and previews.
- `tiktok_pixel_id`, `tiktok_access_token` (control site config): the same TikTok pixel id, and the Events API token generated in TikTok Events Manager. TikTok shows the token once, so copy it straight into the site config.
- `meta_pixel_id`, `meta_access_token` (control site config): the same Meta pixel id, and a Conversions API token generated in Meta Events Manager (pixel settings, Conversions API, generate access token).
- `tiktok_test_event_code`, `meta_test_event_code` (control site config, staging only): from each Test events tab; remove both in production.
- `ads_tzs_per_usd` (control site config): only if AC-12 finds TZS refused by a network.
- `ads_skip_emails` (control site config): your own and demo sign up emails, never sent to either network.

**Critical test scenarios**:
- Happy path: a sign up with `rb_ttclid`, `_ttp`, `rb_fbc` and `_fbp` cookies queues one CompleteRegistration job per network after commit, each with the hashed email, external id, its own click data, IP, user agent and page URL, and stores the four ids on Books Signup; `mark_ready` then queues a StartTrial for each and a first payment queues a Subscribe for each with value and currency, verifies **AC-3**, **AC-5**, **AC-8**, **AC-9**
- Failure case: one provider's `send` raises (timeout, bad token, refused payload): the sign up answer, the payment write, the receipt email, the PostHog job and the other network's job are unchanged, one warning is logged without the token or body, verifies **AC-7**
- Failure case: a transaction that rolls back after `queue_conversion` sends nothing to either network, verifies **AC-7**
- Edge: only Meta configured queues only Meta jobs, and the other way round, verifies **AC-7**, **AC-11**
- Edge: a Meta CompleteRegistration with no user agent is sent as `system_generated` with no `event_source_url`; StartTrial and Subscribe are always `system_generated`, verifies **AC-8**
- Edge: event time for a naive UTC moment equals its true Unix time whatever the server time zone; a payment 8 days old, with no amount, with amount 0 or in another currency sends no Subscribe; an email in `ads_skip_emails` sends nothing, verifies **AC-8**, **AC-9**
- Edge: a renewal sends no Subscribe; an exempt site sends no StartTrial or Subscribe; a second `mark_ready` sends nothing; a repeat `request_site` does not change stored ids, verifies **AC-5**, **AC-9**
- Edge: bad `ttclid` or `fbclid` (space, 1001 characters), an `fbc` with a bad prefix, bad IP, missing cookies: that key is dropped and the sign up succeeds, verifies **AC-2**, **AC-3**, **AC-4**
- Edge: a newer ad click replaces `rb_ttclid` or `rb_fbc`; a URL with neither keeps the old ones; `rb_fbc` wins over `_fbc`, verifies **AC-2**, **AC-3**
- Off: no config for a network sends and queues nothing for it; no pixel id var renders no pixel, verifies **AC-1**, **AC-11**
- Edge: a reload with the same `fbclid` keeps the first `rb_fbc` time; `rb_fbc` and a different `_fbc` send the `rb_fbc` value; a future payment time is sent as now; a blank email sends nothing; a Meta answer with no `events_received` is a failure; a test event code outside developer mode logs the daily warning, verifies **AC-2**, **AC-3**, **AC-6**, **AC-8**, **AC-13**
- Privacy: no event body contains the plain email, the owner's name, the company name or the shop address, and the Meta token never appears in the request URL, verifies **AC-6**, **AC-8**, **AC-10**

## Build plan

Ordered as tracer bullets: first one real event end to end into TikTok's Test events tab, then the second network on the same thread, then the matching data, then the other two events, then the polish.

1. Thin thread, control site: `providers/tiktok.py` (`is_configured`, `send`), `ads.py` (`queue_conversion`, `send_event`, the hashing, `event_id`, the skip list and the cleaning rule), and the CompleteRegistration call in `request_site` with hashed email and external id only. Tests patch `send`. Set the staging site config with the TikTok token, pixel id and test event code, sign up once, and see the event in Test events, satisfies **AC-6**, **AC-7**, **AC-8**, **AC-9**, **AC-11**
2. Second network on the same thread: `providers/meta.py` and the Meta event shape in `ads.py`, one job per network. Set the Meta token, pixel id and test event code on staging, sign up once, and see CompleteRegistration in both Test events tabs, satisfies **AC-6**, **AC-7**, **AC-8**, **AC-11**
3. Matching data from the Worker: `src/lib/ads.ts` (the cleaning rule and the cookie reads), the `rb_ttclid` and `rb_fbc` steps in the middleware, the `ads` body in `signup.ts`, the shared `ads-cases.json` fixture and the extended coverage test, with node tests, satisfies **AC-2**, **AC-3**, **AC-4**
4. Control site side of matching: the four Books Signup fields (one migration), `request_site` storing them and passing `ip` and `user_agent` to CompleteRegistration, the same cleaning cases in Python tests, satisfies **AC-4**, **AC-5**, **AC-8**
5. StartTrial in `mark_ready` and Subscribe in `queue_payment_confirmed` for both networks (first payment only, every skip rule), satisfies **AC-8**, **AC-9**
6. Pixel gates: `TiktokPixel.astro` reads `PUBLIC_TIKTOK_PIXEL_ID` and `MetaPixel.astro` reads `PUBLIC_META_PIXEL_ID`; add both to `wrangler.toml` production vars and `worker-configuration.d.ts`, satisfies **AC-1**, **AC-11**
7. Privacy line on `privacy.astro`, and edit spec 0027's own text (its AC-16 and key invariants) to add the written exception, satisfies **AC-10**
8. `ads.daily` test code check in `scheduler_events`, satisfies **AC-13**
9. Staging proof: the full run of AC-12 with a `ttclid` and `fbclid` URL and a real ClickPesa test payment; record each network's TZS result in Follow-up and add the USD fallback where needed, then remove both test event codes and set the production config, satisfies **AC-12**
10. Update the control repo `AGENTS.md` rules with the two provider lines (only `providers/tiktok.py` talks to TikTok, only `providers/meta.py` talks to Meta, tokens from site config, never logged) through /sync, satisfies **AC-6**

## Consequences

**Positive**:
- Both ad networks optimize on real sign ups and paying shops, not on page views, which is what makes ad spend efficient.
- Server events survive ad blockers and browsers that block third party scripts, which the pixels alone do not.
- One builder and two thin providers, the same shape as PostHog's control events: a third network later is one more provider module.

**Negative / tradeoffs**:
- The email now leaves the control site, hashed, to two companies. A hash of an email is still personal data; the privacy page must say so, and it breaks the clean "no email leaves" rule of spec 0027 (now with one written exception).
- Four more ids sit on Books Signup and must be cleared by the future anonymizer.
- Meta StartTrial and Subscribe go as `system_generated`, which Meta may weigh less for website ad optimization than a `website` event; storing the user agent would change that, at a privacy cost the founder declined.
- Ads only reach a few sign ups a week at first, which may be too few for either network to optimize on StartTrial or Subscribe; CompleteRegistration carries the early learning.
- No retry: an outage at a network during a sign up loses that one conversion there for good.
- Meta's Graph API version is pinned and retires after about two years, so `GRAPH_VERSION` needs a bump now and then.

**Neutral**:
- One Books Signup migration in the control repo; no change in `/books`.
- Two new production vars on the marketing Worker and up to ten site config keys on the control site.

## Follow-up

- [ ] Generate both access tokens (TikTok Events Manager, step 1 of TikTok's email; Meta Events Manager, Conversions API settings) and put them in the staging control site config with the pixel ids and test event codes, before build steps 1 and 2.
- [ ] In TikTok Ads Manager and Meta Ads Manager, optimize campaigns on CompleteRegistration first; move to Subscribe once it reaches roughly 50 events a week (both networks' usual learning threshold, verify in each Ads Manager).
- [ ] Record the AC-12 result here, per network: whether `TZS` is accepted for Subscribe.
- [ ] Record the `GRAPH_VERSION` chosen in build step 2 here.
- [ ] Switch off automatic advanced matching and automatic events in Meta Events Manager (and any similar automatic setting in TikTok Events Manager), then check in each Test events tab that only page views come from the pixels.
- [ ] Check in Meta Events Manager that `system_generated` StartTrial and Subscribe are matched and usable for optimization; if not, revisit storing the user agent on Books Signup.
- [ ] Amend the scope's open follow-up "Anonymize Books Signup rows some time after their site is removed" to clear `tiktok_click_id`, `tiktok_ttp`, `meta_fbc` and `meta_fbp` (unlike the `utm_*` fields, which are kept).
- [ ] Confirm both payloads during build steps 1 and 2 (TikTok's Payload Helper, Meta's Test events tab); the field names above (including TikTok's `properties.contents`, Meta's `action_source` rules and both 7 day limits) follow each API as of this writing.
- [ ] Revisit StartTrial once there is volume: it fires minutes after CompleteRegistration, so its value is that it leaves out failed sign ups. Drop it if neither Ads Manager uses it.
- [ ] Revisit no retry: `event_id` makes one retry on a network error or a 5xx safe, if lost events turn out to matter.
