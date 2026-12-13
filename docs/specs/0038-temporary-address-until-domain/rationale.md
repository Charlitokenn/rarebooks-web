# 0038. Rationale: open the site on its Frappe Cloud address until the rarebooks.cc address is live

## Context

Self serve sign up (spec 0014) claims a prebuilt site from a warm pool, creates the owner's account (the Owner step), then runs spec 0012's five domain steps: DNS, Frappe Cloud, Certificate, Ping and Primary. The 5 minute job runs one step per site per run, so the domain work takes 25 minutes at best, and longer when the certificate is slow. The sign up only turns Ready in the Primary step's transaction, and Books' `owner_link` refuses with 409 until `host_name` is the subdomain address. So a new visitor watches a checklist on `/welcome` for half an hour or more, though the site has been usable since the Owner step.

The site answers on two hosts at once: its Frappe Cloud name (`rb-<hex>.frappe.cloud`) and, after the Primary step, `<subdomain>.rarebooks.cc`. Both serve the same database and cache. The control site talks to the site over `site_url` and, as a fallback, its `site` name. Checkout return URLs may use either host (spec 0012 AC-9). Browser login cookies, service workers, installed web apps and push subscriptions all belong to one host, so moving a person between hosts loses each of them unless something carries it over.

There's a second cost to the current wait. A domain failure fails the whole sign up and discards the site (spec 0014 AC-17), which is right only because the owner has never used it. Once the owner can work early, that rule would throw away real books, and spec 0014 AC-19 already refuses to discard a site whose owner has logged in.

Doing nothing keeps the long wait at the moment a visitor is most likely to give up, and it keeps a DNS or certificate problem visible to the customer as "we hit a problem setting up your site".

## Options considered

### Option 1: Wait for the address (today)

Keep Ready at the Primary step and only open the site on `rarebooks.cc`. You could shorten the wait by running more than one domain step per job run.

**Pros**:
- The owner only ever sees the branded address. There are no two hosts to manage and no handover.
- Nothing new to build.

**Cons**:
- The certificate step is outside our control and often takes minutes, so the wait stays long even with faster steps.
- A domain failure still blocks and discards a sign up the visitor could have used.

### Option 2: Ready at the Owner step, Books side redirect and session handover (chosen)

The sign up turns Ready when the owner exists. The owner opens the site on its Frappe Cloud name. When the primary address appears, Books redirects browser page loads from the old name to it, and the open app checks every minute and moves when it's safe. A single use token in the shared cache carries the session across.

**Pros**:
- The wait shrinks to the claim and the Owner step.
- Uses the existing Ready meaning everywhere (the welcome redirect, the email, `owner_link`, release, the removal round), so the marketing site barely changes.
- Only page paths redirect, so API calls on the old name, which the control site and checkout depend on, are untouched.
- Domain failures become ops work and never touch the customer.

**Cons**:
- A new guest endpoint that signs people in.
- The first minutes are on an unbranded address, and app install and push wait for the move.

### Option 3: A new status between Preparing and Ready

Add a status such as Open, reached at the Owner step. Ready keeps meaning "on its address". The welcome page and email act on Open.

**Pros**:
- Status stays exact: you can tell "usable" from "on its address" on the Books Signup.

**Cons**:
- Every reader of status (the Worker and D1, the checklist, the notice sweep, release, the removal round gating, PostHog) needs to learn the new value, for information the site's own `domain_status` already carries.

### Option 4: Frappe Cloud's domain redirect setting

Set Frappe Cloud's redirect so the old host forwards to the primary domain, with no code in Books.

**Pros**:
- No redirect code to maintain.

**Cons**:
- It's unclear whether it covers the default `.frappe.cloud` name, and it would redirect API calls the control site sends to that name.
- It can't carry the session or wait for unsaved forms.

## Rationale

The long wait comes from one step outside our control (the certificate), so making steps faster (Option 1) can't fix it. The fix is to stop making the owner wait for the address at all. Of the ways to do that, moving Ready to the Owner step (Option 2) reuses the existing meaning of Ready: the welcome page, the email, `owner_link`, release and the removal round already do the right thing once the owner exists. A new status (Option 3) would add a value to every one of them only to repeat what `domain_status` already says.

The move itself belongs in Books, not at Frappe Cloud (Option 4). Only Books knows which requests are browser pages and which are API calls the control site relies on. Only Books can see the signed in user to carry the session over. And only the app knows when a form has unsaved edits. The shared cache across both hosts makes a short, single use token the simplest safe handover. Asking the owner to sign in again was the simpler alternative, rejected because it puts an unexpected login in front of someone in their first hour.

Gating the service worker, install and push to the primary address follows from the same one host rule: anything bound to the temporary host would break or bounce at the move. Moving the domain failure out of the sign up's failure rules follows from the owner now using the site: spec 0014 AC-19 would refuse the discard anyway, so the sign up would be Failed with nothing to do.
