import {
  expect,
  test,
  type BrowserContext,
  type Page,
  type Route,
} from '@playwright/test';
import {
  HELPERS,
  PHONE,
  closeStore,
  expectStorePage,
  openStore,
} from './helpers/store';
import {
  bench,
  benchExecute,
  expectNoSidewaysScroll,
  site,
} from './helpers/subscription';

// The TikTok and Meta pixels on the store (spec 0046). Both networks are
// answered here, so no test ever reaches a real one.
test.skip(!bench || !site, 'Requires an explicit Frappe test bench and site');

const TIKTOK = 'CABCDEFGHIJ123456789';
const META = '123456789012345';
const RATE = 2600;
const CART = 'books_store_cart_v1';
const FULFIL = 'books_store_fulfil_v1';
const KEY = 'books_store_order_key_v1';
const OFF = 'books_store_no_ads_v1';
const PURCHASE = 'books_store_purchase_v1';
const REVIEW = '**/api/method/frappe_books.store.checkout.review';
const PLACE = '**/api/method/frappe_books.store.checkout.place_order';
// 85,000 with 18% tax, and untracked.
const VICE = 'Workshop bench vice';
// 22,000 with no tax, and 3 in stock.
const CLAMP = 'Workshop clamp';
const NO_PRICE = 'Workshop custom order';
const ITEM = `/item/${encodeURIComponent(VICE)}`;
const NAME = 'Neema Mushi';
const AREA = 'Mikocheni, Ruvu Street';
const HOUR = 60 * 60 * 1000;
const OPENING = 'Opening your order…';

type Network = 'tiktok' | 'meta';
type Told = {
  network: Network;
  name: string;
  data?: Record<string, unknown>;
  id?: string;
  path: string;
  fields: number;
};

// Like the real ones, each network's first file only asks for a second one.
const SECOND: Record<Network, string> = {
  tiktok: 'https://analytics.tiktok.com/i18n/pixel/static/main.abc.js',
  meta: `https://connect.facebook.net/signals/config/${META}?v=2.9`,
};
const FIRST = (network: Network) => `(() => {
  const tag = document.createElement('script');
  tag.async = true;
  tag.src = '${SECOND[network]}';
  document.head.prepend(tag);
})();`;

// What the second file does, as far as the page can tell: it takes over the
// queue the base code left, and reports every call.
const FILES: Record<Network, string> = {
  meta: `(() => {
    const run = (method, ...args) => {
      if (method === 'track') report({ network: 'meta', name: args[0], data: args[1], id: (args[2] || {}).eventID });
      else report({ network: 'meta', name: [method, ...args].join(' ') });
    };
    fbq.queue.splice(0).forEach((args) => run(...args));
    fbq.callMethod = run;
  })();`,
  // It also reports clicks by itself, as the real one does, until consent is revoked.
  tiktok: `(() => {
    let isRefused = false;
    addEventListener('click', () => isRefused || report({ network: 'tiktok', name: 'Click' }));
    const run = (method, ...args) => {
      if (method.endsWith('Consent')) isRefused = method === 'revokeConsent';
      else if (method === 'page') report({ network: 'tiktok', name: 'PageView' });
      else report({ network: 'tiktok', name: args[0], data: args[1], id: (args[2] || {}).event_id });
    };
    ttq.splice(0).forEach((args) => run(...args));
    ttq.methods.forEach((method) => (ttq[method] = (...args) => run(method, ...args)));
  })();`,
};

type Answer = 'works' | 'fails' | 'hangs' | 'throws';

/** Answers for both networks, and remembers what they were asked and told. */
class Networks {
  told: Told[] = [];
  asked: string[] = [];
  answers: Record<Network, Answer> = { tiktok: 'works', meta: 'works' };
  seconds: Record<Network, Answer> = { tiktok: 'works', meta: 'works' };
  /** Files asked for and never answered. */
  held: Route[] = [];

