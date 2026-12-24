import { expect, test, type Page, type Route } from '@playwright/test';
import {
  SIZES,
  PHONE,
  closeStore,
  expectStorePage,
  openStore,
} from './helpers/store';
import { bench, signInAsBooksUser, site } from './helpers/subscription';

// The buyer's cart, from Add to cart to its total (spec 0043).
test.skip(!bench || !site, 'Requires an explicit Frappe test bench and site');

const CART = 'books_store_cart_v1';
const SEEN = 'books_store_seen_v1';
const FULFIL = 'books_store_fulfil_v1';
const QUOTE = '**/api/method/frappe_books.store.cart.quote';
// 85,000 with 18% tax, and untracked.
const VICE = 'Workshop bench vice';
// 22,000 with no tax, and 3 in stock, all at the Town shop.
const CLAMP = 'Workshop clamp';
const SOLD_OUT = 'Workshop anvil';
const NO_PRICE = 'Workshop custom order';
const LONG_NAME =
  'Spirit level 60 cm with magnetic base, three vials and a verylongunbrokenmodelnumberABC123456789';

test.beforeAll(async ({ request }) => {
  test.setTimeout(150_000);
  await openStore(request);
});

test.afterAll(closeStore);

const line = (page: Page, item: string) =>
  page
    .getByRole('listitem')
    .filter({ has: page.getByRole('link', { name: item }) });
const box = (page: Page, item: string) =>
  line(page, item).getByRole('spinbutton', { name: 'Quantity' });
const notices = (page: Page) => page.locator('[data-notices] p');
const status = (page: Page) => page.getByRole('status');
const count = (page: Page) => page.locator('[data-cart-count]');
const totals = (page: Page) => page.getByRole('region', { name: 'Total' });
const checkoutLink = (page: Page) =>
  page.getByRole('link', { name: 'Checkout' });
const checkoutOff = (page: Page) =>
  page.getByRole('button', { name: 'Checkout' });

const stored = (page: Page, key: string) =>
  page.evaluate((name) => JSON.parse(localStorage.getItem(name)!), key);

const cartOf = (...lines: [string, number][]) => ({
  [CART]: { v: 1, lines: lines.map(([item, qty]) => ({ item, qty })) },
});

/** Opens the cart with these values already in the browser. */
async function openCart(page: Page, values: Record<string, unknown>) {
  await page.goto('/policies/returns');
  await page.evaluate((all) => {
    for (const [key, value] of Object.entries(all)) {
      localStorage.setItem(
        key,
        typeof value === 'string' ? value : JSON.stringify(value)
      );
    }
  }, values);
  await page.goto('/cart');
}

function countQuotes(page: Page) {
  const quotes: { lines: { item: string; qty: number }[] }[] = [];
  page.on('request', (request) => {
    if (request.url().includes('store.cart.quote')) {
      quotes.push(request.postDataJSON());
    }
  });
  return quotes;
}

