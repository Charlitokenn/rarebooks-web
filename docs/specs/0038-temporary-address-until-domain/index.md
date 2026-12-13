# 0038. Open the site on its Frappe Cloud address until the rarebooks.cc address is live

**Date**: 2026-12-13
**Status**: In Progress

Amends: spec [0014](../0014-self-serve-onboarding/index.md) (AC-12 and AC-13: a sign up is Ready when its Owner step passes, not at the Primary step; AC-17: a domain failure no longer fails a sign up; AC-22: `claim_site` takes `planned_host`; AC-23: `owner_link` answers on the current address), spec [0012](../0012-custom-domains-registration/index.md) (AC-8: once the subdomain is primary, browser pages on the `.frappe.cloud` name redirect to it; AC-10: `_fail_domain` emails you for a Claimed site too) and spec [0023](../0023-welcome-page-after-sign-up/index.md) (AC-4: the Ready card wording; AC-5 and AC-7: the checklist has three steps). Every other rule in those specs still holds.

## Summary

Today a new owner waits on `/welcome` for 25 minutes or more, because their sign up only turns Ready once the `rarebooks.cc` address is fully set up. With this change the sign up is Ready as soon as the owner's account exists, and the owner goes straight into their site on its temporary Frappe Cloud address (for example `rb-3fa9c2d1.frappe.cloud`), with a small banner saying they'll be moved. Once the control site makes `<subdomain>.rarebooks.cc` primary, Books redirects browser pages from the old address to the new one, and a single use token carries the sign in across so nobody has to log in again. API calls to the old name keep working, so nothing on the control site or in billing changes.

## Requirements

**User stories**:
- As a new owner, I want to start using my site the moment it exists, so I don't wait half an hour for an address.
- As a new owner, I want to be moved to my `rarebooks.cc` address on my own, without signing in again or losing what I was typing.
- As the operator, I want a slow or failed address to stay my problem only, so the owner keeps working while I press Retry domain.

**Acceptance criteria**:

*Control site (`rarebooks_control`)*
- **AC-1**: When the Owner step gets a verified `claimed` answer on a request still Preparing with step Owner (the existing guard), the same transaction that sets the request's step to Domain also sets status Ready with `ready_on`, and `notify_status` Ready with `notify_started_on` (the `mark_ready` work, moved from the Primary step). The Ready notice then goes to the Worker under spec 0014 AC-13's resend rule. The PostHog `site_ready` event moves with it. The Primary step's transaction no longer touches the Books Signup. `queue_hurry` after the claim stays, so the owner leaves the temporary address sooner.
- **AC-2**: The Owner step's `claim_site` payload adds `planned_host`: `cloudflare.full_domain(row.subdomain)`, a bare host name with no scheme.
- **AC-3**: A sign up fails only when its Owner step fails 6 times, or when it isn't Ready 2 hours after `claimed_on`. Spec 0014 AC-17's cause "the site's `domain_status` becomes Failed" is removed. A Claimed site whose domain step fails follows spec 0012 AC-10 as written: `_fail_domain` sends its single ops email (its Claimed branch is removed), the site shows Retry domain, the request stays Ready, nothing is discarded, and the owner gets no email.
- **AC-4**: From Ready on, a claimed site is a normal hosted site (spec 0014 AC-20), even while its `domain_status` is Working or Failed. The removal round may open its Trial case, and pushes and `get_state` reach it on `site_url` (the `.frappe.cloud` address until the Primary step switches it).
- **AC-5**: A patch (`patches/ready_signups_waiting_on_domain.py`, listed in `patches.txt`) runs at migrate, before any job, and moves every Books Signup in status Preparing with step Domain to Ready through the same code as AC-1: `ready_on` now, the Ready notice started (so its owner gets the Ready email), and `site_ready` queued. It takes one row lock and commits per row. Running it again changes nothing. Requests already Failed on a domain cause are left alone; you handle them with Retry or Release as today.
- **AC-5a**: Release (spec 0016) of a Ready request is refused while its site's `domain_status` is blank or Working: "The address of site {0} is still being set up. Release it once its domain is Active or Failed." Otherwise a new sign up could take the label while its DNS record is still being made.

