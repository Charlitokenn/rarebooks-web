import { expect, test, type Page, type Request } from '@playwright/test';
import { gunzipSync } from 'node:zlib';
import { waitForBooks } from './helpers/session';
import { bench, benchExecute, setPhase, site } from './helpers/subscription';

// Spec 0027: usage analytics in /books, against a caught PostHog (no real PostHog in CI).
test.skip(!bench || !site, 'Requires an explicit Frappe test bench and site');
// posthog-js drops events from a user agent that looks like a bot, as HeadlessChrome does.
test.use({
  userAgent:
    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36',
});
// Web workers cache site_config.json for up to 60 seconds, which a config switch waits out.
test.describe.configure({ mode: 'serial', timeout: 150_000 });

const ANALYTICS_USER = {
  usr: 'books-analytics@books.test',
  pwd: 'Books-Analytics-Test-1',
};
const POSTHOG = /posthog\.com/;
const run = Date.now();

type CapturedEvent = { event: string; properties: Record<string, unknown> };

/** The events of one PostHog request, as posthog-js sends them (JSON, gzipped or not). */
function readEvents(request: Request): CapturedEvent[] {
  const buffer = request.postDataBuffer();
  if (!buffer) {
    return [];
  }
  const isGzip = buffer[0] === 0x1f && buffer[1] === 0x8b;
  const body = JSON.parse((isGzip ? gunzipSync(buffer) : buffer).toString());
  return Array.isArray(body) ? body : (body.batch ?? [body]);
}

/**
 * Catches every PostHog request: events are recorded and answered, scripts posthog-js
 * fetches are answered empty, and `blocked` refuses them all, as an ad blocker would.
 */
async function catchPostHog(page: Page, { blocked = false } = {}) {
  const events: CapturedEvent[] = [];
  const requests: string[] = [];
  // posthog-js drops events from an automated browser, so the test browser hides it.
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'webdriver', { get: () => false });
    // Its client hints still name HeadlessChrome.
    Object.defineProperty(navigator, 'userAgentData', { get: () => undefined });
  });
  await page.route(POSTHOG, async (route) => {
    const request = route.request();
    requests.push(request.url());
    if (blocked) {
      return route.abort();
    }
    if (request.method() !== 'POST') {
      return route.fulfill({ contentType: 'text/javascript', body: '' });
    }
    events.push(...readEvents(request));
    return route.fulfill({ json: { status: 1 } });
  });
  return { events, requests };
}

async function signIn(page: Page) {
  await page.context().clearCookies();
  const response = await page.request.post('/api/method/login', {
    form: ANALYTICS_USER,
  });
  expect(response.ok()).toBe(true);
}

async function openBooks(page: Page, path = '/books') {
  await page.goto(path);
  await waitForBooks(page);
}

const named = (events: CapturedEvent[], name: string) =>
  events.filter(({ event }) => event === name);

test.beforeAll(async () => {
  await benchExecute('frappe_books.tests.subscription.make_user', {
    args: [ANALYTICS_USER.usr, 'Books Manager', ANALYTICS_USER.pwd],
  });
});

test.afterAll(async () => {
  await benchExecute('frappe_books.tests.analytics.turn_analytics_off');
  await benchExecute('frappe_books.tests.subscription.unlock_self_hosted_site');
});