  async listen(context: BrowserContext) {
    await context.exposeBinding('reportAd', ({ page }, told: Told) => {
      this.told.push({ ...told, path: new URL(page.url()).pathname });
    });
    await context.addInitScript(() => {
      const store = window as unknown as {
        report: (told: object) => void;
        reportAd: (told: object) => void;
      };
      store.report = (told) =>
        store.reportAd({
          ...told,
          fields: document.querySelectorAll('[data-field], [data-exists]')
            .length,
        });
    });
    await context.route(/tiktok\.com|facebook\.(net|com)/, (route) =>
      this.answer(route)
    );
  }

  private async answer(route: Route) {
    const url = route.request().url();
    const network = url.includes('tiktok') ? 'tiktok' : 'meta';
    const isSecond = url === SECOND[network];
    if (!isSecond) this.asked.push(url);
    const answer = (isSecond ? this.seconds : this.answers)[network];
    if (answer === 'fails') return route.abort();
    if (answer === 'hangs') return void this.held.push(route);
    await route.fulfill({
      contentType: 'text/javascript',
      body:
        answer === 'works'
          ? isSecond
            ? FILES[network]
            : FIRST(network)
          : `window.fbq = window.ttq = new Proxy(() => {}, { get() { throw new Error('ad'); }, apply() { throw new Error('ad'); } });`,
    });
  }

  all(answer: Answer) {
    this.answers = { tiktok: answer, meta: answer };
  }

  names(network: Network) {
    return this.told
      .filter((each) => each.network === network)
      .map(({ name }) => name)
      .filter((name) => !/^((set|init) |Click$)/.test(name));
  }

  of(name: string) {
    return this.told.filter((each) => each.name === name);
  }
}

let networks: Networks;

const setPixels = (kwargs: Record<string, unknown>) =>
  benchExecute(`${HELPERS}.set_pixels`, { kwargs });

test.beforeAll(async ({ request }) => {
  test.setTimeout(150_000);
  await openStore(request);
  await setPixels({ tiktok: TIKTOK, meta: META, usd_rate: RATE });
});

test.afterAll(async () => {
  await closeStore();
});

test.beforeEach(async ({ context }) => {
  networks = new Networks();
  await networks.listen(context);
});

const status = (page: Page) => page.getByRole('status');
const placeButton = (page: Page) =>
  page.getByRole('button', { name: 'Place order' });
const thankYou = (page: Page) =>
  page.getByRole('heading', { name: 'Thank you' });
const checkoutLink = (page: Page) =>
  page.getByRole('link', { name: 'Checkout' });
const stored = (page: Page, key: string) =>
  page.evaluate((name) => JSON.parse(localStorage.getItem(name)!), key);

/** Both networks were told `amount`, in the shop's currency or in dollars when they don't take it. */
function expectAmount(name: string, amount: number) {
  const told = networks.of(name);
  expect(told).toHaveLength(2);
  for (const { data } of told) {
    expect(data?.currency).toMatch(/^[A-Z]{3}$/);
    const inDollars = Math.round((amount / RATE) * 100) / 100;
    expect(data?.value).toBe(data?.currency === 'USD' ? inDollars : amount);
  }
}

/** Puts these in the browser from a page with no pixel, then opens `path`. */
async function openWith(
  page: Page,
  path: string,
  values: Record<string, unknown>
) {
  await page.goto('/policies/returns');
  await page.evaluate((all) => {
    for (const [key, value] of Object.entries(all)) {
      localStorage.setItem(key, JSON.stringify(value));
    }
  }, values);
  await page.goto(path);
}

const cartOf = (...lines: [string, number][]) => ({
  [CART]: { v: 1, lines: lines.map(([item, qty]) => ({ item, qty })) },
  [FULFIL]: { v: 1, mode: 'delivery', point: null },
});

// A number of its own for each order, since one may have only 3 unpaid ones.
let buyers = 100;

async function openFilled(page: Page, ...lines: [string, number][]) {
  await openWith(page, '/checkout', cartOf(...lines));
  await expect(placeButton(page)).toBeEnabled();
  await fillIn(page);
}