for (const { name, viewport } of SIZES) {
  test.describe(name, () => {
    test.use({ viewport });

    // covers: AC-3, AC-6, AC-10, AC-12, AC-14, AC-17, AC-19, AC-21, AC-22
    test('a buyer goes from an item to a priced cart', async ({ page }) => {
      await page.goto(`/item/${encodeURIComponent(VICE)}`);
      await page.getByRole('button', { name: 'One more' }).click();
      await page.getByRole('button', { name: 'Add to cart' }).click();
      await expect(status(page)).toHaveText('Added to cart.');
      const { prices } = await stored(page, SEEN);
      expect(Number(prices[VICE])).toBe(85000);

      const requests: string[] = [];
      page.on('request', (request) =>
        requests.push(`${request.method()} ${new URL(request.url()).pathname}`)
      );
      await page.getByRole('link', { name: 'Cart' }).click();
      await expect(box(page, VICE)).toHaveValue('2');
      await expect(totals(page)).toContainText(/Subtotal\s*\S+ 170,000/);
      await expect(totals(page)).toContainText(/Tax\s*\S+ 30,600/);
      await expect(totals(page)).toContainText(
        /Total before delivery\s*\S+ 200,600/
      );
      await expect(checkoutOff(page)).toBeDisabled();
      await expect(totals(page)).toContainText('Choose delivery or pickup.');
      await expect(notices(page)).toHaveCount(0);
      await expectStorePage(page);

      const delivery = page.getByRole('radio', { name: 'Delivery' });
      await delivery.check();
      await expect(totals(page)).toContainText(/Delivery\s*\S+ 5,000/);
      await expect(totals(page)).toContainText(/Tax\s*\S+ 31,500/);
      await expect(totals(page)).toContainText(/Total\s*\S+ 206,500/);
      await expect(checkoutLink(page)).toHaveAttribute('href', '/checkout');
      await expect(delivery).toBeFocused();
      await expectStorePage(page);
      expect(await stored(page, FULFIL)).toEqual({
        v: 1,
        mode: 'delivery',
        point: null,
      });

      const lines = (await page.locator('.cart-lines').boundingBox())!;
      const total = (await totals(page).boundingBox())!;
      if (viewport === PHONE) {
        expect(total.y).toBeGreaterThan(lines.y + lines.height);
      } else {
        expect(total.x).toBeGreaterThan(lines.x + lines.width);
      }

      await page.reload();
      await expect(checkoutLink(page)).toBeVisible();
      await expect(box(page, VICE)).toHaveValue('2');
      const asked = requests.filter((request) => !request.includes('/files/'));
      expect(new Set(asked)).toEqual(
        new Set(['GET /cart', 'POST /api/method/frappe_books.store.cart.quote'])
      );
    });
  });
}

// covers: AC-7, AC-8, AC-9
test('each pickup point has its own stock, and the cart keeps what was asked', async ({
  page,
}) => {
  await openCart(page, cartOf([CLAMP, 7], [VICE, 1]));
  await expect(box(page, CLAMP)).toHaveValue('3');
  const lowered = `Only 3 left, so we lowered your quantity of ${CLAMP} to 3.`;
  await expect(notices(page)).toHaveText([lowered]);
  await expect(count(page)).toHaveText('8');

  await page.getByRole('radio', { name: 'Pickup at Harbour shop' }).check();
  await expect(line(page, CLAMP)).toContainText(
    'Not available at Harbour shop'
  );
  await expect(box(page, CLAMP)).toHaveCount(0);
  await expect(totals(page)).toContainText('left out of your total');
  await expect(totals(page)).toContainText(/Subtotal\s*\S+ 85,000/);

  await page.getByRole('radio', { name: 'Pickup at Town shop' }).check();
  await expect(line(page, CLAMP)).toContainText('Only 3 left at Town shop');
  // Said again by each answer, shown once.
  await expect(notices(page)).toHaveText([lowered]);
  // Touching the box without changing it, or a plus at the limit, saves nothing.
  await box(page, CLAMP).focus();
  await box(page, CLAMP).blur();
  await line(page, CLAMP).getByRole('button', { name: 'One more' }).click();
  expect((await stored(page, CART)).lines[0].qty).toBe(7);

  await line(page, CLAMP).getByRole('button', { name: 'One less' }).click();
  await expect(totals(page)).toContainText(/Subtotal\s*\S+ 129,000/);
  expect((await stored(page, CART)).lines[0].qty).toBe(2);
});

