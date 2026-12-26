import { expect, type APIRequestContext, type Page } from '@playwright/test';
import { benchExecute, expectNoSidewaysScroll } from './subscription';

// The online store's public pages, opened and put away by the server's test helpers.
export const HELPERS = 'frappe_books.tests.online_store';
export const GROUP = 'Browser Store Tools';
export const PHONE = { width: 375, height: 740 };
export const SIZES = [
  { name: 'phone', viewport: PHONE },
  { name: 'desktop', viewport: { width: 1280, height: 900 } },
];

export async function openStore(request: APIRequestContext) {
  await benchExecute(`${HELPERS}.open_store`);
  // Web workers cache site_config.json, and the store's flag in it, for 60 seconds.
  await expect
    .poll(async () => (await request.get('/')).text(), {
      timeout: 90_000,
      intervals: [1_000, 2_000],
    })
    .toContain(GROUP);
}

export async function closeStore() {
  await benchExecute(`${HELPERS}.put_store_away`);
}

/**
 * The page fits the screen, its targets fit a thumb, and it carries the one
 * inline cart script (spec 0042 AC-17) and none of Frappe's own files.
 */
export async function expectStorePage(page: Page, { scripts = 1 } = {}) {
  await expectNoSidewaysScroll(page);
  await expectTouchTargets(page);
  // The page's facts for search engines are data, not a script that runs (spec 0047).
  await expect(
    page.locator('script:not([type="application/ld+json"])')
  ).toHaveCount(scripts);
  await expect(page.locator('script[src]')).toHaveCount(0);
  expect(await page.content()).not.toContain('/assets/');
}

/** The whole card is the target of an item's name link, so the card is measured instead. */
async function expectTouchTargets(page: Page) {
  const small = await page
    .locator('a:not(.item), button, input:not([type="hidden"]), .card')
    .evaluateAll((elements) =>
      elements
        .filter((element) => !element.closest('[hidden]'))
        .map((element) => ({
          text: element.textContent?.trim().slice(0, 40),
          width: element.getBoundingClientRect().width,
          height: element.getBoundingClientRect().height,
        }))
        .filter(({ width, height }) => width < 44 || height < 44)
    );
  expect(small).toEqual([]);
}