async function fillIn(page: Page) {
  buyers += 1;
  await page.getByLabel('Name', { exact: true }).fill(NAME);
  await page
    .getByLabel('Phone', { exact: true })
    .fill(`+255 713 000 ${buyers}`);
  await page.getByLabel('Area or street').fill(AREA);
  await page.getByRole('radio', { name: 'Pay on delivery' }).check();
}

/** Places the order and says how long the thank you page took to come after the answer. */
async function placeAndTime(page: Page) {
  let answered = 0;
  page.on('response', (response) => {
    if (response.url().includes('place_order')) answered = Date.now();
  });
  const opened = page.waitForRequest(/\/order\/[0-9a-f]{32}$/);
  await placeButton(page).click();
  await opened;
  const waited = Date.now() - answered;
  await expect(thankYou(page)).toBeVisible();
  return waited;
}

async function loseTheAnswer(route: Route) {
  await route.fetch();
  await route.abort();
}

test.describe('on a phone', () => {
  test.use({ viewport: PHONE });

  // covers: AC-6, AC-7, AC-8, AC-9, AC-10
  test('a sale is told from the item page to the order, once to each network', async ({
    page,
  }) => {
    await page.goto(ITEM);
    await page.getByRole('button', { name: 'One more' }).click();
    await page.getByRole('button', { name: 'Add to cart' }).click();
    await expect.poll(() => networks.of('AddToCart')).toHaveLength(2);
    await page.goto('/cart');
    await page.getByRole('radio', { name: 'Delivery' }).check();
    await expect.poll(() => networks.of('PageView')).toHaveLength(4);
    await checkoutLink(page).click();
    await expect(page).toHaveURL('/checkout');
    await expect(placeButton(page)).toBeEnabled();
    const before = networks.asked.length;
    await fillIn(page);
    expect(networks.asked).toHaveLength(before);
    const placed = page.waitForResponse(PLACE);
    await placeButton(page).click();
    const answer = await placed;
    const { message: order } = await answer.json();
    await expect(thankYou(page)).toBeVisible();

    for (const network of ['tiktok', 'meta'] as const) {
      expect(networks.names(network)).toEqual([
        'PageView',
        'ViewContent',
        'AddToCart',
        'PageView',
        'InitiateCheckout',
        'Purchase',
      ]);
    }
    // Two at 85,000 with 18% tax, and 5,000 for delivery with 18% on that too.
    expectAmount('ViewContent', 85000);
    expectAmount('AddToCart', 170000);
    expectAmount('InitiateCheckout', 206500);
    expectAmount('Purchase', 206500);
    const meta = networks.of('Purchase').find((e) => e.network === 'meta')!;
    expect(meta.data).toMatchObject({
      contents: [{ id: VICE, quantity: 2 }],
      content_ids: [VICE],
      content_type: 'product',
      num_items: 2,
    });
    const added = networks.of('AddToCart').map(({ data }) => data?.contents);
    expect(added).toEqual(
      expect.arrayContaining([
        [
          expect.objectContaining({
            content_id: VICE,
            content_name: VICE,
            quantity: 2,
          }),
        ],
      ])
    );

    const told = networks.of('Purchase');
    expect(new Set(told.map(({ id }) => id))).toEqual(new Set([order.ads.id]));
    expect(told.every(({ path }) => path === '/checkout')).toBe(true);
    expect(told.map(({ fields }) => fields)).toEqual([0, 0]);
    const sent = JSON.stringify([networks.told, networks.asked]);
    for (const secret of [
      NAME,
      `713000${buyers}`,
      `713 000 ${buyers}`,
      AREA,
      order.number,
      answer.request().postDataJSON().request_key,
      order.url.split('/').pop(),
    ]) {
      expect(sent).not.toContain(secret);
    }
    expect((await stored(page, CART)).lines).toEqual([]);
    expect(await stored(page, KEY)).toBeNull();
    expect((await stored(page, PURCHASE)).left).toEqual([]);

    await page.goto('/');
    await expect.poll(() => networks.of('PageView')).toHaveLength(6);
    expect(networks.of('Purchase')).toHaveLength(2);
  });

  // covers: AC-13, AC-14
  test('the notice fits, and its link and button fit a thumb', async ({
    page,
  }) => {
    await page.goto('/policies/returns');
    await page
      .getByRole('link', { name: 'This store uses ad pixels.' })
      .click();
    await expect(page).toHaveURL('/policies/privacy');
    await expect(
      page.getByText(
        'This store uses ad pixels from TikTok and Meta (Facebook and Instagram).'
      )
    ).toBeVisible();
    await expect(
      page.getByRole('button', { name: 'Turn off ad tracking' })
    ).toBeVisible();
    await expectStorePage(page);
  });
});

