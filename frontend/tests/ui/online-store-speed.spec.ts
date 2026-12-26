import { expect, test, type Page } from '@playwright/test';
import { gzipSync } from 'node:zlib';
import { HELPERS, closeStore } from './helpers/store';
import { bench, benchExecute, site } from './helpers/subscription';

// How much a buyer on a cheap phone downloads before they scroll (spec 0048 AC-4, AC-18).
test.skip(!bench || !site, 'Requires an explicit Frappe test bench and site');

const KB = 1024;
const LIMIT = 300 * KB;
const GROUP = 'Browser Speed Fabrics';
const PAGES = [
  { name: 'home', path: '/', cards: 16 },
  { name: 'a group', path: `/group/${encodeURIComponent(GROUP)}`, cards: 8 },
  { name: 'an item', path: '/item/Speed%20Fabrics%201', cards: 0 },
];

// Lighthouse's phone.
test.use({
  viewport: { width: 412, height: 823 },
  deviceScaleFactor: 1.75,
  isMobile: true,
  hasTouch: true,
});

let photos: { card_bytes: number; copies: number };

test.beforeAll(async ({ request }) => {
  test.setTimeout(180_000);
  const printed = await benchExecute(`${HELPERS}.open_photo_store`);
  photos = JSON.parse(printed.trim().split('\n').at(-1)!);
  // Web workers cache site_config.json, and the store's flag in it, for 60 seconds.
  await expect
    .poll(async () => (await request.get('/')).text(), {
      timeout: 90_000,
      intervals: [1_000, 2_000],
    })
    .toContain(GROUP);
});

test.afterAll(async () => {
  test.setTimeout(120_000);
  await benchExecute(`${HELPERS}.put_photo_store_away`);
  await closeStore();
});

/** Opens `path` on Lighthouse's slow 4G; what it downloaded, as sent, and how much it jumped. */
async function measure(page: Page, path: string) {
  const client = await page.context().newCDPSession(page);
  await client.send('Network.enable');
  await client.send('Network.setCacheDisabled', { cacheDisabled: true });
  // What Lighthouse asks of the browser for its 150 ms and 1.6 Mbps.
  await client.send('Network.emulateNetworkConditions', {
    offline: false,
    latency: 562.5,
    downloadThroughput: (1474.56 * KB) / 8,
    uploadThroughput: (675 * KB) / 8,
  });
  const types = new Map<string, { type: string; url: string }>();
  const pictures = new Map<string, number>();
  client.on('Network.responseReceived', ({ requestId, type, response }) =>
    types.set(requestId, { type, url: response.url })
  );
  client.on('Network.loadingFinished', ({ requestId, encodedDataLength }) => {
    const { type, url } = types.get(requestId) ?? {};
    if (type === 'Image' && url?.startsWith('http')) {
      pictures.set(new URL(url).pathname, encodedDataLength);
    }
  });
  await page.addInitScript(() => {
    const seen = window as unknown as { jump: number };
    seen.jump = 0;
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        seen.jump += (entry as unknown as { value: number }).value;
      }
    }).observe({ type: 'layout-shift', buffered: true });
  });

  const response = await page.goto(path, { waitUntil: 'load' });
  // Pictures further down may start after `load`.
  await page.waitForLoadState('networkidle');
  // `bench serve` may send the page plain; a real server compresses it.
  const html = gzipSync(await response!.body()).length;
  const jump = await page.evaluate('jump');
  return { html, pictures, jump };
}

test('the photos are as hard to make small as real ones', () => {
  expect(photos.copies).toBe(43);
  expect(photos.card_bytes).toBeGreaterThan(5 * KB);
});

for (const { name, path, cards } of PAGES) {
  // covers: AC-4, AC-18
  test(`${name} is light, stays still and asks for no full size picture`, async ({
    page,
  }) => {
    test.setTimeout(60_000);
    const { html, pictures, jump } = await measure(page, path);
    const names = [...pictures.keys()].map((file) => file.split('/').at(-1)!);

    // Without these a page that lost its pictures would pass.
    expect(names.filter((file) => file.startsWith('logo-'))).toHaveLength(1);
    expect(
      names.filter((file) => file.startsWith('small-')).length
    ).toBeGreaterThanOrEqual(cards);
    if (name === 'home') {
      expect(names.filter((file) => file.startsWith('banner-'))).toHaveLength(
        1
      );
    }
    if (name === 'an item') {
      expect(names.filter((file) => file.startsWith('medium-'))).toHaveLength(
        1
      );
    }

    expect(
      names.filter((file) => !/^(logo|small|medium|banner)-/.test(file))
    ).toEqual([]);
    const total = [...pictures.values()].reduce(
      (sum, size) => sum + size,
      html
    );
    test.info().annotations.push({
      type: 'weight',
      description: `${(total / KB).toFixed(0)} KB, ${names.length} pictures`,
    });
    expect(total).toBeLessThanOrEqual(LIMIT);
    expect(jump).toBeLessThanOrEqual(0.1);
  });
}

// covers: AC-11, AC-12
for (const { name, viewport, deviceScaleFactor, width } of [
  {
    name: 'phone',
    viewport: { width: 375, height: 740 },
    deviceScaleFactor: 3,
    width: 720,
  },
  {
    name: 'computer',
    viewport: { width: 1280, height: 900 },
    deviceScaleFactor: 1,
    width: 1440,
  },
]) {
  test.describe(name, () => {
    test.use({ viewport, deviceScaleFactor, isMobile: false });

    test('the banner is the right copy, and the only picture loaded first', async ({
      page,
    }) => {
      await page.goto('/');
      const banner = page.locator('img.banner');
      await expect(banner).toHaveJSProperty('complete', true);
      const file = await banner.evaluate(async (image: HTMLImageElement) => {
        const picture = new Image();
        picture.src = image.currentSrc;
        await picture.decode();
        return picture.naturalWidth;
      });
      expect(file).toBe(width);
      await expect(page.locator('[fetchpriority="high"]')).toHaveCount(1);
      await expect(banner).toHaveAttribute('fetchpriority', 'high');
    });
  });
}
