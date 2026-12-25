import { expect, test, type Page, type Route } from '@playwright/test';
import {
  HELPERS,
  PHONE,
  SIZES,
  closeStore,
  expectStorePage,
  openStore,
} from './helpers/store';
import { bench, benchExecute, site } from './helpers/subscription';

// From the cart to the thank you page (spec 0044).
test.skip(!bench || !site, 'Requires an explicit Frappe test bench and site');

const CART = 'books_store_cart_v1';
const SEEN = 'books_store_seen_v1';
const FULFIL = 'books_store_fulfil_v1';
const KEY = 'books_store_order_key_v1';
const REVIEW = '**/api/method/frappe_books.store.checkout.review';
const PLACE = '**/api/method/frappe_books.store.checkout.place_order';
// 85,000 with 18% tax, and untracked.
const VICE = 'Workshop bench vice';
// 22,000 with no tax, and 3 in stock, all at the Town shop.
const CLAMP = 'Workshop clamp';
const SOLD_OUT = 'Workshop anvil';
const LONG_NAME =
  'Spirit level 60 cm with magnetic base, three vials and a verylongunbrokenmodelnumberABC123456789';
const LOST =
  "We couldn't tell if your order went through. Press Place order again. You won't order twice.";
const DELIVERY = { v: 1, mode: 'delivery', point: null };

test.beforeAll(async ({ request }) => {
  test.setTimeout(150_000);
  await openStore(request);
});

test.afterAll(closeStore);

const status = (page: Page) => page.getByRole('status');
const notices = (page: Page) => page.locator('[data-notices] p');
const summary = (page: Page) =>
  page.getByRole('region', { name: 'Your order' });
const placeButton = (page: Page) =>
  page.getByRole('button', { name: 'Place order' });
const shopLink = (page: Page) => page.locator('[data-shop-link] a');
const onDelivery = (page: Page) =>
  page.getByRole('radio', { name: 'Pay on delivery' });
const thankYou = (page: Page) =>
  page.getByRole('heading', { name: 'Thank you' });

const cartOf = (...lines: [string, number][]) => ({
  [CART]: { v: 1, lines: lines.map(([item, qty]) => ({ item, qty })) },
  [FULFIL]: DELIVERY as unknown,
});

const stored = (page: Page, key: string) =>
  page.evaluate((name) => JSON.parse(localStorage.getItem(name)!), key);

/** Opens the checkout with these values already in the browser. */
async function openCheckout(page: Page, values: Record<string, unknown>) {
  await page.goto('/policies/returns');
  await page.evaluate((all) => {
    for (const [key, value] of Object.entries(all)) {
      localStorage.setItem(key, JSON.stringify(value));
    }
  }, values);
  await page.goto('/checkout');
}

// A number of its own for each order, since one may have only 3 unpaid ones.
let buyers = 100;

async function fillIn(page: Page, name = 'Neema Mushi') {
  buyers += 1;
  await page.getByLabel('Name', { exact: true }).fill(name);
  await page
    .getByLabel('Phone', { exact: true })
    .fill(`+255 712 000 ${buyers}`);
  await page.getByLabel('Area or street').fill('Mikocheni, Ruvu Street');
  await onDelivery(page).check();
}

async function openFilled(page: Page, ...lines: [string, number][]) {
  await openCheckout(page, cartOf(...lines));
  await expect(placeButton(page)).toBeEnabled();
  await fillIn(page);
}

/** Answers `place_order` once with this, then lets the rest through. */
async function answerOnce(page: Page, answer: (route: Route) => unknown) {
  await page.route(PLACE, (route) => answer(route) as Promise<void>, {
    times: 1,
  });
}

/** The server saves the order and the buyer never hears of it. */
async function loseTheAnswer(route: Route) {
  await route.fetch();
  await route.abort();
}