// covers: AC-6, AC-8
test('Meta is started with its own page watching off, and nothing about the person', async ({
  page,
}) => {
  await page.goto('/');
  await expect.poll(() => networks.of('PageView')).toHaveLength(2);
  expect(
    networks.told
      .filter(({ network }) => network === 'meta')
      .map(({ name }) => name)
  ).toEqual([`set autoConfig false ${META}`, `init ${META}`, 'PageView']);
  expect([...networks.asked].sort()).toEqual([
    `https://analytics.tiktok.com/i18n/pixel/events.js?sdkid=${TIKTOK}&lib=ttq`,
    'https://connect.facebook.net/en_US/fbevents.js',
  ]);
});

// covers: AC-7, AC-8
test('an item with no price is viewed without an amount', async ({ page }) => {
  await page.goto(`/item/${encodeURIComponent(NO_PRICE)}`);
  await expect.poll(() => networks.of('ViewContent')).toHaveLength(2);
  for (const { data } of networks.of('ViewContent')) {
    expect(Object.keys(data!)).not.toContain('value');
    expect(Object.keys(data!)).not.toContain('currency');
  }
});

// covers: AC-7
test('only what was really added is told', async ({ page }) => {
  await openWith(
    page,
    `/item/${encodeURIComponent(CLAMP)}`,
    cartOf([CLAMP, 2])
  );
  const add = page.getByRole('button', { name: 'Add to cart' });
  await page.getByLabel('Quantity').fill('3');
  await add.click();
  await expect(status(page)).toHaveText('You have the most you can add.');
  await expect.poll(() => networks.of('AddToCart')).toHaveLength(2);
  expectAmount('AddToCart', 22000);
  await add.click();
  await page.waitForTimeout(300);
  expect(networks.of('AddToCart')).toHaveLength(2);
});

// covers: AC-4
test('a page that must stay private asks for no network', async ({ page }) => {
  await openFilled(page, [VICE, 1]);
  await page.waitForTimeout(2500);
  expect(networks.asked).toEqual([]);
  for (const path of ['/search?q=hammer', '/policies/privacy', '/item/None']) {
    await page.goto(path);
    await expect(page.locator('[data-ads]')).toHaveCount(0);
    await page.waitForTimeout(300);
  }
  expect(networks.asked).toEqual([]);

  await page.goto('/search?q=hammer');
  await page.getByRole('link', { name: 'Kilima Hardware' }).first().click();
  await expect.poll(() => networks.asked.length).toBe(2);
  expect(await page.evaluate(() => document.referrer)).toBe(
    `${new URL(page.url()).origin}/`
  );
});

for (const answer of ['fails', 'hangs', 'throws'] as const) {
  // covers: AC-7, AC-11, AC-16
  test(`a buyer orders all the same when each network ${answer}`, async ({
    page,
  }) => {
    networks.all(answer);
    const errors: Error[] = [];
    page.on('pageerror', (error) => errors.push(error));
    await page.goto(ITEM);
    await page.getByRole('button', { name: 'Add to cart' }).click();
    await expect(status(page)).toHaveText('Added to cart.');
    await page.goto('/cart');
    await page.getByRole('radio', { name: 'Delivery' }).check();
    await expect(checkoutLink(page)).toBeVisible();
    const opened = page.waitForRequest('**/checkout');
    const pressed = Date.now();
    await checkoutLink(page).click();
    await opened;
    expect(Date.now() - pressed).toBeLessThan(900);
    await expect(placeButton(page)).toBeEnabled();
    await fillIn(page);
    const waited = await placeAndTime(page);
    expect(waited).toBeLessThan(answer === 'fails' ? 900 : 2500);
    if (answer === 'hangs') expect(waited).toBeGreaterThan(1500);
    expect((await stored(page, CART)).lines).toEqual([]);
    expect(await stored(page, KEY)).toBeNull();
    expect(errors).toEqual([]);
  });
}

