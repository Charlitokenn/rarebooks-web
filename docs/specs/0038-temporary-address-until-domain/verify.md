# Verify: temporary address until the domain is live · spec 0038 · updated 2026-12-13
_Steps derived from spec 0038 acceptance criteria and its Value sourcing table. `/check verify` runs these; `/test` locks the durable ones._

## UI / manual (staging: one control site, one hosted bench group, the marketing site)
- [ ] Sign up on rarebooks.cc, then watch `/welcome` → the checklist shows three steps, the page jumps to the site within a minute or two, before any domain step finishes → AC-1, AC-15
- [ ] On the Books Signup in the control desk → status Ready, step Domain, `ready_on` and `notify_started_on` set in the same save as step Domain; one `site_ready` event in PostHog → AC-1
- [ ] The Books site's `claim_site` body in the control logs or a test stub → `planned_host` is `<subdomain>.rarebooks.cc`, no scheme; the site's `books_planned_host` default holds it → AC-2, AC-6
- [ ] Open the Ready email's button (`/welcome/open`) before the Primary step → lands on `https://rb-xxxxxxxx.frappe.cloud/update-password?key=…`, not `http://` and not the subdomain → AC-7, AC-16
- [ ] Signed in on the `.frappe.cloud` address with no primary address yet → the quiet line names `<subdomain>.rarebooks.cc`, has no close button; no install sheet in Settings, no push item in the app menu, no service worker registered (DevTools, Application) → AC-13, AC-14
- [ ] Clear `books_planned_host` on a test site and reload → the line reads "…to your permanent address automatically." → AC-13
- [ ] Open an invoice, type in it without saving, let the Primary step finish → the app does not move; save or leave the form and change route → toast "Moving you to <host>", then you land on the same path on `<subdomain>.rarebooks.cc`, still signed in → AC-12
- [ ] With nothing unsaved when the Primary step finishes → the app moves within 60 seconds of it, on the same path and query → AC-12
- [ ] After the move, on the primary address → no temporary line, the service worker registers, install and push offered again, even though the boot was cached before the move → AC-13, AC-14
- [ ] Reload an old `.frappe.cloud/books/...` tab after the move → 302 through `take_move`, lands signed in on the same path → AC-9, AC-10
- [ ] A Guest opens `https://rb-….frappe.cloud/login` after the move → plain 302 to `/login` on the primary address, no token in the URL → AC-9
- [ ] Make the domain fail after Ready (a conflicting DNS record) → the site keeps working on `.frappe.cloud`, one ops email with Retry domain, the sign up stays Ready, no Discard case, no email to the owner → AC-3, AC-4
- [ ] Press Release on a Ready sign up whose domain is Working → refused with "The address of site … is still being set up…"; once Active or Failed it releases → AC-5a
- [ ] A self hosted (not hosted) site → no `books.address` in the boot, no redirect, no line, service worker, install and push as before → AC-11, AC-14
- [ ] Day 41 locked hosted site with a primary address → the redirect, `start_move` and `take_move` still work → AC-10a

## Commands
- [ ] `bench --site <books site> run-tests --app frappe_books --module frappe_books.tests.test_subscription_address` → 21 tests OK (redirect scope, token single use, refusals, concurrent takes, locked site, boot block) → AC-6 to AC-11, AC-10a
- [ ] `bench --site <books site> run-tests --app frappe_books --module frappe_books.tests.test_subscription_onboarding` → OK (owner link on the current address, planned host stored or ignored) → AC-6, AC-7
- [ ] `bench --site <control site> run-tests --app rarebooks_control --module rarebooks_control.tests.test_onboarding` and `…test_pool` → OK (Ready at the Owner step, planned_host, failure rules, release refusal, the patch) → AC-1 to AC-5a
- [ ] `cd frontend && node --test tests/address.test.mjs` → OK (temporary check by sitename, the line, the move with the dirty guard) → AC-11 to AC-14
- [ ] In `rarebooks-site`: `npm test` → the welcome checklist tests pass → AC-15
- [ ] `curl -sI https://rb-….frappe.cloud/api/method/ping`, `/assets/frappe_books/books-icon.png`, `/books/sw.js`, `/books/manifest.webmanifest` after the move → none answers 302 → AC-9
- [ ] `bench --site <control site> migrate` on a copy with a request Preparing at step Domain → it turns Ready once with its notice; a second migrate run of the patch changes nothing → AC-5

## Value sourcing
- [ ] `ready_on` and `notify_started_on` come from the Owner step's clock, not the Primary step: compare with the claim time (seconds apart, not 25 minutes) → AC-1
- [ ] `planned_host` comes from the sign up's subdomain: sign up with `acme-two` → `acme-two.rarebooks.cc` → AC-2
- [ ] The owner link's host follows `host_name`: before the Primary step `rb-….frappe.cloud`, after it `<subdomain>.rarebooks.cc`, always `https://` → AC-7
- [ ] The redirect target host is the primary address and the path and query come from the request: `/books/sales-invoice/SINV-0001?tab=items` keeps both → AC-9
- [ ] Hand over only when signed in: the same URL as Guest gives a plain redirect, signed in gives a `take_move` URL → AC-9
- [ ] `start_move`'s path is the router's full path with `/books`: move from `/books/customer?q=1` → land on it → AC-10, AC-12
- [ ] `take_move` reads the user and path from the cache, never the request: add `&path=//evil.example.com` to a move URL → still lands on the stored path → AC-10
- [ ] Boot `primary_host` and `planned_host` from `host_name` and `books_planned_host`: change either and boot a new session → AC-11
- [ ] "Dirty" is an open form with unsaved edits; a blank new form counts only after a change → AC-12
- [ ] The banner text uses `books.address.planned_host` → AC-13
- [ ] The `/welcome` Ready card address comes from `signup_status` `address` → AC-16

## Acceptance-criteria coverage
- AC-1 to AC-5a: control site steps above, `test_onboarding`, `test_pool`, the patch command
- AC-6 to AC-11, AC-10a: `test_subscription_address`, `test_subscription_onboarding`, the redirect and token steps
- AC-12 to AC-14: `tests/address.test.mjs` and the manual app move, line and PWA steps
- AC-15, AC-16: `rarebooks-site` `npm test` and the `/welcome` steps