for (const { name, viewport } of SIZES) {
  test.describe(name, () => {
    test.use({ viewport });

    // covers: AC-1, AC-2, AC-3, AC-14, AC-15, AC-16, AC-23, AC-24
    test('a buyer orders from an item page to the thank you page', async ({
      page,
    }) => {
      await page.goto(`/item/${encodeURIComponent(VICE)}`);
      await page.getByRole('button', { name: 'Add to cart' }).click();
      await expect(status(page)).toHaveText('Added to cart.');
      await page.goto('/cart');
      await page.getByRole('radio', { name: 'Pickup at Town shop' }).check();
      const requests: string[] = [];
      page.on('request', (request) =>
        requests.push(`${request.method()} ${new URL(request.url()).pathname}`)
      );
      await page.getByRole('link', { name: 'Checkout' }).click();

      await expect(summary(page)).toContainText(`1 × ${VICE}`);
      await expect(summary(page)).toContainText('Mkwepu Street');
      await expect(summary(page)).toContainText(/Total\s*\S+ 100,300/);
      await expect(page.getByLabel('Area or street')).toBeHidden();
      await expect(notices(page)).toHaveCount(0);
      await expect(page.getByRole('radio', { checked: true })).toHaveCount(0);
      await expect(page.getByText('Lipa Namba 123456')).toHaveCount(0);
      await expectStorePage(page);
      const sizes = await page
        .locator('[data-field]')
        .evaluateAll((all) =>
          all.map((each) => getComputedStyle(each).fontSize)
        );
      expect(new Set(sizes)).toEqual(new Set(['16px']));
      const form = (await page.locator('[data-fields]').boundingBox())!;
      const side = (await summary(page).boundingBox())!;
      if (viewport === PHONE) {
        expect(side.y).toBeGreaterThan(form.y + form.height);
      } else {
        expect(side.x).toBeGreaterThan(form.x + form.width);
      }

      await page.getByLabel('Name', { exact: true }).fill('A & B');
      await page.getByLabel('Phone', { exact: true }).fill('+255712000001');
      await page.getByRole('radio', { name: 'Lipa Namba' }).check();
      expect(
        JSON.stringify(await page.evaluate(() => ({ ...localStorage })))
      ).not.toContain('712000001');
      await placeButton(page).click();

      await expect(thankYou(page)).toBeVisible();
      await expect(page).toHaveURL(/\/order\/[0-9a-f]{32}$/);
      await expect(page.getByText('Waiting for your payment.')).toBeVisible();
      await expect(page.getByText('Lipa Namba 123456, Kilima')).toBeVisible();
      await expect(
        page.getByText(/^Write WEB-\d+ as the payment reference\.$/)
      ).toBeVisible();
      await expect(summary(page)).toContainText('Pickup at Town shop');
      const message = new URL(
        (await page
          .getByRole('link', { name: 'Message the shop' })
          .getAttribute('href'))!
      ).searchParams.get('text');
      expect(message).toMatch(/^Hello, I placed order WEB-\d+ for .+: http/);
      await expectStorePage(page);
      expect((await stored(page, CART)).lines).toEqual([]);
      expect(await stored(page, KEY)).toBeNull();
      expect((await stored(page, FULFIL)).mode).toBe('pickup');
      const asked = requests
        .filter((request) => !request.includes('/files/'))
        .map((request) => request.replace(/[0-9a-f]{32}/, 'token'));
      expect(asked).toEqual([
        'GET /checkout',
        'POST /api/method/frappe_books.store.checkout.review',
        'POST /api/method/frappe_books.store.checkout.place_order',
        'GET /order/token',
      ]);

      // Back goes to the cart, not to the form that was sent.
      await page.goBack();
      await expect(page).toHaveURL('/cart');
    });
  });
}

