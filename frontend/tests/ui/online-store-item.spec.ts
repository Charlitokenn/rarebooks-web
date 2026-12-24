import { expect, test, type Page } from '@playwright/test';
import {
  SIZES,
  PHONE,
  closeStore,
  expectStorePage,
  openStore,
} from './helpers/store';
import { bench, site } from './helpers/subscription';

// One item's page and the cart it fills in the buyer's browser (spec 0042).
test.skip(!bench || !site, 'Requires an explicit Frappe test bench and site');

const KEY = 'books_store_cart_v1';
const itemPath = (name: string) => `/item/${encodeURIComponent(name)}`;
const VICE = 'Workshop bench vice';
const CLAMP = 'Workshop clamp';
const NO_PRICE = 'Workshop custom order';
const SOLD_OUT = 'Workshop anvil';

test.beforeAll(async ({ request }) => {
  test.setTimeout(150_000);
  await openStore(request);
});

test.afterAll(closeStore);

const addButton = (page: Page) =>
  page.getByRole('button', { name: 'Add to cart' });
const quantity = (page: Page) =>
  page.getByRole('spinbutton', { name: 'Quantity' });
const message = (page: Page) => page.getByRole('status');
const count = (page: Page) => page.locator('[data-cart-count]');

/** Serves pages with `from` taken out, for a page or browser that lacks it. */
async function serveWithout(page: Page, from: RegExp) {
  await page.route('**/item/**', async (route) => {
    const response = await route.fetch();
    const html = await response.text();
    expect(html).toMatch(from);
    await route.fulfill({ response, body: html.replace(from, '') });
  });
}

/** Makes the browser refuse to open its storage, as with blocked site data. */
const blockStorage = (page: Page) =>
  page.addInitScript(() =>
    Object.defineProperty(window, 'localStorage', {
      get() {
        throw new DOMException('Blocked', 'SecurityError');
      },
    })
  );

const stored = (page: Page) =>
  page.evaluate((key) => localStorage.getItem(key), KEY);

/** Opens `path` with `value` already in the cart key. */
async function openWith(page: Page, path: string, value: unknown) {
  await page.goto(path);
  await page.evaluate(
    ([key, text]) => localStorage.setItem(key, text),
    [KEY, typeof value === 'string' ? value : JSON.stringify(value)]
  );
  await page.reload();
}

for (const { name, viewport } of SIZES) {
  test.describe(name, () => {
    test.use({ viewport });

    // covers: AC-3, AC-16, AC-17, AC-19
    test('item pages fit the screen', async ({ page }) => {
      const requests: string[] = [];
      for (const [item, status] of [
        [VICE, 200],
        [NO_PRICE, 200],
        [SOLD_OUT, 200],
        ['No such item', 404],
      ] as const) {
        expect((await page.goto(itemPath(item)))?.status()).toBe(status);
        await expectStorePage(page);
      }

      await page.goto(itemPath(VICE));
      page.on('request', (request) => requests.push(request.url()));
      await addButton(page).click();
      await expect(message(page)).toHaveText('Added to cart.');
      await expectStorePage(page);
      expect(requests).toEqual([]);

      const picture = (await page.locator('.product .picture').boundingBox())!;
      const heading = (await page
        .getByRole('heading', { level: 1 })
        .boundingBox())!;
      if (viewport === PHONE) {
        // The full width, less the page's 16 px on each side.
        const width = await page.evaluate(
          () => document.documentElement.clientWidth
        );
        expect(picture.width).toBe(width - 32);
        expect(heading.y).toBeGreaterThan(picture.y + picture.height);
      } else {
        expect(heading.x).toBeGreaterThan(picture.x + picture.width);
      }
      const cards = page.locator('.card');
      const [first, second] = await Promise.all(
        [cards.nth(0), cards.nth(1)].map((card) => card.boundingBox())
      );
      expect(second!.y).toBe(first!.y);
    });
  });
}

