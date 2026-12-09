# 0036. Grand slam offers: rationale

## Context

RareBooks sells one plan: TZS 300,000 a year in Tanzania, or USD 39 a month or USD 399 a year elsewhere, after a 21 day free trial with no card. The marketing site (specs 0019 and 0020) shows that plan next to a feature list. Setup services exist (Quick Start at TZS 75,000 with a 3 month rebate, notebook digitization, a free import abroad), but they read as add ons, not as part of what you buy. Nothing on the site promises a refund.

An offer review against the $100M Offers framework (the value equation: dream outcome and likelihood, over time and effort) scored the current offer about 4 out of 10. The market is right: Tanzanian shops on notebooks feel real pain and are easy to reach. But the price isn't tied to an outcome, the setup has no name or value, the risk sits with the buyer, and nothing rewards committing early. The founder chose to put two named offers on the site: Funga Daftari for Tanzania and The Weekend Switch abroad.

The forces are:
- The site is one Astro Worker that renders by country on every request (spec 0019). Copy lives in `src/constants/` and every number is filled from constants.
- Homepage speed is a goal (spec 0022), so no client script should be added.
- Every claim on the site has to be true and checked (spec 0020 AC-11). An offer that over promises does more harm than the plain plan.
- There is no refund flow on the control site. Services are delivered by hand by a small team, so capacity is real and limited (the founder set 10 shop setups a month).
- Two specs already own the homepage and pricing copy, so this change has to say clearly which strings it takes over.

## Options considered

### Option 1: Copy only, edited in place

Change the strings in `home.ts` and `pricingPage.ts` and reuse the current components: the teaser stays, and the setup cards are reworded into the offer.

**Pros**:
- The smallest diff, with no new component.
- Fastest to ship.

**Cons**:
- The offer would be written twice (homepage teaser and pricing setup cards), and the two would drift.
- The setup card shape (name, price, check list) can't show a guarantee box, a setup note or a capacity line without being overloaded.
- The per day and 3 month figures would end up typed into strings.

### Option 2: A shared offer model and one `MkOffer` component (chosen)

Add `offers.ts` with one `OfferCopy` per version, derive the numbers in `lib/marketing`, and render with one `MkOffer` component on both pages. The homepage teaser is replaced by the offer band, and the pricing setup section renders the same component.

**Pros**:
- One source for each offer, so the homepage and `/pricing` match by construction.
- Numbers stay in constants (AC-6), and the guarantee and capacity get their own slots.
- No backend, no script, and the same page rendering model as specs 0019 and 0020.

**Cons**:
- A new component and constants file to maintain.
- The copy that specs 0019 and 0020 own moves here, so those specs need a pointer note.

### Option 3: A separate `/offer` landing page

Build a long sales page at `/offer` for ads and WhatsApp links, and only link to it from the homepage and pricing.

**Pros**:
- Room for a full value stack, stories and a long FAQ without touching the existing pages.
- Easy to measure as an ad landing page.

**Cons**:
- Most visitors reach the homepage and `/pricing`, and they would still see the old commodity plan.
- A third place where prices and promises live.
- The founder chose the homepage and pricing placement.

## Rationale

Option 2 fits the forces best. The site's rule is that copy and numbers live once in `src/constants/` and are filled in. An offer that appears on two pages is exactly where Option 1 would break that rule and let the pages drift. Option 2 keeps the existing country split, server rendering and mk design system, and adds no script, so the load speed goal holds.

The founder's choices shaped the offer itself, not just the layout:
- **Real prices only, no total value**: two of the bonus values were estimates, and inflating a stack breaks the framework's own ethical rule.
- **No loss anchor yet**: the 2% stock loss figure isn't checked with real owners.
- **A fixed capacity of 10 shops a month instead of a counter**: a live counter would need control site data, and the real limit is the team.
- **Both guarantees, claimed by email or chat**: these are the strongest risk reversal, but they are by hand promises. That's why AC-12 makes every promise a checked line in `verify.md` and the Refunds section goes into the terms in the same change.

Option 3 was the runner up. It's worth revisiting once paid ads start, because it could reuse `MkOffer` and `offers.ts` unchanged.

### Offer design record (from the review)

- Tanzania stack: RareBooks for a year; Shop setup, Madeni transfer, and the day 3 and day 14 calls (together the TZS 75,000 Quick Start, free when paid by day 21); the 30 day Balance match promise; the 3 month Consistency reward for every Tanzania yearly payer. The Digitize card stays as a paid upgrade.
- Abroad stack: the yearly plan; history import; POS and barcode setup; a month end check call. All three are free when you take the yearly plan during the trial. The guarantee covers yearly plans only (monthly plans can already be cancelled).
- Guarantee window: 60 days from the day of payment, for both offers.
- Names: Funga Daftari (Swahili, "close the notebook") and The Weekend Switch.