test.describe('on a phone', () => {
  test.use({ viewport: PHONE });

  // covers: AC-2, AC-3, AC-6, AC-24
  test('a long order for delivery fits, with every message showing', async ({
    page,
  }) => {
    await openCheckout(page, cartOf([LONG_NAME, 2], [SOLD_OUT, 1], [CLAMP, 9]));
    await expect(notices(page)).toHaveText([
      `Only 3 left, so we lowered your quantity of ${CLAMP} to 3.`,
      `${SOLD_OUT} can't be ordered right now and was left out.`,
    ]);
    await expect(summary(page)).toContainText(/Delivery\s*\S+ 5,000/);
    await placeButton(page).click();
    await expect(page.locator('.field-error:visible')).toHaveCount(4);
    await expectStorePage(page);
  });
});

// covers: AC-4, AC-17
test('every mistake is shown at its field and nothing typed is lost', async ({
  page,
}) => {
  await openCheckout(page, cartOf([VICE, 1]));
  await expect(placeButton(page)).toBeEnabled();
  const phone = page.getByLabel('Phone', { exact: true });
  await page.getByLabel('Order note (optional)').fill('Call at noon');
  await phone.fill('12');
  await placeButton(page).click();
  const name = page.getByLabel('Name', { exact: true });
  await expect(name).toBeFocused();
  await expect(name).toHaveAccessibleDescription('Enter your name.');
  await expect(name).toHaveAttribute('aria-invalid', 'true');
  await expect(phone).toHaveAccessibleDescription(
    /^Enter a phone number we can reach you on/
  );
  await expect(page.getByLabel('Area or street')).toHaveAccessibleDescription(
    'Tell us where to deliver.'
  );
  await expect(
    page.getByRole('radiogroup', { name: 'How do you want to pay?' })
  ).toHaveAccessibleDescription('Choose how you want to pay.');
  await expect(phone).toHaveValue('12');

  await fillIn(page);
  await placeButton(page).click();
  await expect(thankYou(page)).toBeVisible();
  await expect(
    page.getByText('We deliver to the address you gave us.')
  ).toBeVisible();
  await expect(page.getByText('Order received. You pay')).toBeVisible();
});

// covers: AC-2, AC-20
test('Enter in a field sends nothing and puts nothing in the address', async ({
  page,
}) => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route(REVIEW, async (route) => {
    await held;
    await route.continue();
  });
  await openCheckout(page, cartOf([VICE, 1]));
  const name = page.getByLabel('Name', { exact: true });
  await name.fill('Neema Mushi');
  await expect(placeButton(page)).toBeDisabled();
  await name.press('Enter');
  release();
  await expect(placeButton(page)).toBeEnabled();
  await name.press('Enter');
  await expect(page).toHaveURL('/checkout');
  await expect(name).toHaveValue('Neema Mushi');
  expect(await stored(page, KEY)).toBeNull();
});

// covers: AC-6, AC-8
test('what changed while the buyer typed is said and must be agreed again', async ({
  page,
}) => {
  await openFilled(page, [VICE, 1]);
  await page.route(
    PLACE,
    async (route) => {
      const body = route.request().postDataJSON();
      body.agreed.lines[0][2] = '80000';
      body.agreed.total = '99400';
      await route.continue({ postData: JSON.stringify(body) });
    },
    { times: 1 }
  );
  await placeButton(page).click();
  await expect(notices(page)).toHaveText([
    /^Price of Workshop bench vice changed from \S+ 80,000 to \S+ 85,000\.$/,
    /^The total is now \S+ 106,200\.$/,
  ]);
  await expect(page.locator('[data-notices]')).toBeFocused();
  await expect(onDelivery(page)).toBeChecked();
  await expect(page.getByLabel('Name', { exact: true })).toHaveValue(
    'Neema Mushi'
  );
  await placeButton(page).click();
  await expect(thankYou(page)).toBeVisible();
});