// covers: AC-10, AC-11, AC-12
test('a purchase a slow network missed goes out from the next page, once', async ({
  page,
}) => {
  networks.answers.meta = 'hangs';
  await openFilled(page, [VICE, 1]);
  await placeButton(page).click();
  await expect(page.getByText(OPENING)).toBeVisible();
  await expect(
    page.locator('main input, main textarea, main button')
  ).toHaveCount(0);
  await expect(thankYou(page)).toBeVisible();
  expect(networks.of('Purchase').map(({ network }) => network)).toEqual([
    'tiktok',
  ]);
  expect((await stored(page, PURCHASE)).left).toEqual(['meta']);

  networks.answers.meta = 'works';
  await page.goto('/search');
  await page.goto('/');
  await expect.poll(() => networks.of('Purchase')).toHaveLength(2);
  const [first, second] = networks.of('Purchase');
  expect([second.network, second.id, second.path]).toEqual([
    'meta',
    first.id,
    '/',
  ]);
  await page.reload();
  await expect.poll(() => networks.of('PageView')).toHaveLength(4);
  expect(networks.of('Purchase')).toHaveLength(2);
});

for (const answer of ['fails', 'hangs'] as const) {
  // covers: AC-10, AC-11, AC-12
  test(`a purchase is kept when a network's second file ${answer}`, async ({
    page,
  }) => {
    networks.seconds.tiktok = answer;
    await openFilled(page, [VICE, 1]);
    await placeButton(page).click();
    await expect(thankYou(page)).toBeVisible();
    expect(networks.of('Purchase').map(({ network }) => network)).toEqual([
      'meta',
    ]);
    expect((await stored(page, PURCHASE)).left).toEqual(['tiktok']);

    // Going on by a link: the next page's pixels must not learn the order's address.
    networks.seconds.tiktok = 'works';
    await page.getByRole('link', { name: 'Kilima Hardware' }).first().click();
    await expect(page).toHaveURL('/');
    await expect.poll(() => networks.of('Purchase')).toHaveLength(2);
    expect(networks.of('Purchase')[1].id).toBe(networks.of('Purchase')[0].id);
    expect(await page.evaluate(() => document.referrer)).toBe('');
    expect((await stored(page, PURCHASE)).left).toEqual([]);
  });
}

// covers: AC-10, AC-11
test('a file that comes after the limit takes nothing off the kept purchase', async ({
  page,
}) => {
  networks.all('hangs');
  await openFilled(page, [VICE, 1]);
  // The order page is held back, so the checkout is still there when the file comes.
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route(/\/order\/[0-9a-f]{32}$/, async (route) => {
    await held;
    await route.continue();
  });
  const opened = page.waitForRequest(/\/order\/[0-9a-f]{32}$/);
  await placeButton(page).click();
  await opened;
  await networks.held
    .find((route) => route.request().url().includes('facebook'))!
    .fulfill({ contentType: 'text/javascript', body: FIRST('meta') });
  await page.waitForTimeout(300);
  release();
  await expect(thankYou(page)).toBeVisible();
  expect(networks.of('Purchase')).toEqual([]);
  expect((await stored(page, PURCHASE)).left).toEqual(['tiktok', 'meta']);
});

const keptPurchase = (hoursAgo: number, left: Network[]) => ({
  [PURCHASE]: {
    v: 1,
    id: 'a'.repeat(32),
    at: Date.now() - hoursAgo * HOUR,
    left,
    events: {
      tiktok: { value: 1, currency: 'USD', contents: [] },
      meta: { value: 1, currency: 'USD', contents: [] },
    },
  },
});

