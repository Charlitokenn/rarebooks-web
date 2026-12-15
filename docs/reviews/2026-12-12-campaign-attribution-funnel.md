# Review, campaign attribution funnel (spec 0037), 2026-12-12

**Reviewed by**: Sonnet 5.5 (author model not stated)
**Scope**: 17 files across 2 repos, commit scoped (rarebooks_control v16-dashboard-features: 02c1799, d42b762, 4d2cbb2; rarebooks-site site-revamp: 38d18c2, e14e949)
**Verdict**: Approve with nits

## Summary
The change adds a first touch `rb_attr` cookie set by the Worker middleware, a shared cleaning rule in TypeScript and Python, one write at `request_site` insert, `signup_utm_*` on `site_requested` and `acquisition_*` on every site event. It follows the spec and AGENTS.md closely: attribution never raises, nothing is written after insert, `$group_set` is untouched, and the fixture copies are byte identical (`cmp` clean). `npm test` passes (146/146) and ruff check and format are clean. No blockers or majors. The findings are small parity and test robustness gaps.

## Minor
### 🟡 Python accepts Unicode digits in `first_seen`, the Worker does not, `rarebooks_control/attribution.py:25`
**Problem**: `FIRST_SEEN` uses `\d` on a `str`, which matches any Unicode decimal digit (confirmed: `2026-12-01T08:30:00Z` written in Arabic-Indic digits fullmatches), and `int()` then parses it. In JS `\d` is ASCII only, so `attribution.ts:20` rejects the same text. The cleaning rule is meant to be identical (AC-3) and the shared fixture has no such case.
**Why it matters**: A crafted body to `request_site` could store a `utm_first_seen` the Worker would never produce. The value is still a bounded real date, so impact is low, but it breaks the "one rule" invariant and the fixture cannot catch it.
**Suggested fix**: Use `[0-9]` instead of `\d` (or `re.ASCII`), and add a Unicode digit case to `attribution-cases.json` in both repos (they must change together).

### 🟡 Unauthenticated `/welcome?utm_...` never reaches the cookie step, `src/middleware.ts:35-45`
**Problem**: `attribution` is the innermost step in `sequence(clerk, noTransform, attribution)`. When `clerk` returns `redirectToSignIn()` for a protected route it does not call `next()`, so the sign in redirect carries no `Set-Cookie`. The comment says the redirect "keeps the query string, so the next page sets it", but Clerk puts the original URL inside `redirect_url`, so the sign in page itself has no `utm_*` params and sets nothing. The cookie is only set when the user returns to `/welcome?utm_...` after sign in. I could not run Clerk here, so this is a reasoned risk, not a confirmed bug. It conflicts with AC-2 and the verify.md claim that `/welcome` sets the cookie, unless the test browser was already signed in.
**Why it matters**: A flyer pointing directly at `/welcome` or any protected URL may lose its tags if the visitor does not return to the tagged URL. Flyers are expected to point at `/`, so impact is limited.
**Suggested fix**: Confirm on staging with a signed out browser and a tagged `/welcome` URL. If no cookie is set, either set it before Clerk (outermost) or correct the comment and AC-2 wording.

### 🟡 Several tests assert source text instead of behavior, `tests/onboarding/attribution.test.ts` (middleware order and signup tests)
**Problem**: "the middleware sets the cookie innermost" matches the literal `const site = sequence(clerk, noTransform, attribution);`, and "the sign up sends the attribution once" matches a regex over `signup.ts` source. A reformat or rename breaks them, while a real regression (for example the body not being signed with `attribution`) passes. Nothing runs `POST` with a cookie and checks the signed body.
**Why it matters**: The AC-4 contract (cookie to `attribution` in the signed JSON) is the cross repo seam, and it is only checked by grep.
**Suggested fix**: Extract the body builder (`withAttribution`) into a pure function and test it with a cookie header, or test `signup.ts` with a mocked `callControl` and assert the payload.

### 🟡 Tautological guard test, `tests/marketing/attribution-coverage.test.ts:52`
**Problem**: "the guard finds a prerendered page's layout" runs two regexes over a string literal defined in the test, so it cannot fail.
**Why it matters**: It looks like coverage of `layoutsSkippingTheMiddleware()` but proves nothing about it.
**Suggested fix**: Call `layoutsSkippingTheMiddleware` against a fixture directory, or drop the test.

## Nits
- ⚪ `src/lib/attribution.ts:166`, if `headers.append` succeeds and `headers.set` then throws, the cookie is set without `private, no-store`; set Cache-Control first or build both before mutating.
- ⚪ `rarebooks_control/attribution.py:107`, `days_from_first_seen` uses `requested_on`, spec AC-6 text says `creation`; verify.md notes it, but the spec text should be amended.
- ⚪ `src/lib/attribution.ts:147`, the cookie is always `Secure`, so Safari on plain `http://localhost` dev will not store it; worth a line in the comment.
- ⚪ AC-2 asks for a `www` to apex 301; no change for it is in these commits (verify.md says it was checked, so presumably Cloudflare config). Worth recording where it lives.

## Strengths
- One cleaning rule with one shared fixture, byte identical across repos, and tests in both languages run against it. The Python side explicitly avoids `$` and uses `fullmatch`, and the TS side guards `Date.UTC` rollover and years 0 to 99 to match Python.
- "Never in the way" is honoured end to end: every read, clean and write is guarded, `build_batch` degrades to no `acquisition_*` rather than a wrong "none", and there is a test with no PostHog key.
- Set once and never written after: tags only in the `request_site` insert, with a repeat call test, and the schema test locks the read only and "kept on anonymization" description.
- `distinct_id` and `acquisition_*` come from one row via one query, replacing the old separate lookup.

## Test coverage
Python: `test_attribution.py` covers the shared cases, dict versus JSON text, storing on insert, hostile input, no key, repeat calls, `site_requested` properties, days rounding, `acquisition_*` including none, failed lookup, Ready-first ordering and schema. `test_analytics.py` is updated for the new `acquisition_source: "none"`. Not read-run here (no bench). Site: `npm test` 146 pass; cookie, first touch, path exclusions, error path and privacy text are covered. Gaps are listed in the Minor findings (Unicode digits, signed body, cookie before Clerk).