// covers: AC-13, AC-19
test('an order whose answer was lost is not placed twice', async ({ page }) => {
  await openFilled(page, [VICE, 1]);
  await answerOnce(page, loseTheAnswer);
  await placeButton(page).click();
  await expect(status(page)).toHaveText(LOST);
  await expect(placeButton(page)).toBeFocused();
  const { key } = await stored(page, KEY);
  let again: { key?: string; existing?: boolean } = {};
  await answerOnce(page, async (route) => {
    const response = await route.fetch();
    again = {
      key: route.request().postDataJSON().request_key,
      existing: (await response.json()).message.existing,
    };
    await route.fulfill({ response });
  });
  await placeButton(page).click();
  await expect(thankYou(page)).toBeVisible();
  expect(again).toEqual({ key, existing: true });
});

// covers: AC-13
test('changes made after a lost answer are told not to be in the order', async ({
  page,
}) => {
  await openFilled(page, [VICE, 1]);
  await answerOnce(page, loseTheAnswer);
  await placeButton(page).click();
  await expect(status(page)).toHaveText(LOST);
  await page.getByLabel('Area or street').fill('Masaki');
  await placeButton(page).click();
  await expect(
    page.getByRole('heading', { name: /^You already placed order WEB-\d+\.$/ })
  ).toBeFocused();
  await expect(
    page.getByText(
      'Your last changes are not in it. Message the shop to change it.'
    )
  ).toBeVisible();
  await expect(placeButton(page)).toBeHidden();
  await expectStorePage(page);
  expect((await stored(page, CART)).lines).toHaveLength(1);
  // Another look at the cart still says so.
  const review = page.waitForResponse(REVIEW);
  await page.evaluate(() =>
    dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }))
  );
  await review;
  await page.waitForTimeout(200);
  await expect(
    page.getByText('Your last changes are not in it.')
  ).toBeVisible();
  await page.getByRole('button', { name: 'See your order' }).click();
  await expect(thankYou(page)).toBeVisible();
  expect((await stored(page, CART)).lines).toEqual([]);
});

// covers: AC-13
test('a try that never reached the shop is a normal order with the edits', async ({
  page,
}) => {
  await openFilled(page, [VICE, 1]);
  await answerOnce(page, (route) => route.abort());
  await placeButton(page).click();
  await expect(status(page)).toHaveText(LOST);
  await page.getByLabel('Area or street').fill('Masaki');
  await placeButton(page).click();
  await expect(thankYou(page)).toBeVisible();
});

// covers: AC-8, AC-13
test('the last units ordered before are the buyer’s own order, not sold out', async ({
  page,
}) => {
  await benchExecute(`${HELPERS}.remove_orders`);
  await openFilled(page, [CLAMP, 3], [VICE, 1]);
  await answerOnce(page, loseTheAnswer);
  await placeButton(page).click();
  await expect(status(page)).toHaveText(LOST);
  await page.reload();
  const told = page.getByRole('heading', { name: 'You already placed order' });
  await expect(told).toBeVisible();
  await expect(page.getByText('Your last changes')).toBeHidden();
  await expect(placeButton(page)).toBeHidden();

  await page.getByRole('button', { name: 'Start a new order' }).click();
  await expect(notices(page)).toHaveText([
    `${CLAMP} can't be ordered right now and was left out.`,
  ]);
  await expect(summary(page)).toContainText(`1 × ${VICE}`);
  await expect(told).toBeHidden();
  expect(await stored(page, KEY)).toBeNull();
  await fillIn(page);
  await placeButton(page).click();
  await expect(thankYou(page)).toBeVisible();
  // Only what was ordered leaves the cart.
  expect((await stored(page, CART)).lines).toEqual([{ item: CLAMP, qty: 3 }]);
  await benchExecute(`${HELPERS}.remove_orders`);
});