// covers: AC-12
test('a kept purchase is dropped after a day', async ({ page }) => {
  await openWith(page, '/', keptPurchase(25, ['tiktok', 'meta']));
  await expect.poll(() => networks.of('PageView')).toHaveLength(2);
  expect(networks.of('Purchase')).toEqual([]);
  expect(await stored(page, PURCHASE)).toBeNull();
});

// covers: AC-12
test('a tab reads the kept purchase again before it sends it', async ({
  page,
  context,
}) => {
  // The first tab still waits for its files while the second one sends.
  networks.all('hangs');
  await openWith(page, '/', keptPurchase(1, ['tiktok', 'meta']));
  await expect.poll(() => networks.held).toHaveLength(2);
  networks.all('works');
  const other = await context.newPage();
  await other.goto('/');
  await expect.poll(() => networks.of('Purchase')).toHaveLength(2);
  for (const route of networks.held) {
    const isTikTok = route.request().url().includes('tiktok');
    await route.fulfill({
      contentType: 'text/javascript',
      body: FIRST(isTikTok ? 'tiktok' : 'meta'),
    });
  }
  await expect.poll(() => networks.of('PageView')).toHaveLength(4);
  await page.waitForTimeout(300);
  expect(networks.of('Purchase')).toHaveLength(2);
});

// covers: AC-10
test('an order whose answer was lost is told once, by the retry or by "See your order"', async ({
  page,
}) => {
  await openFilled(page, [VICE, 1]);
  await page.route(PLACE, loseTheAnswer, { times: 1 });
  await placeButton(page).click();
  await expect(status(page)).toContainText("We couldn't tell");
  await placeButton(page).click();
  await expect(thankYou(page)).toBeVisible();
  expect(networks.of('Purchase')).toHaveLength(2);

  await openFilled(page, [VICE, 1]);
  await page.route(PLACE, loseTheAnswer, { times: 1 });
  await placeButton(page).click();
  await expect(status(page)).toContainText("We couldn't tell");
  await page.reload();
  const see = page.getByRole('button', { name: 'See your order' });
  await expect(see).toBeVisible();
  // Another tab changed the cart, so a review is on its way when the buyer goes on.
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route(REVIEW, async (route) => {
    await held;
    await route.continue().catch(() => {});
  });
  const errors: Error[] = [];
  page.on('pageerror', (error) => errors.push(error));
  await page.evaluate(
    (key) => dispatchEvent(new StorageEvent('storage', { key })),
    CART
  );
  await see.click();
  await expect(page.getByText(OPENING)).toBeVisible();
  release();
  await expect(thankYou(page)).toBeVisible();
  expect(networks.of('Purchase')).toHaveLength(4);
  expect(networks.of('Purchase').every(({ fields }) => !fields)).toBe(true);
  expect(errors).toEqual([]);
});

// covers: AC-10
test('a reload during the wait leads back to the order', async ({ page }) => {
  networks.all('hangs');
  await openFilled(page, [VICE, 1]);
  await placeButton(page).click();
  await expect(page.getByText(OPENING)).toBeVisible();
  await page.reload();
  await page.getByRole('button', { name: 'See your order' }).click();
  await expect(thankYou(page)).toBeVisible();
});

// covers: AC-10
test('a reload after one network was told never tells it again', async ({
  page,
}) => {
  networks.answers.tiktok = 'hangs';
  await openFilled(page, [VICE, 1]);
  await placeButton(page).click();
  await expect.poll(() => networks.of('Purchase')).toHaveLength(1);
  await page.reload();
  await page.getByRole('button', { name: 'See your order' }).click();
  await expect(thankYou(page)).toBeVisible();
  expect(networks.of('Purchase').map(({ network }) => network)).toEqual([
    'meta',
  ]);
  expect((await stored(page, PURCHASE)).left).toEqual(['tiktok']);
});

