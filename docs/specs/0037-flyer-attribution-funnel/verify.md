# Verify: campaign attribution funnel · spec 0037 · updated 2026-12-12
_Steps derived from spec 0037 acceptance criteria (as amended 2026-12-12: a `site_key` breakdown, no group analytics, no retry). `/check verify` runs these; `/test` locks the durable ones._

## UI / manual (staging, a real phone)

- [x] Scan a test QR for `https://<staging>/?utm_source=flyer&utm_medium=print&utm_campaign=rarebooks-offer&utm_content=back&utm_term=kariakoo` → the response has `Set-Cookie: rb_attr=…; Max-Age=7776000; Path=/; Secure; HttpOnly; SameSite=Lax`, no `Domain`, and `Cache-Control` containing `private, no-store` → AC-1
- [x] Same browser, open `/?utm_source=instagram` → no new `Set-Cookie: rb_attr`; the cookie still says `flyer` → AC-1 (first touch)
- [x] A second browser opens the same tagged URL → it gets its own `rb_attr` with its own `first_seen`; the response was not served from a cache → AC-1
- [x] Open `/?utm_source=%3Cscript%3E` in a clean browser → no `rb_attr` → AC-3
- [x] On the deployed Worker, open each of `/`, `/pricing`, `/auth/sign-up`, `/welcome`, one `/compare/<slug>` and one `/alternatives/<slug>` with `?utm_source=flyer` in a clean browser → each sets `rb_attr` (each ran the middleware) → AC-2
- [x] `https://www.rarebooks.cc/pricing?utm_source=flyer` → 301 to `https://rarebooks.cc/pricing?utm_source=flyer` → AC-2
- [x] From the tagged scan, go to `/pricing`, sign up, start a site on `/welcome` → the Books Signup in desk shows the five tags and `UTM First Seen` (UTC, the scan time) in the collapsed "Source" section, all read only → AC-4, AC-5
- [x] Books Signup list → `UTM Source` and `UTM Campaign` are standard filters; filtering by `flyer` finds the row → AC-5
- [ ] Sign up with a broken cookie (set `rb_attr=%7Bbroken` by hand in dev tools is not possible for an HttpOnly cookie, so use `curl` against `/api/onboarding/signup` with a test session, or a unit test) → the sign up succeeds, no tags stored → AC-3, AC-4, AC-13
- [x] `/privacy` shows the `rb_attr` line under what we collect → AC-9
- [x] In PostHog, the staging `site_requested` has `signup_utm_source = flyer` … `signup_utm_term = kariakoo` and `signup_days_from_first_seen` → AC-6
- [x] The staging `site_ready` has `acquisition_source = flyer` … `acquisition_term = kariakoo` next to `site_key`, and the `$groupidentify` has no `acquisition_*` → AC-7
- [x] A `pos_sale_completed` from that staging site has `$groups.site` equal to the control site's `site_key` (the Books Hosted Site name) → AC-12
- [x] The flyer `$pageview` and `site_requested` sit on the same PostHog person; if not, build the fallback trend and record the result in the spec's Follow-up → AC-12
- [x] Production: the "Campaign funnel" dashboard holds "Flyer QR scans" (`J6eM84T3`), "Scan to sign up" (or its fallback), the "Signed up to paid, by source" SQL insight joined on `site_key`, and "New paying shops by source" (unique `site_key`, by `acquisition_source`) → AC-11

## Value sourcing

- [x] Five tags ← the request URL query, cleaned: `?utm_source=%20Flyer%20` stores `flyer` → AC-1, AC-3
- [x] `first_seen` ← the Worker clock at the first tagged request: equals the scan time in UTC, not the sign up time → AC-1
- [x] "First touch" ← `rb_attr` present in the `Cookie` header: any value, even a broken one, blocks a new cookie → AC-1
- [x] `attribution` ← the `rb_attr` cookie on the `/welcome` form post: sign up from a browser that never saw a tagged link sends no `attribution` → AC-4
- [x] Books Signup `utm_*`, `utm_first_seen` ← the request's `attribution`, cleaned; `first_seen` stored as naive UTC: a scan at 23:30 in Dar es Salaam (20:30 UTC) shows 20:30 → AC-5
- [x] `signup_utm_*` ← the Books Signup row given to `queue_event` → AC-6
- [ ] `signup_days_from_first_seen` ← `requested_on` minus `utm_first_seen` (both naive UTC; the spec text still says `creation`, same moment): a same day sign up sends 0; 23 h 59 min later sends 0; 24 h sends 1 → AC-6
- [ ] `acquisition_*` ← Books Signup with `hosted_site = <site>`, Ready first, else newest, the same row as the event's `distinct_id`; a site with no sign up sends `acquisition_source: "none"` → AC-7
- [x] "Scan to sign up" ← marketing `$pageview` event properties `utm_source`, `utm_content` → AC-11
- [x] "Signed up to paid" source columns ← `site_ready` event properties `acquisition_source`, `acquisition_content`, `acquisition_term` → AC-11
- [x] First sale ← `pos_sale_completed` joined on `$groups.site` = `site_key` → AC-11, AC-12
- [ ] First payment ← `payment_confirmed` with `is_renewal = false` → AC-11
- [ ] 45 day window: a shop paying on day 44 counts, on day 46 does not → AC-11

## Commands

- [x] `cd rarebooks-site && npm test` → all pass, including `tests/onboarding/attribution.test.ts` and `tests/marketing/attribution-coverage.test.ts` (run `npm run build` first so the build check is not skipped) → AC-1 to AC-4, AC-9, AC-13
- [x] `cd rarebooks-site && npm run check` → 0 errors → AC-13
- [ ] `bench --site <site> run-tests --module rarebooks_control.tests.test_attribution` → OK → AC-3, AC-5 to AC-8
- [ ] `bench --site <site> run-tests --module rarebooks_control.tests.test_analytics` and `test_onboarding` → OK → AC-13
- [x] `cmp rarebooks-site/tests/onboarding/attribution-cases.json rarebooks_control/rarebooks_control/tests/attribution-cases.json` → no output (identical) → AC-3
- [ ] With no `posthog_project_key`, a sign up with tags stores them and queues no event; with no `PUBLIC_POSTHOG_KEY`, the cookie is still set and sent → AC-13

## Acceptance-criteria coverage

- AC-1: manual 1 to 3, value sourcing 1 to 3, commands 1 · AC-2: manual 5, 6, commands 1 · AC-3: manual 4, 9, value sourcing 1, commands 1, 3, 5 · AC-4: manual 7, 9, value sourcing 4 · AC-5: manual 7, 8, value sourcing 5 · AC-6: manual 11, value sourcing 6, 7 · AC-7: manual 12, value sourcing 8 · AC-8: commands 3 (`TestSchema`) · AC-9: manual 10 · AC-10: read spec 0027's invariant · AC-11: manual 15, value sourcing 9 to 13 · AC-12: manual 13, 14 · AC-13: manual 9, commands 2, 4, 6
