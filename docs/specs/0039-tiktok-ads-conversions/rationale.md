# 0039. Ad conversions for TikTok and Meta: rationale

## Context

RareBooks now runs TikTok ads, and the TikTok pixel is on every marketing page and `/welcome`. The pixel only sees page views in the visitor's browser. The moments that matter for the business happen elsewhere: a sign up is accepted by the control site (`request_site`), a shop becomes ready there (`mark_ready`), and a payment is confirmed there (`billing.confirm_*`). TikTok's ad system learns from conversions; without them it can only optimize for clicks and page views, which say little about who becomes a paying shop.

TikTok offers the Events API for this: a server sends events to `/open_api/v1.3/event/track/` with an access token, and TikTok matches each event to an ad click using the click id (`ttclid`), its own `_ttp` cookie, the IP and user agent, and hashed email or phone. The better the matching data, the more conversions are credited to the right ad.

Three forces pull against that. First, the privacy rules already written for analytics (spec 0027) say no email leaves the control site, and the marketing site runs without a consent banner (specs 0022 and 0037). Second, the control site has a hard rule that analytics never gets in the way of billing, signed answers or emails, and each outside service talks through exactly one provider module. Third, sign up volume is small (a few a week), so every event that reaches TikTok matters, and test sign ups by the founder must never count.

If nothing is decided, ads keep optimizing on page views, and spend goes to people who look but never sign up.

## Options considered

### Option 1: Server events from the control site, with click id and hashed email matching

A new `providers/tiktok.py` and a small `ads.py` send CompleteRegistration, StartTrial and Subscribe after commit, from the same three places that already send PostHog lifecycle events. The marketing Worker passes the click id, the `_ttp` cookie, the IP and the user agent at sign up; the control site keeps the two ids on Books Signup and hashes the email itself.

**Pros**:
- All three moments come from the one place that knows them for sure, after the write commits.
- Same pattern as PostHog's provider and after commit queue, so nothing new to learn or operate.
- Hashed email plus click id gives TikTok good matching, even for a payment weeks after the click.

**Cons**:
- The hashed email leaves the control site, an exception to spec 0027's rule.
- Touches two repos and adds a migration.

### Option 2: Sign up event from the marketing Worker only, pixel for the rest

`signup.ts` sends CompleteRegistration straight to TikTok with the request's own IP, user agent and cookies. No control site change.

**Pros**:
- Smallest change; one repo.
- The Worker already has every matching value at that moment.

**Cons**:
- It can never send StartTrial or Subscribe: the Worker does not see a shop becoming ready or a payment.
- It sends before the control site has accepted the sign up, so a refused or duplicate sign up still counts.
- The token would live in the Worker, a second place to hold secrets and rules.

### Option 3: Pixel events with advanced matching in the browser

The `/welcome` page fires `ttq.track("CompleteRegistration")` and `ttq.identify` with the email after sign up; no server work.

**Pros**:
- No backend change at all.
- TikTok's own script handles hashing and matching.

**Cons**:
- Ad blockers and browser privacy settings drop many of these events.
- Payment and trial start do not happen in a browser page the pixel sees reliably.
- A plain email is handed to a third party script in the browser.

### Option 4: Both pixel and server events, deduplicated by a shared event id

Option 1 plus the pixel firing the same CompleteRegistration on `/welcome` with the same `event_id`, so TikTok keeps one.

**Pros**:
- Slightly better matching on the sign up event, since the browser side has the freshest cookies.

**Cons**:
- The browser would need the control site's `event_id` before the sign up finishes, which `signup.ts` does not return today.
- Dedup bugs double count conversions, which is worse for ads than a few missed ones.

## Rationale

Option 1 is the only option that can send all three events, and the founder chose all three: CompleteRegistration gives TikTok enough volume early, while StartTrial and Subscribe carry the stronger signal once there is enough of it. Those moments are known for sure only on the control site, after commit, which is exactly where PostHog's lifecycle events already come from. Reusing that pattern (one provider module, an after commit job, one log line on failure, no retry) keeps the "never in the way of billing" rule intact without new infrastructure.

TikTok gets its own module and its own queue call instead of riding inside `analytics.queue_event`, for two reasons. `queue_event` returns early when PostHog is not configured, which would silently switch TikTok off too. And the privacy rule differs: PostHog must never see an email, while TikTok gets a hash of it. Keeping the hash in `ads.py` means `analytics.py` stays email free and its tests keep proving that.

The founder accepted the hashed email in exchange for better matching, with a plain line on the privacy page and no consent banner, the same stance as the PostHog cookie and `rb_attr`. Only the two ids TikTok needs later are stored; the IP and user agent are used once at sign up and never kept. The click id cookie is last click and 28 days, unlike first touch `rb_attr`, because that is how TikTok credits a click. Exempt sites are skipped so the founder's own shops never train the ads, and testing goes through `tiktok_test_event_code` so nothing counts until it is proven.

Option 2 was the runner up for its size, but it caps the feature at one event and counts sign ups the control site may refuse. Options 3 and 4 depend on the browser, which is the least reliable place for a conversion that happens on a server.

### Amendment: Meta's Conversions API (2026-12-14)

The founder added the Meta pixel to rarebooks.cc and asked for the same conversions to reach Meta. Meta's Conversions API takes the same three standard events and the same kind of matching data (its own click cookie `fbc`, browser cookie `fbp`, hashed email, IP and user agent), so it fits the design above without a new pattern. It lives in the same spec rather than a new one because the call sites, the skip rules, the hashing and the privacy line are shared; two specs would let them drift.

`ads.py` builds each network's event from one set of inputs and queues one job per network, so a Meta outage never costs a TikTok event or the other way round. The Worker sends one `ads` object instead of one per network, since IP and user agent are shared. `rb_fbc` mirrors `rb_ttclid` (server cookie, last click), but in Meta's own `fbc` format and with Meta's 90 day lifetime, and the pixel's `_fbc` is the fallback.

One difference is forced by Meta: a `website` event needs the visitor's user agent, which is only known at sign up because the founder chose not to store it. So Meta CompleteRegistration goes as `website`, and StartTrial and Subscribe as `system_generated`. The runner up was storing the user agent on Books Signup, which would let every Meta event be `website` at the cost of keeping browser details the founder declined to keep; it stays a Follow-up if Meta turns out to ignore the `system_generated` events.