// covers: AC-13, AC-19
test('after 30 seconds without an answer the buyer can try again', async ({
  page,
}) => {
  await page.clock.install();
  await openCheckout(page, cartOf([VICE, 1]));
  await expect(placeButton(page)).toBeEnabled();
  await fillIn(page);
  let sent = false;
  await answerOnce(page, () => {
    sent = true;
  });
  await placeButton(page).click();
  await expect.poll(() => sent).toBe(true);
  await page.clock.runFor(29_000);
  await expect(placeButton(page)).toBeDisabled();
  await expect(page.getByLabel('Name', { exact: true })).toBeDisabled();
  await page.clock.runFor(1_500);
  await expect(placeButton(page)).toBeEnabled();
  await page.clock.runFor(100);
  await expect(status(page)).toHaveText(LOST);
});

// covers: AC-13, AC-18, AC-19
test('each answer that is not an order says what to do', async ({ page }) => {
  await openFilled(page, [VICE, 1]);
  const notPlaced = "We couldn't place your order. Message the shop.";
  const busy = 'The store is busy. Press Place order again.';
  for (const [answer, message, withShop] of [
    [
      { status: 429, json: {} },
      'Too many tries. Wait a while and try again.',
      true,
    ],
    [{ status: 404, json: {} }, notPlaced, true],
    [{ status: 417, json: {} }, notPlaced, true],
    [{ json: { message: { state: 'refused', message: busy } } }, busy, true],
    [{ status: 502, body: '' }, LOST, false],
    [{ body: 'half' }, LOST, false],
    [{ json: { message: null } }, LOST, false],
  ] as const) {
    await answerOnce(page, (route) => route.fulfill(answer));
    await placeButton(page).click();
    await expect(status(page)).toHaveText(message);
    await expect(shopLink(page)).toBeVisible({ visible: withShop });
    await expect(placeButton(page)).toBeEnabled();
  }
  await expect(page.getByLabel('Name', { exact: true })).toHaveValue(
    'Neema Mushi'
  );
});

// covers: AC-3, AC-18, AC-19
test('when the review does not load the buyer can try again', async ({
  page,
}) => {
  const failed = "We couldn't load prices. Check your connection.";
  const answers: [(route: Route) => Promise<void>, string][] = [
    [(route) => route.abort(), failed],
    [(route) => route.fulfill({ status: 500, body: '' }), failed],
    [(route) => route.fulfill({ json: {} }), failed],
    [
      (route) => route.fulfill({ status: 429, json: {} }),
      'Too many tries. Wait a minute and try again.',
    ],
  ];
  let next = 0;
  await page.route(REVIEW, (route) =>
    next < answers.length ? answers[next++][0](route) : route.continue()
  );
  await openCheckout(page, cartOf([VICE, 1]));
  for (const [, message] of answers) {
    await expect(status(page)).toHaveText(message);
    await expect(placeButton(page)).toBeDisabled();
    await expectStorePage(page);
    await page.getByRole('button', { name: 'Try again' }).click();
  }
  await expect(summary(page)).toBeVisible();
  await expect(placeButton(page)).toBeEnabled();
  await expect(status(page)).toBeEmpty();
});

// covers: AC-3
test('a cart that can not be ordered says why, with a way back', async ({
  page,
}) => {
  for (const [values, reason] of [
    [{ [CART]: { v: 1, lines: [] } }, 'Your cart is empty.'],
    [cartOf([SOLD_OUT, 1]), 'Nothing in your cart can be ordered right now.'],
    [
      { ...cartOf([VICE, 1]), [FULFIL]: null },
      'Choose delivery or pickup in your cart.',
    ],
  ] as const) {
    await openCheckout(page, values);
    await expect(page.getByText(reason)).toBeVisible();
    await expect(placeButton(page)).toBeHidden();
    await expect(page.getByLabel('Name', { exact: true })).toBeHidden();
    await expectStorePage(page);
  }
  await page.getByRole('link', { name: 'Back to your cart' }).click();
  await expect(page).toHaveURL('/cart');
});