// covers: AC-6, AC-7, AC-9
test('a buyer adds an item and sees the count on every page', async ({
  page,
}) => {
  await page.goto('/');
  await expect(count(page)).toBeHidden();
  await page.getByRole('link', { name: VICE, exact: true }).click();
  await quantity(page).fill('3');
  await addButton(page).click();
  await expect(message(page)).toHaveText('Added to cart.');
  expect(await stored(page)).toBe(
    JSON.stringify({ v: 1, lines: [{ item: VICE, qty: 3 }] })
  );
  await expect(count(page)).toHaveText('3');
  await page.goBack();
  await expect(count(page)).toHaveText('3');
  await page.goto('/policies/returns');
  await expect(count(page)).toHaveText('3');
});

// covers: AC-6
test('the quantity stays a whole number within the limit', async ({ page }) => {
  await page.goto(itemPath(CLAMP));
  await expect(page.getByText('Only 3 left')).toBeVisible();
  const box = quantity(page);
  for (const [typed, kept] of [
    ['9', '3'],
    ['0', '1'],
    ['-2', '1'],
    ['2.5', '1'],
    ['', '1'],
    ['2', '2'],
  ]) {
    await box.fill(typed);
    await box.blur();
    await expect(box, typed).toHaveValue(kept);
  }
  const more = page.getByRole('button', { name: 'One more' });
  const less = page.getByRole('button', { name: 'One less' });
  for (const kept of ['3', '3']) {
    await more.click();
    await expect(box).toHaveValue(kept);
  }
  for (const kept of ['2', '1', '1']) {
    await less.click();
    await expect(box).toHaveValue(kept);
  }
});

// covers: AC-5, AC-6, AC-7
test('with plenty in stock a buyer can have 20', async ({ page }) => {
  await page.goto(itemPath(VICE));
  await quantity(page).fill('99');
  await addButton(page).click();
  await expect(message(page)).toHaveText('Added to cart.');
  await expect(quantity(page)).toHaveValue('20');

  // The next page must read the most this one may write as a valid line.
  await page.reload();
  await expect(count(page)).toHaveText('20');
  await addButton(page).click();
  await expect(message(page)).toHaveText('You have the most you can add.');
  expect(JSON.parse((await stored(page))!).lines).toEqual([
    { item: VICE, qty: 20 },
  ]);
});

// covers: AC-6, AC-7
test('a buyer adds an item with the keyboard alone', async ({ page }) => {
  await page.goto(itemPath(VICE));
  await page.getByRole('button', { name: 'One less' }).focus();
  await page.keyboard.press('Tab');
  await expect(quantity(page)).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button', { name: 'One more' })).toBeFocused();
  await page.keyboard.press('Space');
  await page.keyboard.press('Tab');
  await expect(addButton(page)).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(message(page)).toHaveText('Added to cart.');
  await expect(count(page)).toHaveText('2');
});

// covers: AC-7, AC-9
test('two open pages share one cart', async ({ page, context }) => {
  await page.goto(itemPath(VICE));
  const other = await context.newPage();
  await other.goto(itemPath(CLAMP));
  await addButton(other).click();
  await expect(message(other)).toHaveText('Added to cart.');
  await addButton(page).click();
  await expect(count(page)).toHaveText('2');
  expect(JSON.parse((await stored(page))!).lines).toEqual([
    { item: CLAMP, qty: 1 },
    { item: VICE, qty: 1 },
  ]);
});

// covers: AC-9
test('a page the Back button brings back counts again', async ({ page }) => {
  await page.goto('/');
  await expect(count(page)).toBeHidden();
  // Playwright's browser keeps no page for Back, so the browser's event is sent by hand.
  await page.evaluate((key) => {
    const lines = [{ item: 'A', qty: 4 }];
    localStorage.setItem(key, JSON.stringify({ v: 1, lines }));
    dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }));
  }, KEY);
  await expect(count(page)).toHaveText('4');
});

