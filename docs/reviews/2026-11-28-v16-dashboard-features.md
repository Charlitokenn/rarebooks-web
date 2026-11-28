# Review, spec 0027 product analytics (rarebooks-web, rarebooks_control, rarebooks-site), 2026-11-28

**Reviewed by**: Sonnet 5.5 (author on an unspecified model)
**Scope**: about 50 files over three repos, feature commits only (e3f58ff^..HEAD, f26a501^..HEAD, 70d5bca^..70d5bca)
**Verdict**: Changes requested

## Summary
The change adds PostHog to /books (lazy client module, boot block, doc events, scrubbing `before_send`), to the control site (one provider, after commit queue, daily date events) and the sign up cookie link plus privacy line in the site. The privacy design is sound: the keyed hash id, route templates, exception type only, no amounts from shop books, the salt kept server side, and the after commit, no retry send path all match the spec. I found no blocker. The headline issue is that the AC-9 error dedupe and the ValidationError exclusion have no test at all, and a few hardening and wording gaps remain.

## Major
### 🟠 AC-9 dedupe and the ValidationError exclusion are untested, `frontend/tests/analytics.test.mjs:329`
**Problem**: The only error test checks that `captureError` forwards `exc_type` and status. Nothing proves that an error `captureError` sent is stopped from being sent again (the `error` and `unhandledrejection` listeners calling `stopImmediatePropagation`, `analytics.ts:340-358`), nothing proves that `handleError` skips a `ValidationError` or `MandatoryError`, and nothing proves it skips an error with `shouldStore` false (`errorHandling.ts:33-36`). The UI spec does not cover them either.
**Why it matters**: This is branching logic that decides whether a user's validation message is reported as a bug and whether one failure is counted twice. The dedupe also depends on listener order against posthog-js, which wraps `window.onerror` and `window.onunhandledrejection` by assignment. It can regress silently with a posthog-js bump (pinned at 1.447.15).
**Suggested fix**: Add node tests that dispatch an `unhandledrejection` and an `error` event for a captured error and for an uncaptured one, with a fake handler registered after `startAnalytics`, and assert only the uncaptured one reaches it. Add `handleError` cases for ValidationError, MandatoryError, a `shouldStore: false` error and a plain Error.

## Minor
### 🟡 `title` property not dropped (known item, confirmed), `frontend/src/utils/analytics.ts:38`
**Problem**: posthog-js 1.447.15 sets a plain `title` (not `$title`) on every `$pageview` (`h.title = document.title` in the capture path), and on `$pageleave`-style visibility events. `DROPPED_KEY` only matches `$title`.
**Why it matters**: Today `document.title` is the static "RareBooks" (`index.html:27`, no `useTitle` or `document.title` in `src`), so nothing leaks now. The AC-6 and AC-16 invariant then rests on nobody ever setting a per record title.
**Suggested fix**: Drop `title` in `scrubProperties` too, and add it to the AC-6 unit test with a customer name in it.

### 🟡 `print_opened` fires from different places than AC-7 words, and can count one print twice, `frontend/src/pages/PrintView/PrintView.vue:267` and `:414`
**Problem**: The event is on `activated` (not mount) and in `openPrintDialog` (not `printDocument()`). `activated` also runs on the first mount inside keep-alive, so the first open still counts once, which is better than the spec's wording for a cached page. But `openPrintDialog` opens Frappe's `/printview` in a new tab, a second `print_opened` for the same user action, and `printDocument()` (report printing) sends nothing.
**Why it matters**: Inflated print counts and a spec that no longer matches the code.
**Suggested fix**: Decide which one means "a print" and send it once. Update AC-7 to the real call sites.

### 🟡 Error dedupe depends on handler order, `frontend/src/utils/analytics.ts:340`
**Problem**: Our `error` listener runs before posthog-js's `onerror` wrapper only if `window.onerror` was null when posthog assigned it (an attribute handler keeps the slot of its first assignment). Another script that set `window.onerror` earlier (the tawk.to chat script, an extension) puts posthog's handler first, and the error is sent twice.
**Why it matters**: A duplicate count, not a leak (messages are scrubbed either way). Low likelihood.
**Suggested fix**: Also mark the error on the object, and drop the duplicate in `before_send` for an `$exception` whose original error was already captured, or accept and document it.

### 🟡 `Books Hosted Site` read outside the never raise guard, `rarebooks_control/onboarding.py:543` and `:576`
**Problem**: `mark_ready` and `fail_signup` call `frappe.get_doc("Books Hosted Site", ...)` before `queue_event`, so a missing row raises into the signed flow, while AC-13 says analytics never changes a signed answer or a billing write.
**Why it matters**: Unlikely (the link exists) but it is the only place analytics code can raise into an onboarding transaction.
**Suggested fix**: Fetch inside a try, or pass the row the caller already holds, or let `queue_event` take a site name.

### 🟡 Billing period hard coded for ClickPesa, `rarebooks_control/billing.py:243`
**Problem**: `"Yearly"` is repeated as a literal in the event call and in the `row.update` above it.
**Why it matters**: Spec value sourcing says the plan row gives `billing_period`. If a monthly ClickPesa plan arrives, the event and the row drift apart.
**Suggested fix**: Read it from the plan or from `row.billing_period` after the update.

## Nits
- ⚪ `rarebooks_control/removal.py:981`, function local import of `analytics` (not a cycle that needs it, billing and onboarding import it at the top).
- ⚪ `frontend/src/utils/analytics.ts:71`, with analytics turned off a browser keeps its old `ph_*` localStorage; harmless (nothing sends) but `posthog.reset()` is not called anywhere.
- ⚪ `rarebooks_control/rarebooks_control/doctype/books_signup/books_signup.py:34`, the new `posthog_distinct_id` type line is out of alphabetical order in the generated block.
- ⚪ `frontend/src/errorHandling.ts:3`, the import of three names fits on one line under Prettier.

## Strengths
- Privacy invariants are enforced in code and in tests: `scrubEvent` rewrites URLs to templates, drops `$initial_*`, referrer and session entry keys, and replaces every exception value with the type (plus `exc_type` and status), with tests that feed a customer name through each path.
- The control site path is careful: the batch is built from the row in the caller's transaction, enqueued after commit with a deterministic uuid and job id, failures log only the event names, and tests cover rollback, no key, a build failure and a raising send.
- `doc_created` reads "is new" before the insert, so a deduped sync counts once. Singles and child tables are excluded in one helper.
- The opt out clears every cached boot and has a test, plus a patch that turns the default on for existing sites.
- The cookie parser in rarebooks-site is pure, validates the id with the same pattern as the server, and never fails a sign up.

## Test coverage
Good: Python tests for the boot block (AC-1, 2, 10), every control event and its caller, the daily job by site zone, the provider headers and failure logging, and `request_site` id handling; node tests for init options, queue limit, route templates, scrubbing, silent load failure and doc events; Playwright for the import and print events; node tests for the cookie parser. Gaps: the AC-9 dedupe and `handleError` filtering (Major above), `title` scrubbing (follows the Minor), and no test that `frontend/src/web/api.ts` `getServerError` keeps `excType` and status on a lock error.