// covers: AC-6
test('no network is asked before the page has loaded and is idle', async ({
  page,
}) => {
  await page.addInitScript(() => {
    const held = window as unknown as { idle: () => void; state: string };
    window.requestIdleCallback = (run) => {
      held.state = document.readyState;
      held.idle = run as () => void;
      return 1;
    };
  });
  await page.goto(ITEM);
  await page.waitForFunction(() => 'idle' in window);
  await page.waitForTimeout(500);
  expect(networks.asked).toEqual([]);
  expect(await page.evaluate('state')).toBe('complete');
  await page.evaluate('idle()');
  await expect.poll(() => networks.of('ViewContent')).toHaveLength(2);
});

// covers: AC-7, AC-16
test('Checkout works again after the buyer stopped it from opening', async ({
  page,
}) => {
  await openWith(page, '/cart', cartOf([VICE, 1]));
  // What Stop does to the page on its way: the cart stays.
  await page.route('**/checkout', (route) => route.abort('aborted'), {
    times: 1,
  });
  const stopped = page.waitForEvent('requestfailed', (request) =>
    request.url().endsWith('/checkout')
  );
  await checkoutLink(page).click();
  await stopped;
  await checkoutLink(page).click();
  await expect(page).toHaveURL('/checkout');
  expect(networks.of('InitiateCheckout')).toHaveLength(2);
});

// covers: AC-7
test('Back after Checkout leaves a cart that can be checked out again', async ({
  page,
}) => {
  await openWith(page, '/cart', cartOf([VICE, 1]));
  await checkoutLink(page).click();
  await expect(page).toHaveURL('/checkout');
  await page.goBack();
  await checkoutLink(page).click();
  await expect(page).toHaveURL('/checkout');
  await expect.poll(() => networks.of('InitiateCheckout')).toHaveLength(4);
});

// covers: AC-7
test('Checkout in a new tab is told and never held', async ({
  page,
  context,
}) => {
  await openWith(page, '/cart', cartOf([VICE, 1]));
  const opened = context.waitForEvent('page');
  await checkoutLink(page).click({ modifiers: ['ControlOrMeta'] });
  await opened;
  await expect.poll(() => networks.of('InitiateCheckout')).toHaveLength(2);
  await expect(page).toHaveURL('/cart');
});

// covers: AC-5, AC-13
test('turning tracking off stops the other tabs too, and it can be turned on again', async ({
  page,
  context,
}) => {
  const shop = await context.newPage();
  await shop.goto(ITEM);
  await expect.poll(() => networks.of('ViewContent')).toHaveLength(2);
  const more = shop.getByRole('button', { name: 'One more' });
  await more.click();
  await expect.poll(() => networks.of('Click')).toHaveLength(1);

  await openWith(page, '/policies/privacy', keptPurchase(1, ['meta']));
  await page.getByRole('button', { name: 'Turn off ad tracking' }).click();
  await expect(status(page)).toHaveText('Ad tracking is off on this device.');
  expect(await stored(page, OFF)).toEqual({ v: 1, off: true });
  expect(await stored(page, PURCHASE)).toBeNull();
  await shop.getByRole('button', { name: 'Add to cart' }).click();
  await expect(status(shop)).toHaveText('Added to cart.');
  await shop.waitForTimeout(300);
  expect(networks.of('AddToCart')).toEqual([]);
  expect(networks.of('Click')).toHaveLength(1);

  const asked = networks.asked.length;
  await openWith(page, '/checkout', cartOf([VICE, 1]));
  await expect(placeButton(page)).toBeEnabled();
  await fillIn(page);
  expect(await placeAndTime(page)).toBeLessThan(400);
  await page.goto('/');
  await page.waitForTimeout(2300);
  expect(networks.asked).toHaveLength(asked);
  expect(await stored(page, PURCHASE)).toBeNull();

  await page.goto('/policies/privacy');
  await page.getByRole('button', { name: 'Turn on ad tracking' }).click();
  await expect(status(page)).toHaveText('');
  await more.click();
  await expect.poll(() => networks.of('Click')).toHaveLength(2);
  await page.goto('/');
  await expect.poll(() => networks.asked.length).toBeGreaterThan(asked);
});