// covers: AC-4
test('buyers see the line breaks of the store description', async ({
  page,
}) => {
  await page.goto(itemPath(VICE));
  await expect(page.getByText('Cast iron jaws')).toHaveText(
    /^Cast iron jaws, 100 mm wide\.\nBolts to any bench\.$/,
    { useInnerText: true }
  );
});

// covers: AC-5, AC-7
test('adding stops at the most a buyer can have', async ({ page }) => {
  await page.goto(itemPath(CLAMP));
  await quantity(page).fill('2');
  await addButton(page).click();
  await expect(message(page)).toHaveText('Added to cart.');
  await addButton(page).click();
  await expect(message(page)).toHaveText('You have the most you can add.');
  await expect(count(page)).toHaveText('3');

  // Stock dropped since these 7 were added.
  await openWith(page, itemPath(CLAMP), {
    v: 1,
    lines: [{ item: CLAMP, qty: 7 }],
  });
  await addButton(page).click();
  await expect(message(page)).toHaveText('You have the most you can add.');
  await expect(count(page)).toHaveText('7');
});

// covers: AC-7, AC-9
test('a damaged cart counts what is valid and is cleaned on the next add', async ({
  page,
}) => {
  for (const damaged of [
    '{oops',
    'null',
    '[]',
    { v: 1 },
    { v: 2, lines: [{ item: 'A', qty: 1 }] },
  ]) {
    await openWith(page, itemPath(VICE), damaged);
    await expect(count(page)).toBeHidden();
    await addButton(page).click();
    await expect(count(page)).toHaveText('1');
  }

  const good = { item: 'Kept', qty: 2 };
  const bad = [
    null,
    { item: '', qty: 1 },
    { item: 'A', qty: '3' },
    { item: 'B', qty: 0 },
    { item: 'C', qty: 21 },
    { item: 'D', qty: 1.5 },
  ];
  await openWith(page, itemPath(VICE), { v: 1, lines: [...bad, good] });
  await expect(count(page)).toHaveText('2');
  await addButton(page).click();
  await expect(count(page)).toHaveText('3');
  expect(JSON.parse((await stored(page))!)).toEqual({
    v: 1,
    lines: [good, { item: VICE, qty: 1 }],
  });
});

// covers: AC-7, AC-9
test('a full cart takes no new item but more of one it holds', async ({
  page,
}) => {
  const others = Array.from({ length: 49 }, (_, n) => ({
    item: `Item ${n}`,
    qty: 2,
  }));
  const full = { v: 1, lines: [...others, { item: 'Item 49', qty: 1 }] };
  await openWith(page, itemPath(VICE), full);
  await expect(count(page)).toHaveText('99');
  await addButton(page).click();
  await expect(message(page)).toHaveText('Your cart is full.');
  expect(JSON.parse((await stored(page))!)).toEqual(full);

  await openWith(page, itemPath(VICE), {
    v: 1,
    lines: [...others, { item: VICE, qty: 1 }],
  });
  await addButton(page).click();
  await expect(message(page)).toHaveText('Added to cart.');
  await expect(count(page)).toHaveText('99+');
});

// covers: AC-7
test('a browser that blocks storage offers WhatsApp instead', async ({
  page,
}) => {
  const order = page.getByRole('link', { name: 'Order on WhatsApp' });
  await page.goto(itemPath(VICE));
  await expect(order).toBeHidden();

  // Reading works and writing is refused, as with full storage.
  await page.evaluate(() => {
    Storage.prototype.setItem = () => {
      throw new DOMException('Full', 'QuotaExceededError');
    };
  });
  await addButton(page).click();
  await expect(message(page)).toHaveText('Your browser blocked the cart.');
  await expect(order).toBeVisible();

  await blockStorage(page);
  await page.goto(itemPath(VICE));
  await expect(message(page)).toHaveText('Your browser blocked the cart.');
  await expect(order).toHaveAttribute('href', /^https:\/\/wa\.me\/\d+\?text=/);
  await page.goto('/');
  await expect(count(page)).toBeHidden();
});

