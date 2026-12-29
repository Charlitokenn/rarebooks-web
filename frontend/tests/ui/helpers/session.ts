import { expect, test, type Cookie, type Page } from '@playwright/test';

/** Signs in once per file and opens Books before each test. */
export function useBooksSession(path = '/books') {
  let cookies: Cookie[];

  test.beforeAll(async ({ browser, baseURL }) => {
    const context = await browser.newContext({ baseURL });
    const response = await context.request.post('/api/method/login', {
      form: {
        usr: process.env.BOOKS_TEST_USER ?? 'Administrator',
        pwd: process.env.BOOKS_TEST_PASSWORD ?? 'admin',
      },
    });
    expect(response.ok()).toBe(true);
    cookies = await context.cookies();
    await context.close();
  });

  test.beforeEach(async ({ page }) => {
    await page.context().addCookies(cookies);
    await page.goto(path);
    await waitForBooks(page);
  });
}

/**
 * Serves /books with a changed boot. Only the screens follow it; the server
 * still answers as the site is set up. The app's service worker hides loads
 * under /books/ from here, so a test that opens one blocks service workers.
 */
export async function withBoot(
  page: Page,
  change: (boot: {
    user: Record<string, string[]>;
    books: Record<string, unknown>;
  }) => void
) {
  await page.route('**/books**', async (route) => {
    if (route.request().resourceType() !== 'document') {
      return route.fallback();
    }

    const response = await route.fetch();
    const html = await response.text();
    const start = html.indexOf('frappe.boot = ') + 'frappe.boot = '.length;
    const end = html.indexOf(';\n', start);
    const boot = JSON.parse(html.slice(start, end));
    change(boot);
    const body = html.slice(0, start) + JSON.stringify(boot) + html.slice(end);
    await route.fulfill({ response, body });
  });
}

/**
 * Serves /books with rights on a DocType taken out of the boot, as for a user whose roles lack them.
 * Only the screens follow the boot; the server still answers with the signed-in user's rights.
 */
export async function withoutBootRights(
  page: Page,
  doctype: string,
  rights: ('read' | 'write')[]
) {
  await withBoot(page, (boot) => {
    for (const right of rights) {
      const key = `can_${right}`;
      boot.user[key] = boot.user[key].filter((name) => name !== doctype);
    }
  });
}

/**
 * Answers the POS setting with this value, and a save of it from then on. Only the
 * screens follow it; the site keeps its own setting. The app's service worker hides
 * loads under /books/ from here, so a test that uses this blocks service workers.
 */
export async function routePOSSetting(page: Page, enabled: boolean) {
  const doctype = 'Books%20Inventory%20Settings';
  let value = enabled ? 1 : 0;
  await page.route(
    (url) => url.pathname === `/api/v2/document/${doctype}/${doctype}`,
    async (route) => {
      const request = route.request();
      if (request.method() === 'PUT') {
        value = Number(request.postDataJSON().enable_point_of_sale);
      }

      const response = await route.fetch({ method: 'GET', postData: '' });
      const json = await response.json();
      json.data.enable_point_of_sale = value;
      await route.fulfill({ response, json });
    }
  );
}

/** Opens Books again with POS on or off, as `routePOSSetting` answers it. */
export async function openWithPOS(page: Page, enabled: boolean) {
  await routePOSSetting(page, enabled);
  await page.goto('/books');
  await waitForBooks(page);
}

export async function waitForBooks(page: Page) {
  await page.locator('header').first().waitFor();
}