*Books (`rarebooks-web`)*
- **AC-6**: `claim_site` accepts an optional `planned_host`. When it matches `^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$` (lowercase labels, no port, no trailing dot), it is stored as the default `books_planned_host` in the claim's transaction. A missing or malformed value is ignored, and the claim still succeeds. A repeat claim with the same email changes nothing, as today. A subdomain never changes once set (spec 0012 AC-12), so the stored value never needs updating.
- **AC-7**: `owner_link` no longer answers 409 for a missing subdomain address. It answers 409 only when the site has no owner. It builds its links on the site's **current address**: the primary address when there is one, else `https://<frappe.local.site>`. A password set link made before the move still works after it (AC-9 keeps the query string, and both addresses share one database).
- **AC-8**: Definitions used below. A site is **hosted** when `books_control_url` is set. Its **primary address** is `_primary_host()` from `subscription/onboarding.py`, moved to the new `subscription/address.py` as `primary_host()`: `https://` plus `host_name`, when `host_name` names a host other than `frappe.local.site`. Every caller (`onboarding.py`, `remote.py`, `lipa_namba.py`) and every test patch moves to the new name, with no alias left behind. `address.py` also exports `current_host()`: the primary address, else `https://<frappe.local.site>`. A request is on the **temporary address** when the site is hosted and `frappe.request.host` (lowercased, port dropped; `X-Forwarded-Host` is not read) equals `frappe.local.site`. Any other host (a `www` alias, an extra domain) is never redirected, on purpose.
- **AC-9**: Server redirect. A new `before_request` hook, listed before `lock_request`, answers `302` when all of these hold: the site is hosted, it has a primary address, the request is on the temporary address, the method is `GET` or `HEAD`, and the path is `/`, `/login`, `/update-password`, `/books`, `/app`, or anything under `/books/` or `/app/`. The service worker and manifest routes in `pwa/__init__.py` are never redirected. Everything else is served as today, including `/api/`, `/assets/`, `/files/`, `/private/` and `/socket.io/`. The target is the same path and query on the primary address. A signed in user (not Guest) on a `GET` that isn't a prefetch (no `Sec-Purpose` or `Purpose` header containing `prefetch`) goes through the handover of AC-10. A `HEAD`, a prefetch or a Guest gets a plain redirect with no token. The redirect is raised as `frappe.Redirect` with `frappe.flags.redirect_location`, or whatever build task 2 confirms works on Frappe 16, and a test checks the headers on the real response. The response carries `Cache-Control: no-store` and `Referrer-Policy: no-referrer`.
- **AC-10**: Session handover. A move token is `secrets.token_urlsafe(32)`. It is stored in `frappe.cache` under `books_move:<token>` with the user and the target path (path and query, starting with a single `/`), and it expires after 60 seconds. Tokens are made by the AC-9 redirect, and by `frappe_books.subscription.address.start_move` (a POST for a signed in user, taking `path`; any other path becomes `/books`). The move URL is `<primary address>/api/method/frappe_books.subscription.address.take_move?token=<token>`. `take_move` is a guest GET, rate limited to 30 a minute. On the primary address it takes the token with Redis `GETDEL` on `frappe.cache.make_key("books_move:<token>")` (one step, so only one request ever reads it). If the user is still enabled, it signs them in (`login_manager.login_as`) and sets `frappe.local.flags.commit = True`, because Frappe rolls back a GET otherwise. It then answers `302` to the stored path with `no-store` and `no-referrer`. A missing, expired, used or wrong host token, or a disabled user, answers `302` to `/login` on the primary address. A browser that blocks the cookie just lands on `/login`, with no loop. The token is never logged. `start_move` answers 409 on a site that isn't hosted or has no primary address. A `path` longer than 2000 characters, or one starting with `//` or `/\`, or containing a scheme, becomes `/books`.
- **AC-10a**: `frappe_books.subscription.address.take_move`, `start_move` and `primary_address` are added to `ALLOWED_METHODS` in `subscription/lock.py`, so the move works on a locked or read only site, as signing in already does.
- **AC-11**: The boot gains `books.address`, only on a hosted site: `{"primary_host": "https://..." | null, "planned_host": "<host>" | null}`. `planned_host` comes from `books_planned_host`. A site that isn't hosted gets no block, and the app behaves exactly as today.
- **AC-12**: App move. When the block is present and `location.origin` isn't `primary_host`, the app calls `frappe_books.subscription.address.primary_address` (GET, any signed in user, returns `{"primary_host"}`) every 60 seconds while the page is visible. When it returns an address other than the current origin, the app moves on the next route change, or at once when no open document is dirty. `frontend/src/frappe/document.ts` gains a small registry of open documents (a form adds its document when it mounts and removes it when it unmounts) with an `anyDirty()` check. The app never moves while a form has unsaved edits. Before it moves, it shows the app's usual toast "Moving you to {0}" ({0} the primary host name) for 2 seconds, unregisters the service worker on this address, POSTs `start_move` with the router's `fullPath` (which includes `/books` and the query), and opens the URL it returns. If `start_move` fails, it opens the same path on the primary address, where the owner signs in. The check stops after a move starts, or after a 403.
- **AC-13**: On the temporary address with no primary address yet, `/books` shows a quiet line at the top that can't be dismissed: "You're on a temporary address. We'll move you to {0} automatically, usually within the hour." Here `{0}` is `planned_host`. Without a `planned_host` it reads: "You're on a temporary address. We'll move you to your permanent address automatically." Both strings are translated.
- **AC-14**: On the temporary address, the app registers no service worker, offers no install sheet, and offers no push sign up. Device registrations that already exist are left alone. On the primary address, or on a site that isn't hosted, all three work as today.