// covers: AC-3, AC-11, AC-14
test('several quick changes ask for one price, and Checkout waits for it', async ({
  page,
}) => {
  await openCart(page, {
    ...cartOf([VICE, 1]),
    [FULFIL]: { v: 1, mode: 'delivery', point: null },
  });
  await expect(checkoutLink(page)).toBeVisible();
  const quotes = countQuotes(page);
  const more = line(page, VICE).getByRole('button', { name: 'One more' });
  await more.click();
  await expect(checkoutLink(page)).toBeHidden();
  await expect(checkoutOff(page)).toBeDisabled();
  await more.click();
  await more.click();
  await expect(count(page)).toHaveText('4');
  await expect(totals(page)).toContainText(/Subtotal\s*\S+ 340,000/);
  await expect(checkoutLink(page)).toBeVisible();
  await expect(more).toBeFocused();
  expect(quotes.map(({ lines }) => lines)).toEqual([[{ item: VICE, qty: 4 }]]);

  for (const [typed, kept] of [
    ['99', '20'],
    ['0', '1'],
    ['2.5', '1'],
    ['', '1'],
    ['6', '6'],
  ]) {
    await box(page, VICE).fill(typed);
    await box(page, VICE).blur();
    await expect(box(page, VICE), typed).toHaveValue(kept);
  }
  await expect(totals(page)).toContainText(/Subtotal\s*\S+ 510,000/);
});

// covers: AC-3, AC-11
test('an answer that comes while the buyer types keeps what they typed', async ({
  page,
}) => {
  await openCart(page, cartOf([VICE, 1], [CLAMP, 1]));
  await expect(box(page, CLAMP)).toHaveValue('1');
  await line(page, CLAMP).getByRole('button', { name: 'One more' }).click();
  await box(page, VICE).fill('5');
  await expect(totals(page)).toContainText(/Subtotal\s*\S+ 129,000/);
  await expect(box(page, VICE)).toBeFocused();
  await expect(box(page, VICE)).toHaveValue('5');
  await box(page, VICE).blur();
  await expect(totals(page)).toContainText(/Subtotal\s*\S+ 469,000/);
});

// covers: AC-3
test('an answer older than the cart is thrown away', async ({ page }) => {
  let held: Route | undefined;
  await page.route(QUOTE, (route) => {
    if (held) return route.continue();
    held = route;
  });
  await openCart(page, cartOf([VICE, 1]));
  await expect(page.getByText('Loading your cart…')).toBeVisible();
  await expect.poll(() => !!held).toBe(true);
  const quotes = countQuotes(page);
  // With no storage event, as for a change in this very page.
  await page.evaluate(
    ([key, value]) => localStorage.setItem(key, value),
    [CART, JSON.stringify(cartOf([VICE, 2])[CART])]
  );
  await held!.continue();
  await expect(box(page, VICE)).toHaveValue('2');
  expect(quotes).toHaveLength(1);
});

// covers: AC-11, AC-13
test('removing lines ends in an empty cart with a way back', async ({
  page,
}) => {
  await openCart(page, cartOf([VICE, 2], [SOLD_OUT, 1]));
  await expect(line(page, SOLD_OUT)).toContainText('Sold out');
  await expect(box(page, SOLD_OUT)).toHaveCount(0);
  await line(page, SOLD_OUT).getByRole('button', { name: 'Remove' }).click();
  await expect(status(page)).toHaveText(`Removed ${SOLD_OUT}.`);
  await expect(page.locator('.cart-line')).toHaveCount(1);
  await expect(totals(page)).not.toContainText('left out');

  const quotes = countQuotes(page);
  await line(page, VICE).getByRole('button', { name: 'Remove' }).click();
  await expect(page.getByText('Your cart is empty.')).toBeVisible();
  await expect(count(page)).toBeHidden();
  await expect(page.getByRole('group')).toHaveCount(0);
  await expect(totals(page)).toHaveCount(0);
  await page.waitForTimeout(600);
  expect(quotes).toEqual([]);
  await expectStorePage(page);
  await page.getByRole('link', { name: 'Back to the store' }).click();
  await expect(page).toHaveURL('/');
});