// covers: AC-3
test('a change in another tab is reviewed, but never during a try', async ({
  page,
  context,
}) => {
  await openFilled(page, [VICE, 1]);
  const other = await context.newPage();
  await other.goto('/policies/returns');
  const setQty = (qty: number) =>
    other.evaluate(
      ([key, value]) => localStorage.setItem(key, value),
      [CART, JSON.stringify(cartOf([VICE, qty])[CART])]
    );
  await setQty(2);
  await expect(summary(page)).toContainText(`2 × ${VICE}`);
  await expect(onDelivery(page)).toBeChecked();

  const reviews: string[] = [];
  page.on('request', (request) => {
    if (request.url().includes('checkout.review')) reviews.push(request.url());
  });
  let held: Route | undefined;
  await answerOnce(page, (route) => {
    held = route;
  });
  await placeButton(page).click();
  await expect.poll(() => !!held).toBe(true);
  await setQty(3);
  await page.waitForTimeout(300);
  expect(reviews).toEqual([]);
  await held!.fulfill({
    json: { message: { state: 'refused', message: 'The store is busy.' } },
  });
  await expect(summary(page)).toContainText(`3 × ${VICE}`);
  expect(reviews).toHaveLength(1);
});

// covers: AC-1, AC-19
test('a store that closed meanwhile shows its closed page', async ({
  page,
}) => {
  await openFilled(page, [VICE, 1]);
  await page.route('**/checkout', (route) =>
    route.fulfill({ contentType: 'text/html', body: '<h1>Closed page</h1>' })
  );
  await answerOnce(page, (route) =>
    route.fulfill({ json: { message: { state: 'closed' } } })
  );
  await placeButton(page).click();
  await expect(
    page.getByRole('heading', { name: 'Closed page' })
  ).toBeVisible();
});

// covers: AC-19
test('a browser that blocks storage offers WhatsApp instead', async ({
  page,
}) => {
  const errors: Error[] = [];
  page.on('pageerror', (error) => errors.push(error));
  const order = page.getByRole('link', { name: 'Order on WhatsApp' });
  // Reading works and writing is refused, as with full storage: no key, so no try.
  await openFilled(page, [VICE, 1]);
  await page.evaluate(() => {
    Storage.prototype.setItem = () => {
      throw new DOMException('Full', 'QuotaExceededError');
    };
  });
  await placeButton(page).click();
  await expect(status(page)).toHaveText('Your browser blocked the cart.');
  await expect(order).toBeVisible();

  await page.addInitScript(() =>
    Object.defineProperty(window, 'localStorage', { value: null })
  );
  await page.goto('/checkout');
  await expect(status(page)).toHaveText('Your browser blocked the cart.');
  await expect(order).toBeVisible();
  await expect(placeButton(page)).toBeHidden();
  await expect(page.getByLabel('Name', { exact: true })).toBeHidden();
  await expectStorePage(page);
  expect(errors).toEqual([]);
});

// covers: AC-14
test('a new price for what stays in the cart is still told there', async ({
  page,
}) => {
  await openCheckout(page, {
    ...cartOf([VICE, 1], [SOLD_OUT, 1]),
    [SEEN]: { v: 1, prices: { [VICE]: '85000', [SOLD_OUT]: '22000' } },
  });
  await fillIn(page);
  await placeButton(page).click();
  await expect(thankYou(page)).toBeVisible();
  expect((await stored(page, SEEN)).prices).toEqual({ [SOLD_OUT]: '22000' });
});

test.describe('without JavaScript', () => {
  test.use({ javaScriptEnabled: false });

  // covers: AC-19
  test('the page says what to do and shows no form', async ({ page }) => {
    await page.goto('/checkout');
    const told = page.locator('noscript > p');
    await expect(told).toHaveText('Turn on JavaScript to place your order.');
    await expect(told).toBeVisible();
    await expect(page.getByLabel('Name', { exact: true })).toBeHidden();
    await expect(
      page.getByRole('link', { name: 'Back to the store' })
    ).toBeVisible();
  });
});
