import { expect, test, type Page } from '@playwright/test';
import {
  bench,
  benchExecute,
  expectNoSidewaysScroll,
  site,
} from './helpers/subscription';

// The pages a buyer sees at the root address, drawn by the server for guests (spec 0041).
test.skip(!bench || !site, 'Requires an explicit Frappe test bench and site');

const HELPERS = 'frappe_books.tests.online_store';
const GROUP = 'Browser Store Tools';
const GROUP_PATH = `/group/${encodeURIComponent(GROUP)}`;
const PHONE = { width: 375, height: 740 };
const SIZES = [
  { name: 'phone', viewport: PHONE },
  { name: 'desktop', viewport: { width: 1280, height: 900 } },
];

test.beforeAll(async ({ request }) => {
  test.setTimeout(150_000);
  await benchExecute(`${HELPERS}.open_store`);
  // Web workers cache site_config.json, and the store's flag in it, for 60 seconds.
  await expect
    .poll(async () => (await request.get('/')).text(), {
      timeout: 90_000,
      intervals: [1_000, 2_000],
    })
    .toContain(GROUP);
});

test.afterAll(async () => {
  await benchExecute(`${HELPERS}.put_store_away`);
});

/** The whole card is the target of an item's name link, so the card is measured instead. */
async function expectTouchTargets(page: Page) {
  const small = await page
    .locator('a:not(.item), button, input:not([type="hidden"]), .card')
    .evaluateAll((elements) =>
      elements
        .map((element) => ({
          text: element.textContent?.trim().slice(0, 40),
          width: element.getBoundingClientRect().width,
          height: element.getBoundingClientRect().height,
        }))
        .filter(({ width, height }) => width < 44 || height < 44)
    );
  expect(small).toEqual([]);
}

/** No script and none of Frappe's own files, so the page stays light on a slow phone. */
async function expectPlainPage(page: Page) {
  const html = await page.content();
  expect(html).not.toMatch(/<script/i);
  expect(html).not.toContain('/assets/');
}

for (const { name, viewport } of SIZES) {
  test.describe(name, () => {
    test.use({ viewport });

    // covers: AC-6, AC-19, AC-22
    test('home, group and search fit the screen', async ({ page }) => {
      const home = await page.goto('/');
      expect(home?.status()).toBe(200);
      await expect(
        page.getByRole('heading', { level: 1, name: 'Kilima Hardware' })
      ).toBeVisible();
      await expect(page.getByRole('heading', { name: GROUP })).toBeVisible();

      for (const path of ['/', GROUP_PATH, '/search?q=browser']) {
        await page.goto(path);
        await expect(page.locator('.card').first()).toBeVisible();
        await expectNoSidewaysScroll(page);
        await expectTouchTargets(page);
        await expectPlainPage(page);
      }
    });
  });
}

// covers: AC-22
test('a phone shows two cards in each row', async ({ page }) => {
  await page.setViewportSize(PHONE);
  await page.goto(GROUP_PATH);
  const tops = await page
    .locator('.card')
    .evaluateAll((cards) =>
      cards.map((card) => Math.round(card.getBoundingClientRect().top))
    );
  expect(tops[1]).toBe(tops[0]);
  expect(tops[2]).toBeGreaterThan(tops[0]);
});

// covers: AC-7, AC-14, AC-22
test('on a phone the whole card opens the item and WhatsApp keeps its name', async ({
  page,
}) => {
  await page.setViewportSize(PHONE);
  await page.goto(GROUP_PATH);
  await expect(
    page.getByRole('banner').getByRole('link', { name: 'WhatsApp' })
  ).toBeVisible();

  /** The link a tap at the middle of the element lands on. */
  const tapped = (selector: string) =>
    page
      .locator(selector)
      .first()
      .evaluate((element) => {
        element.scrollIntoView({ block: 'center' });
        const { left, top, width, height } = element.getBoundingClientRect();
        const target = document.elementFromPoint(
          left + width / 2,
          top + height / 2
        );
        return target?.closest('a')?.className;
      });
  expect(await tapped('.picture')).toBe('item');
  expect(await tapped('.ask')).toBe('ask');
});

// covers: AC-8, AC-11, AC-12
test('a buyer pages through a group and searches it', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('link', { name: `See all in ${GROUP}` }).click();
  await expect(page.locator('.card')).toHaveCount(24);
  await page.getByRole('link', { name: 'Next', exact: true }).click();
  await expect(page.locator('.card')).toHaveCount(4);
  await page.getByRole('link', { name: 'Previous', exact: true }).click();
  await expect(page.locator('.card')).toHaveCount(24);

  await page.getByRole('searchbox').fill('cold chisel');
  await page.keyboard.press('Enter');
  await expect(page.locator('.card')).toHaveCount(1);
  await expect(
    page.getByRole('link', { name: /Ask for price/ })
  ).toHaveAttribute('href', /^https:\/\/wa\.me\/\d+\?text=/);
});

// covers: AC-4, AC-22
test('a store switched off shows its closed page', async ({ page }) => {
  await benchExecute(`${HELPERS}.close_store`);
  try {
    for (const { viewport } of SIZES) {
      await page.setViewportSize(viewport);
      await page.goto('/');
      await expect(
        page.getByText('This store is closed right now.')
      ).toBeVisible();
      await expect(page.locator('.card')).toHaveCount(0);
      await expectNoSidewaysScroll(page);
      await expectTouchTargets(page);
      await expectPlainPage(page);
    }
  } finally {
    await benchExecute(`${HELPERS}.open_store`);
  }
});