// covers: AC-13
test('a cart that can not be read is empty and asks nothing', async ({
  page,
}) => {
  const quotes = countQuotes(page);
  for (const damaged of ['{oops', 'null', { v: 2, lines: [] }, { v: 1 }]) {
    await openCart(page, { [CART]: damaged });
    await expect(page.getByText('Your cart is empty.')).toBeVisible();
  }
  expect(quotes).toEqual([]);
});

// covers: AC-5, AC-6, AC-10
test('the buyer is told what changed since', async ({ page }) => {
  await openCart(page, {
    ...cartOf([VICE, 1], ['A & B <b>saw</b>', 2]),
    [SEEN]: { v: 1, prices: { [VICE]: '80000' } },
    [FULFIL]: { v: 1, mode: 'pickup', point: 'closed-point' },
  });
  const changed = /^Price changed from \S+ 80,000 to \S+ 85,000\.$/;
  const said = [
    'A & B <b>saw</b> is no longer available and was removed from your cart.',
    'Your earlier choice is no longer offered. Choose delivery or pickup again.',
    changed,
  ];
  await expect(notices(page)).toHaveText(said);
  await expect(count(page)).toHaveText('1');
  expect((await stored(page, CART)).lines).toEqual([{ item: VICE, qty: 1 }]);
  expect(await stored(page, FULFIL)).toBeNull();
  expect(Object.keys((await stored(page, SEEN)).prices)).toEqual([VICE]);

  // The mark stays for this visit and is gone on the next.
  await page.getByRole('radio', { name: 'Delivery' }).check();
  await expect(checkoutLink(page)).toBeVisible();
  await expect(line(page, VICE)).toContainText('Price changed from');
  await expect(notices(page)).toHaveText(said);
  await page.reload();
  await expect(checkoutLink(page)).toBeVisible();
  await expect(notices(page)).toHaveCount(0);
  await expect(line(page, VICE)).not.toContainText('Price changed from');
});

// covers: AC-3
test('two tabs stay in step', async ({ page, context }) => {
  await openCart(page, cartOf([VICE, 1]));
  const other = await context.newPage();
  await other.goto('/cart');
  await expect(box(other, VICE)).toHaveValue('1');
  await expect(box(page, VICE)).toHaveValue('1');
  await line(other, VICE).getByRole('button', { name: 'One more' }).click();
  await expect(box(page, VICE)).toHaveValue('2');
  await other.getByRole('radio', { name: 'Delivery' }).check();
  await expect(checkoutLink(page)).toBeVisible();
  // Each tab's writes must not set the other asking for ever.
  await expect(checkoutLink(other)).toBeVisible();
  const quotes = [countQuotes(page), countQuotes(other)];
  await page.waitForTimeout(1000);
  expect(quotes).toEqual([[], []]);
});

// covers: AC-3
test('a page the Back button brings back asks again', async ({ page }) => {
  await openCart(page, cartOf([VICE, 1]));
  await expect(box(page, VICE)).toHaveValue('1');
  await page.evaluate(
    ([key, value]) => {
      localStorage.setItem(key, value);
      dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }));
    },
    [CART, JSON.stringify(cartOf([VICE, 3])[CART])]
  );
  await expect(box(page, VICE)).toHaveValue('3');
});