*Marketing site (`rarebooks-site`)*
- **AC-15**: The `/welcome` checklist has three steps: **Request received** (always done), **Getting your site** (current while Queued or Claiming), and **Making your account** (current while Preparing, whatever the step). In the failed card, step `Owner`, `Domain` or an unknown step marks **Making your account** Failed, and no step marks **Getting your site** Failed.
- **AC-16**: The Ready card (shown only on a prefetch, a HEAD or `?open=retry`) reads "Your site is ready." followed by "Its address will be `<address>`." when the answer has an address. It keeps the **Open your site** button and the retry line. The Ready email is unchanged: its button goes to `/welcome/open`, which always opens the current address through `owner_link`.

## Decision

**Chosen option**: Option 2: Ready at the Owner step, with a Books side redirect and a session handover.

The sign up turns Ready when the owner's account exists. The address work goes on as the site's own domain steps, and Books itself moves browser pages, and an open app, from the `.frappe.cloud` name to the primary address once there is one, carrying the session with a single use token.

**Implementation skills**: `frappe-app-dev` (`frappe/skills`, `.agents/skills/frappe-app-dev/`) for the `before_request` hook, the boot block and the guest method · `code-style` (`frappe/skills`, `.agents/skills/code-style/`) · `frappe-code-review` (`frappe/skills`, `.agents/skills/frappe-code-review/`) · `vue-best-practices` (session skill) for the app move and banner

## Rationale

Reasoning and options: see [rationale.md](rationale.md).

## Feature design

**Data model sketch**: no new DocType and no new column.
- Books: one default, `books_planned_host` (text, nullable), set only by `claim_site`. Move tokens live only in the cache (`books_move:<token>` → `{user, path}`, 60 second expiry), never in the database.
- Control site: Books Signup and Books Hosted Site keep their fields. Only the moment Ready is written changes (AC-1).

**State transitions** (Books Signup):
Queued → Claiming → Preparing (step Owner) → **Ready** (step Domain, set in the same transaction) · Preparing → Failed (6 owner failures, or not Ready 2 hours after the claim) · Ready and Failed → Released (spec 0016, unchanged).
The site's own `domain_status` runs blank → Working → Active or Failed after Ready, independently of the request, as spec 0012 describes.

**API surface**:
| Endpoint | Method | Key inputs | Key outputs | Auth | Key errors |
|---|---|---|---|---|---|
| Books `subscription.claim_site` (changed) | POST | adds `planned_host` (optional) | `claimed` | signed, control secret | unchanged |
| Books `subscription.owner_link` (changed) | POST | none | `url`, `password_set` on the current address | signed, control secret | 409 only with no owner |
| Books `subscription.address.primary_address` (new) | GET | none | `primary_host` or null | signed in user | 403 for Guest |
| Books `subscription.address.start_move` (new) | POST | `path` | `url` (the move URL) | signed in user, CSRF | 403 for Guest; 409 with no primary address |
| Books `subscription.address.take_move` (new) | GET | `token` | 302 to the stored path, signed in | guest, 30 a minute | 302 to `/login` on any refusal; 429 |
| Books `before_request` redirect (new) | GET, HEAD | request host and path | 302 to the primary address | none | none |
| Control Owner step (changed) | internal | claim answer | request Ready, notice | job | unchanged |

