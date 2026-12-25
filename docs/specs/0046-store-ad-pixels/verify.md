# Verify: TikTok and Meta pixels on the store · spec 0046 · updated 2026-12-25

_Steps derived from spec 0046 acceptance criteria and its Value sourcing table. `/check verify` runs these; `/test` locks the durable ones._

Before you start: open the store on a site that sells in TZS, with delivery, pay on delivery, one taxed item, one item with only 3 in stock and one with no price. Have a Books Manager, a Books User and a Books Cashier ready. Browse the store signed out. For the last group you also need a public staging store and a real TikTok and Meta ad account.

## UI / manual

- [ ] Open Online Store as a Manager → an "Ad tracking" section with both ids and the rate; a Books User and a Cashier can't open it → AC-1
- [ ] Paste a plain id, then the whole pixel code of each network → only the id is kept; paste a Meta id in the TikTok field, or code with two ids → refused with "We couldn't find a pixel ID in…" → AC-2
- [ ] Save with an id and no rate → it saves and warns by name about the networks that may not take TZS; a rate below 0 is refused; on a USD site the rate is hidden → AC-3
- [ ] Look at the network requests on home, a group, an item, the cart, checkout, an order, search and a policy page → pixels load only on the first four; checkout asks for none until an order is placed; the others never do → AC-4 (which pages source)
- [ ] Browse the store signed in as staff → no pixel loads → AC-4 (visitor source)
- [ ] Turn ad tracking off with the store open in a second tab, then press "One more" and Add to cart there → nothing is sent, TikTok's own `Click` included, until it is turned on again; the same with Global Privacy Control on, and with storage blocked → AC-5
- [ ] Open an item on a slow connection → the page draws first and the networks' files come after it has loaded → AC-6
- [ ] View an item, add 2, open the cart, press Checkout → one page view per page, then ViewContent, AddToCart and InitiateCheckout, once each → AC-7
- [ ] Add 3 of the item when only 1 more fits → AddToCart says 1, with the price of 1; press again → nothing is sent → AC-7 (quantity and value sources)
- [ ] Compare ViewContent with the item page, and InitiateCheckout with the cart total → same id, price, lines and total → AC-8 (item and cart sources)
- [ ] View the item with no price → an event with no value and no currency → AC-8
- [ ] With a rate of 2,600 → amounts are in USD, value to 2 decimals and price to 4; with no rate → no amounts; on a KES site TikTok gets KES and Meta gets USD → AC-9 (currency and rate sources)
- [ ] Place an order → one Purchase to each network from `/checkout`, with the order's grand total, currency and lines, and an id that is not the order number or its token → AC-10 (purchase and id sources)
- [ ] Lose the answer to Place order and press it again, or reload and press "See your order" → still one Purchase; an order over 24 hours old or cancelled sends none → AC-10 (age source)
- [ ] Block both networks, then make them hang → the order page opens at once, then within 2 seconds, with "Opening your order…" and no form fields meanwhile → AC-11
- [ ] Hang a network's first file, then only its second one, and order → the Purchase goes out from the next store page, once; 25 hours later it is dropped → AC-12
- [ ] Open the privacy page with one id, then both, and with no privacy text written → the notice names just those networks, says that buttons and links you press are recorded, and the button turns tracking off and on → AC-13 (network names source)
- [ ] Look at the footer and the checkout with an id set, then without → "This store uses ad pixels." and the privacy links show only with one → AC-14
- [ ] Remove a pixel → the notice changes and the shop's own privacy text does not → AC-15
- [ ] Use a made up id and order → the store, cart and checkout work as before → AC-16
- [ ] Write a bad id straight to the database → that pixel and its name are left out everywhere; the rate never reaches a store page → AC-17
- [ ] View the page source with no id, then with one → one inline script and no `src` both times; no ad code at all without an id → AC-18
- [ ] Search, then open the home page; open the home page from an order page → the next page sees neither the search nor the order's address → AC-4
- [ ] Read the settings in Kiswahili → the new section has no English left → AC-18

## With real ad accounts (public staging store, phone sized browser, TZS)

- [ ] Follow a sale in each network's Test events tool → ViewContent, AddToCart, InitiateCheckout and one Purchase, with the right value and currency → AC-19
- [ ] Send one event in TZS to Meta → note whether it is taken, and add TZS to `META_CURRENCIES` in `ads.py` if so → AC-9, AC-19
- [ ] Order on a slowed down connection → the Purchase arrives from the next store page; note how often one is lost → AC-12, AC-19
- [ ] Check which address the networks' cookies are set on → no other shop shares them → AC-19

## Commands

- [ ] `bench --site <site> run-tests --app frappe_books --module frappe_books.tests.test_store_ads` → 24 pass → AC-1 to AC-4, AC-8 to AC-10, AC-13 to AC-18
- [ ] `cd frontend && npx playwright test --trace off online-store-ads online-store.spec` with the test bench variables set → all pass → AC-1, AC-2, AC-4 to AC-14, AC-16
- [ ] `cd frontend && yarn test` → all pass → AC-2, AC-3