// covers: AC-7
test('blocked storage with nothing to order leaves the page working', async ({
  page,
}) => {
  const errors: Error[] = [];
  page.on('pageerror', (error) => errors.push(error));
  await blockStorage(page);

  // An item that can't be added has no cart to speak of.
  await page.goto(itemPath(SOLD_OUT));
  await expect(page.getByText('Sold out', { exact: true })).toBeVisible();
  await expect(message(page)).toBeEmpty();

  // As a shop with no WhatsApp number: the sentence alone.
  await serveWithout(page, /<p data-order-link hidden>.*?<\/p>/s);
  await page.goto(itemPath(VICE));
  await expect(message(page)).toHaveText('Your browser blocked the cart.');
  expect(errors).toEqual([]);
});

// covers: AC-13
test('Share uses the browser, or copies the link', async ({ page }) => {
  const share = page.getByRole('button', { name: 'Share' });
  /** Gives the page these abilities in place of the browser's own. */
  const open = async (path: string, abilities: string[]) => {
    await page.addInitScript((has) => {
      const calls: unknown[] = [];
      const record = (value: unknown) => {
        calls.push(value);
        return Promise.resolve();
      };
      Object.assign(window, { calls });
      Object.defineProperties(navigator, {
        share: {
          configurable: true,
          value: has.includes('share')
            ? (data: unknown) =>
                record(data).then(() => Promise.reject(new Error('Cancelled')))
            : undefined,
        },
        clipboard: {
          configurable: true,
          value: has.includes('copy') ? { writeText: record } : undefined,
        },
      });
    }, abilities);
    await page.goto(path);
  };
  const calls = () =>
    page.evaluate(() => (window as unknown as { calls: unknown[] }).calls);
  const errors: Error[] = [];
  page.on('pageerror', (error) => errors.push(error));

  await open(itemPath(VICE), ['share', 'copy']);
  await share.click();
  expect(await calls()).toEqual([{ title: VICE, url: page.url() }]);
  await expect(message(page)).toBeEmpty();

  // An item that can't be added is shared all the same.
  await open(itemPath(SOLD_OUT), ['copy']);
  await expect(addButton(page)).toHaveCount(0);
  await share.click();
  await expect(message(page)).toHaveText('Link copied.');
  expect(await calls()).toEqual([page.url()]);

  await open(itemPath(VICE), []);
  await expect(share).toBeHidden();
  expect(errors).toEqual([]);
});

// covers: AC-13
test('Share says nothing when the browser refuses to copy', async ({
  page,
}) => {
  const errors: Error[] = [];
  page.on('pageerror', (error) => errors.push(error));
  await page.addInitScript(() => {
    const refuse = () => {
      Object.assign(window, { asked: true });
      return Promise.reject(new DOMException('No', 'NotAllowedError'));
    };
    Object.defineProperties(navigator, {
      share: { value: undefined },
      clipboard: { value: { writeText: refuse } },
    });
  });
  await page.goto(itemPath(VICE));
  await page.getByRole('button', { name: 'Share' }).click();
  await page.waitForFunction(() => 'asked' in window);
  // Longer than the script waits before it speaks.
  await page.waitForTimeout(150);
  await expect(message(page)).toBeEmpty();
  expect(errors).toEqual([]);
});

test.describe('without JavaScript', () => {
  test.use({ javaScriptEnabled: false });

  // covers: AC-8, AC-9
  test('a buyer orders on WhatsApp', async ({ page }) => {
    await page.goto(itemPath(VICE));
    await expect(
      page.getByRole('link', { name: 'Order on WhatsApp' })
    ).toHaveCount(1);
    await expect(addButton(page)).toHaveCount(0);
    await expect(quantity(page)).toHaveCount(0);
    await expect(page.getByRole('button', { name: 'Share' })).toHaveCount(0);
    await expect(count(page)).toBeHidden();
  });
});