**Value sourcing**:
| Action | Value produced or displayed | Source |
|---|---|---|
| Owner step (AC-1) | `ready_on`, `notify_started_on` | the job's clock (`utc_now`) |
| Owner step (AC-2) | `planned_host` | `cloudflare.full_domain(row.subdomain)` from the Books Signup |
| `owner_link` (AC-7) | the link's host | the primary address (`host_name`), else `frappe.local.site` |
| Redirect (AC-9) | target host | the primary address |
| Redirect (AC-9) | target path and query | the request (`frappe.request.full_path`) |
| Redirect (AC-9) | whether to hand over | `frappe.session.user` is not Guest |
| `start_move` (AC-10) | target path | the app's current route `fullPath`, sent as `path` |
| `take_move` (AC-10) | user and path | the cache entry for the token |
| Boot (AC-11) | `primary_host`, `planned_host` | the primary address, and the `books_planned_host` default |
| App move (AC-12) | "dirty" | any open form's document `dirty` flag |
| Banner (AC-13) | the address shown | `books.address.planned_host` |
| `/welcome` Ready card (AC-16) | the address | `signup_status` `address` (spec 0023 AC-8, unchanged) |

**Key invariants**:
- An API, asset or file request on the `.frappe.cloud` name is never redirected, so control site calls on `site` or `site_url` and the checkout return hosts of spec 0012 AC-9 keep working.
- A move token is used at most once, lives at most 60 seconds, and signs in only the user who made it. Its target path is stored on the server, never read from the take request, so `take_move` can't be an open redirect.
- Nothing moves a person away from a form with unsaved edits.
- A request is never Ready without a verified owner, and a domain failure after Ready never discards a site.