test.describe('on a hosted site', () => {
  test.beforeAll(async ({ browser, baseURL }) => {
    // Keys first: setPhase waits until the web workers read the new site config.
    await benchExecute('frappe_books.tests.analytics.turn_analytics_on');
    const page = await browser.newPage({ baseURL });
    await signIn(page);
    await setPhase(page, 'trial');
    await page.close();
  });

  test('a finished import sends its counts and no row names', async ({
    page,
  }) => {
    // covers: AC-7
    const { events } = await catchPostHog(page);
    await signIn(page);
    await openBooks(page, '/books/import-wizard');
    const existing = `Analytics Existing ${run}`;
    const created = await page.request.post('/api/v2/document/Books Party', {
      data: { name: existing, role: 'Customer', default_account: 'Debtors' },
      headers: {
        'X-Frappe-CSRF-Token': await page.evaluate(() => window.csrf_token!),
      },
    });
    expect(created.ok()).toBe(true);

    await page.getByRole('combobox').first().click();
    await page.getByRole('option', { name: 'Party', exact: true }).click();
    const chooser = page.waitForEvent('filechooser');
    await page
      .getByRole('button', { name: 'Select file', exact: true })
      .click();
    // The third row reuses a party name, so Frappe refuses that row alone.
    await (
      await chooser
    ).setFiles({
      name: 'import.csv',
      mimeType: 'text/csv',
      buffer: Buffer.from(
        `Name,Role,Default Account\nAnalytics Ann ${run},Customer,Debtors\nAnalytics Bob ${run},Supplier,Creditors\n${existing},Customer,Debtors\n`
      ),
    });
    await page
      .getByRole('button', { name: 'Import data', exact: true })
      .click();
    await expect(
      page.getByRole('dialog', { name: 'Import complete' })
    ).toContainText('1 entry failed');

    await expect
      .poll(() => named(events, 'import_finished').length, { timeout: 20_000 })
      .toBe(1);
    expect(named(events, 'import_finished')[0].properties).toMatchObject({
      schema_name: 'Party',
      row_count: 3,
      failed_count: 1,
    });
    expect(JSON.stringify(events)).not.toContain('Analytics Ann');
    expect(JSON.stringify(events)).not.toContain(existing);
  });

  test('opening a print view sends print_opened with its schema only', async ({
    page,
  }) => {
    // covers: AC-5, AC-6, AC-7
    const { events } = await catchPostHog(page);
    await signIn(page);
    await openBooks(page);
    const party = `Analytics Print ${run}`;
    const invoice = await page.evaluate(async (party) => {
      const post = (doctype: string, body: Record<string, unknown>) =>
        fetch(`/api/v2/document/${doctype}`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-Frappe-CSRF-Token': window.csrf_token!,
          },
          body: JSON.stringify(body),
        }).then((response) => response.json());
      await post('Books Party', {
        name: party,
        role: 'Customer',
        default_account: 'Debtors',
      });
      const item = await post('Books Item', {
        name: `${party} Item`,
        rate: 50,
      });
      const sale = await post('Books Sales Invoice', {
        party,
        make_auto_payment: 0,
        make_auto_stock_transfer: 0,
        items: [{ item: item.data.name, quantity: 1 }],
      });
      return sale.data.name as string;
    }, party);

    await page.evaluate(
      (path) =>
        (
          document.querySelector('#app') as any
        ).__vue_app__.config.globalProperties.$router.push(path),
      `/print/SalesInvoice/${encodeURIComponent(invoice)}`
    );

    await expect
      .poll(() => named(events, 'print_opened').length, { timeout: 20_000 })
      .toBeGreaterThan(0);
    expect(named(events, 'print_opened')[0].properties).toMatchObject({
      schema_name: 'SalesInvoice',
    });
    const printView = named(events, '$pageview').find(
      ({ properties }) =>
        properties.route_template === '/print/:schemaName/:name'
    );
    expect(printView?.properties.$current_url).toMatch(
      /\/books\/print\/:schemaName\/:name$/
    );
    expect(JSON.stringify(events)).not.toContain(invoice);
    expect(JSON.stringify(events)).not.toContain(party);
  });

  test('with PostHog blocked, /books works and shows the user nothing', async ({
    page,
  }) => {
    // covers: AC-11
    const warnings: string[] = [];
    page.on('console', (message) => {
      if (message.type() === 'warning') warnings.push(message.text());
    });
    const { requests } = await catchPostHog(page, { blocked: true });
    await signIn(page);
    await openBooks(page, '/books/list/Party');

    await page
      .getByRole('button', { name: 'New', exact: true })
      .first()
      .click();
    await waitForBooks(page);
    await page.waitForTimeout(3000);

    expect(requests.length).toBeGreaterThan(0);
    await expect(page.locator('[data-sonner-toast]')).toHaveCount(0);
    expect(warnings.length).toBeLessThanOrEqual(1);
  });

  test('a shop that turned analytics off loads no PostHog', async ({
    page,
  }) => {
    // covers: AC-10
    const { requests } = await catchPostHog(page);
    await signIn(page);
    await openBooks(page);
    const saved = await page.evaluate(async () => {
      const response = await fetch(
        '/api/v2/document/Books System Settings/Books System Settings',
        {
          method: 'PUT',
          headers: {
            'Content-Type': 'application/json',
            'X-Frappe-CSRF-Token': window.csrf_token!,
          },
          body: JSON.stringify({ share_usage_analytics: 0 }),
        }
      );
      return response.status;
    });
    expect(saved).toBe(200);
    requests.length = 0;

    try {
      await openBooks(page);
      expect(
        await page.evaluate(() => window.frappe.boot?.books?.analytics ?? null)
      ).toBeNull();
      await page.waitForTimeout(2000);
      expect(requests).toEqual([]);
    } finally {
      await benchExecute('frappe_books.tests.analytics.turn_analytics_on');
    }
  });
});

test('a self hosted site never loads PostHog, even with the keys set', async ({
  page,
}) => {
  // covers: AC-1, AC-3, AC-19
  await benchExecute('frappe_books.tests.analytics.turn_analytics_on');
  await benchExecute('frappe_books.tests.subscription.unlock_self_hosted_site');
  const { requests } = await catchPostHog(page);
  await signIn(page);

  // Web workers cache site_config.json for up to 60 seconds.
  await expect
    .poll(
      async () => {
        await openBooks(page);
        return page.evaluate(
          () => window.frappe.boot?.books?.analytics ?? null
        );
      },
      { timeout: 90_000, intervals: [2_000, 5_000] }
    )
    .toBeNull();
  requests.length = 0;
  await openBooks(page);
  await page.waitForTimeout(2000);
  expect(requests).toEqual([]);
});