// Playwright turns the browser's kept pages off, so this is what one sees when Back shows it again: a choice made
// in the meantime, with no `storage` event for it.
const comeBack = (page: Page, isOff: boolean) =>
  page.evaluate(
    ([key, off]) => {
      if (off) localStorage.setItem(key, JSON.stringify({ v: 1, off }));
      else localStorage.removeItem(key);
      dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }));
    },
    [OFF, isOff] as const
  );

// covers: AC-5, AC-7
test('a page that Back shows again follows the choice made since, and sends nothing twice', async ({
  page,
}) => {
  await page.goto(ITEM);
  await expect.poll(() => networks.of('ViewContent')).toHaveLength(2);
  const more = page.getByRole('button', { name: 'One more' });
  await comeBack(page, true);
  await more.click();
  await page.waitForTimeout(300);
  expect(networks.of('Click')).toEqual([]);
  await comeBack(page, false);
  await more.click();
  await expect.poll(() => networks.of('Click')).toHaveLength(1);
  expect(networks.of('PageView')).toHaveLength(2);
  expect(networks.of('ViewContent')).toHaveLength(2);
});

// covers: AC-5, AC-13
test('the switch does what it says, also on a page that Back shows again', async ({
  page,
}) => {
  await page.goto('/policies/privacy');
  const off = { v: 1, off: true };
  const turnOff = page.getByRole('button', { name: 'Turn off ad tracking' });
  await expect(turnOff).toBeVisible();
  // Turned off elsewhere, and this page has not heard of it.
  await page.evaluate(
    ([key, value]) => localStorage.setItem(key, value),
    [OFF, JSON.stringify(off)]
  );
  await turnOff.click();
  expect(await stored(page, OFF)).toEqual(off);
  await comeBack(page, false);
  await expect(turnOff).toBeVisible();
  await comeBack(page, true);
  await expect(
    page.getByRole('button', { name: 'Turn on ad tracking' })
  ).toBeVisible();
});

// covers: AC-5, AC-13
test("the browser's own signal and refused storage keep every pixel away", async ({
  browser,
}) => {
  for (const [script, message] of [
    [
      `Object.defineProperty(navigator, 'globalPrivacyControl', { value: true })`,
      'Your browser asks sites not to track you, so ad tracking is off.',
    ],
    [
      `Object.defineProperty(window, 'localStorage', { get() { throw new DOMException('no', 'SecurityError'); } })`,
      "Your browser doesn't save choices, so ad tracking is off.",
    ],
    [
      `Storage.prototype.setItem = () => { throw new DOMException('full', 'QuotaExceededError'); }`,
      "Your browser doesn't save choices, so ad tracking is off.",
    ],
  ]) {
    const context = await browser.newContext({
      baseURL: process.env.BOOKS_TEST_URL,
    });
    await networks.listen(context);
    await context.addInitScript(script);
    const page = await context.newPage();
    await page.goto('/policies/privacy');
    await expect(page.getByText(message)).toBeVisible();
    await expect(page.getByRole('button', { name: /ad tracking/ })).toHaveCount(
      0
    );
    await page.goto(ITEM);
    await page.waitForTimeout(2300);
    await context.close();
  }
  expect(networks.asked).toEqual([]);
});

// covers: AC-6, AC-10
test('an older browser with no idle moment still tells the purchase', async ({
  page,
}) => {
  await page.addInitScript(() => {
    delete (window as Partial<Window>).requestIdleCallback;
  });
  await openFilled(page, [VICE, 1]);
  await placeButton(page).click();
  await expect(thankYou(page)).toBeVisible();
  expect(networks.of('Purchase')).toHaveLength(2);
  await page.goto('/');
  await expect.poll(() => networks.of('PageView')).toHaveLength(2);
});

// covers: AC-14
test('the footer with the notice fits a small phone', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  await page.goto('/cart');
  await expect(
    page.getByRole('link', { name: 'This store uses ad pixels.' })
  ).toBeVisible();
  await expectNoSidewaysScroll(page);
});