// covers: AC-16
test('when prices do not load the buyer can try again or order on WhatsApp', async ({
  page,
}) => {
  const answers: ((route: Route) => Promise<void>)[] = [
    (route) => route.abort(),
    (route) => route.fulfill({ status: 500, body: '' }),
    (route) => route.fulfill({ status: 417, json: {} }),
    (route) => route.fulfill({ json: {} }),
    (route) => route.fulfill({ body: 'null' }),
  ];
  await page.route(QUOTE, (route) => {
    const answer = answers.shift();
    return answer ? answer(route) : route.continue();
  });
  await openCart(page, cartOf([VICE, 2], [CLAMP, 1]));
  const again = page.getByRole('button', { name: 'Try again' });
  const order = page.getByRole('link', { name: 'Order on WhatsApp' });
  while (answers.length) {
    await expect(status(page)).toHaveText(
      "We couldn't load prices. Check your connection."
    );
    await expect(page.locator('[data-cart-stored] li')).toHaveText([
      `2 × ${VICE}`,
      `1 × ${CLAMP}`,
    ]);
    await expect(totals(page)).toHaveCount(0);
    const text = new URL((await order.getAttribute('href'))!).searchParams;
    expect(text.get('text')).toBe(
      `Hello, I would like to order:\n2 × ${VICE}\n1 × ${CLAMP}`
    );
    await expectStorePage(page);
    const left = answers.length;
    await again.click();
    await expect.poll(() => answers.length).toBe(left - 1);
  }
  await expect(status(page)).toHaveText(/couldn't load/);
  await again.click();
  await expect(box(page, VICE)).toHaveValue('2');
  await expect(status(page)).toBeEmpty();
  await expect(again).toBeHidden();
  await expect(order).toBeHidden();
});

// covers: AC-3, AC-16
test('a quote that takes 10 seconds is given up', async ({ page }) => {
  await page.clock.install();
  let asked = false;
  await page.route(QUOTE, () => {
    asked = true;
  });
  await openCart(page, cartOf([VICE, 1]));
  await expect.poll(() => asked).toBe(true);
  await page.clock.runFor(9_000);
  await expect(page.getByText('Loading your cart…')).toBeVisible();
  await page.clock.runFor(1_500);
  await expect(page.getByRole('button', { name: 'Try again' })).toBeVisible();
  await page.clock.runFor(100);
  await expect(status(page)).toHaveText(/couldn't load prices/);
});

// covers: AC-16
test('too many tries keep the last prices and stop Checkout', async ({
  page,
}) => {
  await openCart(page, {
    ...cartOf([VICE, 1]),
    [FULFIL]: { v: 1, mode: 'delivery', point: null },
  });
  await expect(checkoutLink(page)).toBeVisible();
  await page.route(QUOTE, (route) => route.fulfill({ status: 429, json: {} }));
  await line(page, VICE).getByRole('button', { name: 'One more' }).click();
  await expect(status(page)).toHaveText(
    'Too many tries. Wait a minute and try again.'
  );
  await expect(totals(page)).toContainText(/Subtotal\s*\S+ 85,000/);
  await expect(checkoutLink(page)).toBeHidden();
  await expect(checkoutOff(page)).toBeDisabled();

  await page.unroute(QUOTE);
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(totals(page)).toContainText(/Subtotal\s*\S+ 170,000/);
  await expect(checkoutLink(page)).toBeVisible();
  await expect(status(page)).toBeEmpty();
});

// covers: AC-16
test('a store that closed meanwhile shows its closed page', async ({
  page,
}) => {
  await openCart(page, cartOf([VICE, 1]));
  await expect(box(page, VICE)).toHaveValue('1');
  await page.route('**/cart', (route) =>
    route.fulfill({ contentType: 'text/html', body: '<h1>Closed page</h1>' })
  );
  await page.route(QUOTE, (route) =>
    route.fulfill({ json: { message: { state: 'closed' } } })
  );
  await line(page, VICE).getByRole('button', { name: 'One more' }).click();
  await expect(
    page.getByRole('heading', { name: 'Closed page' })
  ).toBeVisible();
});

// covers: AC-16
test('a browser that blocks storage offers WhatsApp instead', async ({
  page,
}) => {
  const errors: Error[] = [];
  page.on('pageerror', (error) => errors.push(error));
  await openCart(page, cartOf([VICE, 1]));
  await expect(box(page, VICE)).toHaveValue('1');
  const order = page.getByRole('link', { name: 'Order on WhatsApp' });
  await expect(order).toBeHidden();

  // Reading works and writing is refused, as with full storage.
  await page.evaluate(() => {
    Storage.prototype.setItem = () => {
      throw new DOMException('Full', 'QuotaExceededError');
    };
  });
  await line(page, VICE).getByRole('button', { name: 'One more' }).click();
  await expect(status(page)).toHaveText('Your browser blocked the cart.');
  await expect(order).toBeVisible();

  await page.addInitScript(() =>
    Object.defineProperty(window, 'localStorage', {
      get() {
        throw new DOMException('Blocked', 'SecurityError');
      },
    })
  );
  await page.goto('/cart');
  await expect(status(page)).toHaveText('Your browser blocked the cart.');
  const href = new URL((await order.getAttribute('href'))!);
  expect(href.searchParams.get('text')).toBe('Hello, I would like to order.');
  expect(errors).toEqual([]);
});

// covers: AC-16
test('a browser with no storage at all offers WhatsApp instead', async ({
  page,
}) => {
  const errors: Error[] = [];
  page.on('pageerror', (error) => errors.push(error));
  // Some browsers inside other apps answer null and refuse nothing.
  await page.addInitScript(() =>
    Object.defineProperty(window, 'localStorage', { value: null })
  );
  await page.goto('/cart');
  await expect(status(page)).toHaveText('Your browser blocked the cart.');
  await expect(
    page.getByRole('link', { name: 'Order on WhatsApp' })
  ).toBeVisible();

  await page.goto(`/item/${encodeURIComponent(VICE)}`);
  await expect(status(page)).toHaveText('Your browser blocked the cart.');
  expect(errors).toEqual([]);
});

// covers: AC-3
test('signed in staff get a cart too, asked for without their session', async ({
  page,
}) => {
  await signInAsBooksUser(page);
  const shell = page.waitForRequest(
    (request) => new URL(request.url()).pathname === '/cart'
  );
  const quote = page.waitForRequest(QUOTE);
  await openCart(page, cartOf([VICE, 1]));
  await expect(box(page, VICE)).toHaveValue('1');
  // `headers()` leaves cookies out, so only `allHeaders()` can tell.
  expect((await (await shell).allHeaders()).cookie).toContain('sid=');
  expect((await (await quote).allHeaders()).cookie).toBeUndefined();
});

// covers: AC-5, AC-13
test('a cart whose every item is gone says so and is empty', async ({
  page,
}) => {
  await openCart(page, {
    ...cartOf(['Gone plane', 2], ['Gone chisel', 1]),
    [SEEN]: { v: 1, prices: { 'Gone plane': '100' } },
  });
  const said = ['Gone plane', 'Gone chisel'].map(
    (item) => `${item} is no longer available and was removed from your cart.`
  );
  await expect(notices(page)).toHaveText(said);
  await expect(page.getByText('Your cart is empty.')).toBeVisible();
  await expect(count(page)).toBeHidden();
  await expect(totals(page)).toHaveCount(0);
  await expect(page.getByText('Loading your cart…')).toBeHidden();
  expect((await stored(page, CART)).lines).toEqual([]);
  expect((await stored(page, SEEN)).prices).toEqual({});

  await page.reload();
  await expect(page.getByText('Your cart is empty.')).toBeVisible();
  await expect(notices(page)).toHaveCount(0);
});

// covers: AC-3, AC-6, AC-11
test('a buyer changes, chooses and removes with the keyboard alone', async ({
  page,
}) => {
  await openCart(page, cartOf([VICE, 1]));
  const edit = page.getByRole('group', { name: VICE });
  await edit.getByRole('button', { name: 'One less' }).focus();
  await page.keyboard.press('Tab');
  await expect(box(page, VICE)).toBeFocused();
  await page.keyboard.press('Tab');
  await page.keyboard.press('Space');
  await expect(totals(page)).toContainText(/Subtotal\s*\S+ 170,000/);
  await expect(edit.getByRole('button', { name: 'One more' })).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(edit.getByRole('button', { name: 'Remove' })).toBeFocused();

  await page.keyboard.press('Tab');
  const delivery = page.getByRole('radio', { name: 'Delivery' });
  await expect(delivery).toBeFocused();
  await page.keyboard.press('Space');
  await expect(checkoutLink(page)).toBeVisible();
  await expect(delivery).toBeFocused();
  await page.keyboard.press('ArrowDown');
  const town = page.getByRole('radio', { name: 'Pickup at Town shop' });
  await expect(totals(page)).toContainText('Pickup, free');
  await expect(town).toBeChecked();
  await expect(town).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(checkoutLink(page)).toBeFocused();

  await edit.getByRole('button', { name: 'Remove' }).focus();
  await page.keyboard.press('Enter');
  await expect(status(page)).toHaveText(`Removed ${VICE}.`);
  await expect(page.getByRole('heading', { name: 'Your cart' })).toBeFocused();
});

// covers: AC-3, AC-6
test('a pickup choice is kept for the next visit and for checkout', async ({
  page,
}) => {
  await openCart(page, cartOf([VICE, 1]));
  const harbour = page.getByRole('radio', { name: 'Pickup at Harbour shop' });
  await harbour.check();
  await expect(totals(page)).toContainText('Pickup, free');
  expect(await stored(page, FULFIL)).toEqual({
    v: 1,
    mode: 'pickup',
    point: await harbour.getAttribute('data-point'),
  });
  await page.reload();
  await expect(harbour).toBeChecked();
  await expect(checkoutLink(page)).toBeVisible();
  await expect(notices(page)).toHaveCount(0);
});

// covers: AC-3
test('the cart is marked busy until its prices come', async ({ page }) => {
  await openCart(page, cartOf([VICE, 1]));
  await expect(box(page, VICE)).toHaveValue('1');
  const region = page.locator('[data-cart]');
  await expect(region).not.toHaveAttribute('aria-busy');
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route(QUOTE, async (route) => {
    await held;
    await route.continue();
  });
  await line(page, VICE).getByRole('button', { name: 'One more' }).click();
  await expect(region).toHaveAttribute('aria-busy', 'true');
  release();
  await expect(totals(page)).toContainText(/Subtotal\s*\S+ 170,000/);
  await expect(region).not.toHaveAttribute('aria-busy');
});

test.describe('on a phone', () => {
  test.use({ viewport: PHONE });

  // covers: AC-9, AC-21
  test('long names and lines that can not be ordered fit', async ({ page }) => {
    await openCart(
      page,
      cartOf([LONG_NAME, 2], [SOLD_OUT, 1], [NO_PRICE, 1], [CLAMP, 7])
    );
    await expect(box(page, LONG_NAME)).toHaveValue('2');
    await expect(line(page, SOLD_OUT)).toContainText('Sold out');
    await expect(
      line(page, NO_PRICE).getByRole('link', { name: 'Ask for price' })
    ).toHaveAttribute('href', /^https:\/\/wa\.me\/\d+\?text=/);
    await expect(line(page, CLAMP)).toContainText('Only 3 left');
    // 34,500 twice and 22,000 three times: the other two are left out.
    await expect(totals(page)).toContainText(/Subtotal\s*\S+ 135,000/);
    await expect(totals(page)).toContainText('left out of your total');
    await expectStorePage(page);
  });
});

test.describe('without JavaScript', () => {
  test.use({ javaScriptEnabled: false });

  // covers: AC-15, AC-17
  test('the cart link works and the page says what to do', async ({ page }) => {
    await page.goto('/');
    await page.getByRole('link', { name: 'Cart' }).click();
    await expect(page).toHaveURL('/cart');
    // Playwright's text search never looks inside a noscript.
    const told = page.locator('noscript > p');
    await expect(told).toBeVisible();
    await expect(told).toHaveText('Turn on JavaScript to see your cart.');
    await expect(page.getByText('Your cart is empty.')).toBeHidden();
    await expect(
      page.getByRole('link', { name: 'Back to the store' })
    ).toBeVisible();
  });
});