**Security model**:
- The redirect and handover sit in Books, behind the same host checks as every page. `take_move` is the only new guest entry point. It is rate limited, takes 32 bytes of randomness, works only on the primary address, and refuses a disabled user.
- The token travels only in one `Location` header and one request line (Frappe Cloud's proxy may log that request; 60 seconds and single use make a logged token worthless).
- `start_move` and `primary_address` need a signed in session. `start_move` is a POST under Frappe's CSRF check, so another site can't mint a token for a visitor.
- Accepted risk: a token isn't tied to one browser, so a user of the same site could send the owner their own move link and sign the owner in as themselves (login CSRF). Only staff of that same shop could do it, and they would gain nothing they can't already see, so this is written down, not blocked. Tying a token to one browser across two addresses would need a second step and isn't worth it here.
- No new secret or role. Billing Manager rights on the control site are unchanged.

**Configuration required**: none. `host_name` is already set by spec 0012's Primary step, and `books_control_url` already marks a hosted site.

**Critical test scenarios**:
- Happy path: claim, the Owner step passes, the request is Ready at once and the notice goes out, `owner_link` returns a password link on `rb-....frappe.cloud`, the owner works there with the banner showing, the Primary step switches `host_name`, the open app moves on the next route change and lands signed in on `<subdomain>.rarebooks.cc` (AC-1, AC-2, AC-7, AC-10, AC-12, AC-13).
- Redirect scope: once a primary address exists, `GET /books/sales-invoice` on the old name answers 302 (with a token when signed in), while `POST /api/method/...`, `GET /assets/...` and the service worker route are served there as today (AC-9).
- Token: a second use, an expired token, a token taken on the old name and a disabled user all land on `/login` signed out. Two concurrent takes sign in exactly once. A successful take is checked from a second request, so a session that wasn't committed fails the test (AC-10).
- Locked site: on a site past its trial, the redirect, `start_move` and `take_move` still work (AC-10a).
- Checkout: the real checkout and PayPal return URLs on the old name still finish, with the query kept (AC-9, spec 0012 AC-9).
- Release: releasing a Ready request whose domain is Working is refused (AC-5a).
- Dirty form: with an invoice open and unsaved, the app doesn't move until the next route change (AC-12).
- Domain failure after Ready: the site stays usable on `.frappe.cloud`, you get one ops email, the request stays Ready and no Discard case opens (AC-3, AC-4).
- Not hosted: a self hosted site has no `books.address` block, no redirect, and its service worker, install and push work as today (AC-11, AC-14).
- Patch: a request Preparing with step Domain becomes Ready once, and a second run does nothing (AC-5).

## Build plan

Tracer Bullet: one thin thread first, from Ready at the Owner step to a moved and signed in owner, then the guards and the polish.

1. [ ] Books: move `_primary_host` into `subscription/address.py` (callers and test patches updated), change `owner_link` to the current address, accept and store `planned_host` in `claim_site`. Confirm on Frappe 16 that `_reset_password` builds its link on `get_url()`, and so on `host_name` or the request host (AC-6, AC-7, AC-8).
2. [ ] Books: the `before_request` redirect with its path allowlist, plus `take_move` and the token store. Confirm how a `before_request` hook answers a redirect on Frappe 16 (raise `frappe.Redirect` with `frappe.flags.redirect_location`, or another way) and that `login_as` on the take request sets a cookie for that host. Add the three methods to the lock allowlist. List the real checkout and PayPal return paths and test each one through the redirect (AC-9, AC-10, AC-10a).
3. [ ] Control: Ready in the Owner step's transaction, `planned_host` in the claim payload, `mark_ready` removed from the Primary step (AC-1, AC-2).
4. [ ] Thread check on staging: one sign up opened on `.frappe.cloud`, then moved by a page reload after the Primary step, signed in (AC-1, AC-7, AC-9, AC-10).
5. [ ] Books: `start_move` and `primary_address`, the `books.address` boot block, the open document registry, the app's 60 second check with the dirty guard, the service worker unregister and the moving toast (AC-10, AC-11, AC-12).
6. [x] Books: the temporary address banner, and the service worker, install and push gate (AC-13, AC-14).
7. [ ] Control: failure rules, meaning the AC-17 domain cause and the Claimed branch of `_fail_domain` removed and tests updated, the release refusal while the domain is still being set up, then the rollout patch (AC-3, AC-4, AC-5, AC-5a).
8. [x] Marketing site: the three step checklist, the failed card mapping and the Ready card wording (AC-15, AC-16).
9. [ ] Rollout in the order in the Migration plan, then one live sign up watched from `/welcome` to the moved address (AC-1 to AC-16).

## Migration plan

**Strategy**: ordered deploys, no feature flag (each step is harmless without the next).
**Phases**:
1. Deploy Books to every hosted bench group. The redirect starts working for sites that already have a primary address (demo-site, demo-us and switched sign ups). `owner_link` now also answers before the move, but the control site doesn't ask yet.
2. Deploy the control site and run the patch (AC-5). Requests waiting on their domain turn Ready, and their owners get the Ready email.
3. Deploy the marketing site's checklist change. Until then, the old four step card still works, because Ready comes earlier and the page jumps to the site.
**Rollback**: revert the control site commit to bring back Ready at the Primary step. Rows the patch made Ready stay Ready, which is correct because their owners exist. Reverting Books removes the redirect and the handover; owners then use either address and sign in by hand.
**Risks**: a redirect rule that catches an API path would break control site calls, so the allowlist is tested against the paths `call_site` and the checkout use. Old `.frappe.cloud` links to sites with a primary address now redirect, which spec 0012 described as "keeps working".

## Consequences

**Positive**:
- The owner's wait drops from the domain steps (25 minutes or more) to the claim and the Owner step (about a minute or two).
- A slow certificate or a Cloudflare problem no longer fails a sign up or discards a site. It is an ops task with Retry domain.
- Every hosted site, old or new, ends up served on one address, so bookmarks and installed apps converge on `rarebooks.cc`.

**Negative / tradeoffs**:
- The owner's first minutes show `rb-xxxxxxxx.frappe.cloud` in the address bar, a less branded first impression, which the banner only explains.
- A new guest endpoint that signs people in (`take_move`) is now part of the attack surface. It is narrow, but it needs its tests kept.
- An app already installed from a `.frappe.cloud` address (the demo sites) opens in a browser tab once the redirect sends it to the other address; its user installs it again from `rarebooks.cc`.
- The app can't be installed and push can't be turned on until the move, so a phone user who signs up on the spot waits for the address for those.
- The Ready email and the analytics "ready" moment now mean "usable", not "on its address". Anyone reading the old meaning (digests, PostHog funnels from spec 0027) sees Ready earlier.

**Neutral**:
- Books now knows its planned address (`books_planned_host`), a small new piece of state set once at claim.
- The domain step machine of spec 0012 is unchanged. Only who waits on it changes.

## Follow-up

- [ ] Build task 2 confirms the Frappe 16 way to answer a redirect from `before_request` and the cookie host after `login_as`; record the answer in the code comment.
- [ ] The `site_ready` PostHog event (spec 0027, queued in `mark_ready`) moves with `mark_ready` to the Owner step, so it fires earlier. Note the date of the change on any PostHog funnel that times sign up to Ready.
- [ ] Spec 0012's text says the `.frappe.cloud` address "keeps serving the site". Add an "Amended by: spec 0038" line to specs 0012, 0014 and 0023 when this is accepted.
- [ ] Update the user doc `getting-started/create-your-site.mdx` (in `rarebooks-site`) to mention the temporary address and the automatic move.
