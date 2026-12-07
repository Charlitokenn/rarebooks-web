import {
  expect,
  request as playwrightRequest,
  test,
  type APIRequestContext,
  type Browser,
  type Page,
} from '@playwright/test';
import { writeFileSync } from 'node:fs';
import { waitForBooks } from './helpers/session';
import { bench, benchExecute, site } from './helpers/subscription';
import {
  RECORD_MISSES,
  WHERE_FILE,
  WalkRecord,
  buildMatcher,
  loadAllowlist,
} from './helpers/translationWalk';

// The Swahili walk (spec 0033 AC-10, AC-13, AC-14, AC-17): each role opens every
// screen it can reach in Kiswahili, on desktop and on a phone, and the walk fails
// on any English chrome text or any `t` string with no translation. It seeds its
// records with `bench execute`, so it needs BOOKS_FILTER_TEST_BENCH and
// BOOKS_FILTER_TEST_SITE, and needs a built site (`yarn build`, compiled .mo).

const ADMIN = {
  usr: process.env.BOOKS_TEST_USER ?? 'Administrator',
  pwd: process.env.BOOKS_TEST_PASSWORD ?? 'admin',
};
const ROLES = {
  Manager: { usr: 'walk-manager@example.com', role: 'Books Manager' },
  User: { usr: 'walk-user@example.com', role: 'Books User' },
  Cashier: { usr: 'walk-cashier@example.com', role: 'Books Cashier' },
} as const;
const PASSWORD = 'Swahili-Walk-Test-1';
// Seeded by frappe_books.tests.translation_walk.
const SEEDED_ITEM = 'ZZT Walk Item';
const ACCOUNTING_SETTINGS =
  /\/api\/v2\/document\/Books%20Accounting%20Settings\/Books%20Accounting%20Settings/;
const VIEWPORTS = {
  desktop: { width: 1440, height: 1000 },
  phone: { width: 390, height: 844 },
} as const;

type Role = keyof typeof ROLES;

let admin: APIRequestContext;
let seeded: { invoice: string; pos: string };
const matcher = buildMatcher();
const where = new Map<string, Set<string>>();
let walked = 0;
const WALKS = Object.keys(ROLES).length * Object.keys(VIEWPORTS).length;

test.skip(!bench || !site, 'The walk seeds its records with bench execute.');

test.describe.configure({ timeout: 30 * 60 * 1000 });
// A click that finds nothing fails fast instead of waiting out the long walk.
test.use({ actionTimeout: 10_000, navigationTimeout: 30_000 });

test.beforeAll(async ({ baseURL }) => {
  admin = await playwrightRequest.newContext({ baseURL });
  expect((await admin.post('/api/method/login', { form: ADMIN })).ok()).toBe(
    true
  );
  for (const { usr, role } of Object.values(ROLES)) {
    await ensureUser(usr, role);
  }
  const output = await benchExecute(
    'frappe_books.tests.translation_walk.seed_walk_records'
  );
  seeded = JSON.parse(output.trim().split('\n').pop()!);
});

test.afterAll(async () => {
  for (const { usr } of Object.values(ROLES)) {
    await admin.put(`/api/resource/User/${encodeURIComponent(usr)}`, {
      data: { language: 'en' },
    });
  }
  await admin.dispose();
  // Only a full walk knows every route a string shows on (the sheet's `where`).
  if (walked < WALKS) return;
  const sorted = Object.fromEntries(
    [...where.entries()]
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([source, routes]) => [source, [...routes].sort()])
  );
  writeFileSync(WHERE_FILE, JSON.stringify(sorted, null, 2) + '\n');
});

async function ensureUser(usr: string, role: string) {
  const path = `/api/resource/User/${encodeURIComponent(usr)}`;
  const data = {
    language: 'sw',
    new_password: PASSWORD,
    roles: [{ role }],
  };
  const existing = await admin.get(path);
  const response = existing.ok()
    ? await admin.put(path, { data })
    : await admin.post('/api/resource/User', {
        data: {
          ...data,
          email: usr,
          first_name: `Walk ${role}`,
          send_welcome_email: 0,
        },
      });
  expect(response.ok(), await response.text()).toBe(true);
}

async function signIn(
  browser: Browser,
  baseURL: string | undefined,
  role: Role,
  viewport: { width: number; height: number }
) {
  const context = await browser.newContext({ baseURL, viewport });
  const response = await context.request.post('/api/method/login', {
    form: { usr: ROLES[role].usr, pwd: PASSWORD },
  });
  expect(response.ok()).toBe(true);
  await context.addInitScript(RECORD_MISSES);
  return context;
}

async function settle(page: Page) {
  await waitForBooks(page);
  // Some screens poll (the POS, realtime), so idle is waited for briefly only.
  await page.waitForLoadState('networkidle', { timeout: 5000 }).catch(() => {});
  await page.waitForTimeout(300);
}

/** The user's own word for an English label, so the walk clicks it in any language. */
const word = (page: Page, text: string, context?: string) =>
  page.evaluate(
    ({ text, context }) => window.__?.(text, null, context) ?? text,
    { text, context }
  );

/** Documents with a print view (AC-13). */
const PRINTABLE =
  /\/edit\/(SalesInvoice|PurchaseInvoice|SalesQuote|Payment|JournalEntry|Shipment|PurchaseReceipt|StockMovement)\//;

/** Every route the role's sidebar offers, read on a desktop width. */
async function sidebarRoutes(page: Page): Promise<string[]> {
  const links = page.locator(
    'nav[data-slot="sidebar"] [data-slot="sidebar-item"] a[href^="/books"]'
  );
  const hrefs = async () =>
    await links.evaluateAll((as) =>
      as.map((a) => a.getAttribute('href') ?? '')
    );
  const routes = new Set(await hrefs());
  // Opening a group's route shows its items, so every route is opened once.
  for (const top of [...routes]) {
    await page.goto(top);
    await settle(page);
    (await hrefs()).forEach((href) => routes.add(href));
  }
  return [...routes].sort();
}

async function scanAppMenu(page: Page, record: WalkRecord, phone: boolean) {
  if (phone) {
    const menu = page.getByRole('button', { name: await word(page, 'Menu') });
    if (!(await menu.isVisible())) return;
    await menu.click();
    await page.waitForTimeout(300);
    await record.scan(page, 'menu');
  }
  await page.getByTestId('company-name').getByRole('button').last().click();
  await page.waitForTimeout(300);
  await record.scan(page, 'app menu');
  const language = page.getByRole('menuitem', {
    name: await word(page, 'Language'),
  });
  if (await language.isVisible()) {
    await language.click();
    await page.waitForTimeout(300);
    await record.scan(page, 'app menu');
  }
  await page.keyboard.press('Escape');
  await page.keyboard.press('Escape');
}

/** A list, its first record, that record's print view, and a new form. */
async function walkList(page: Page, record: WalkRecord, href: string) {
  const row = page.locator('[data-slot="list-row"][href*="/edit/"]').first();
  if (await row.count()) {
    const form = (await row.getAttribute('href'))!;
    await page.goto(form);
    await settle(page);
    await record.scan(page);
    if (PRINTABLE.test(form)) {
      await page.goto(form.replace('/edit/', '/print/'));
      await settle(page);
      await page.waitForTimeout(1000);
      await record.scan(page);
    }
    await page.goto(href);
    await settle(page);
  }
  const create = page.getByRole('button', {
    name: await word(page, 'New'),
    exact: true,
  });
  if (await create.first().isVisible()) {
    await create.first().click();
    await settle(page);
    await record.scan(page, 'new');
  }
}

/** The seeded invoice, its print and the POS receipt print (AC-13). */
async function seededRecords(page: Page, record: WalkRecord) {
  for (const path of [
    `/books/edit/SalesInvoice/${seeded.invoice}`,
    `/books/print/SalesInvoice/${seeded.invoice}`,
    `/books/print/SalesInvoice/${seeded.pos}`,
  ]) {
    await page.goto(path);
    await settle(page);
    await page.waitForTimeout(1000);
    await record.scan(page, path.endsWith(seeded.pos) ? 'POS receipt' : '');
  }
}

/** Saves a new document, confirming the first save, and waits for its error. */
async function saveExpectingError(page: Page) {
  await page
    .getByRole('button', { name: await word(page, 'Save'), exact: true })
    .first()
    .click();
  const yes = page.getByRole('button', {
    name: await word(page, 'Yes'),
    exact: true,
  });
  // A new document asks before its first save.
  await yes
    .waitFor({ timeout: 3000 })
    .then(() => yes.click())
    .catch(() => {});
  // Desktop shows the error in a dialog, a phone form in a red alert.
  await expect(
    page.getByRole('dialog').or(page.getByRole('alert')).first()
  ).toBeVisible();
}

/** Opens a list's new form; false when the role can't create one. */
async function openNewForm(page: Page, list: string) {
  await page.goto(`/books/list/${list}`);
  await settle(page);
  const create = page.getByRole('button', {
    name: await word(page, 'New'),
    exact: true,
  });
  if (!(await create.first().isVisible())) return false;
  await create.first().click();
  await settle(page);
  return true;
}

/**
 * Refused saves show their errors in the user's language: the form's own
 * check (a journal entry with no rows), and the server's (an item named like
 * the seeded one, which Frappe refuses as a duplicate). Nothing is written.
 * Roles that can't make these (the Cashier) skip them.
 */
async function refusedSaves(page: Page, record: WalkRecord) {
  if (await openNewForm(page, 'JournalEntry')) {
    await saveExpectingError(page);
    await record.scan(page, 'refused save');
    await page.keyboard.press('Escape');
  }
  if (await openNewForm(page, 'Item')) {
    const name = page.getByRole('textbox').first();
    await name.fill(SEEDED_ITEM);
    await name.press('Tab');
    await saveExpectingError(page);
    await record.scan(page, 'server refusal');
    await page.keyboard.press('Escape');
  }
}

/** The setup wizard, opened with setup marked not complete in the browser only. */
async function setupWizard(page: Page, record: WalkRecord) {
  await page.route(ACCOUNTING_SETTINGS, async (route) => {
    if (route.request().method() !== 'GET') return route.fallback();
    const response = await route.fetch();
    const body = (await response.json()) as { data: Record<string, unknown> };
    body.data.setup_complete = 0;
    await route.fulfill({ response, json: body });
  });
  await page.goto('/books');
  await page.getByTestId('setup-language').waitFor();
  await page.waitForLoadState('networkidle', { timeout: 5000 }).catch(() => {});
  await record.scan(page, 'setup wizard');
  await page.unroute(ACCOUNTING_SETTINGS);
}

async function walk(
  page: Page,
  record: WalkRecord,
  role: Role,
  viewport: { width: number; height: number }
) {
  const phone = viewport.width < 640;
  page.on('dialog', (dialog) => dialog.accept());
  await page.setViewportSize(VIEWPORTS.desktop);
  await page.goto('/books');
  await settle(page);
  expect(
    await page.evaluate(
      () =>
        (window as { frappe?: { boot?: { lang?: string } } }).frappe?.boot?.lang
    )
  ).toBe('sw');
  const routes = await sidebarRoutes(page);
  await page.setViewportSize(viewport);

  await page.goto('/books');
  await settle(page);
  await record.scan(page);
  await scanAppMenu(page, record, phone);

  for (const href of routes) {
    // A step per route, so a failure report names the screen it stopped on.
    await test.step(href, async () => {
      await page.goto(href);
      await settle(page);
      await record.scan(page);
      if (href.includes('/list/')) await walkList(page, record, href);
    });
  }

  await seededRecords(page, record);
  await refusedSaves(page, record);
  if (role === 'Manager') await setupWizard(page, record);
}

for (const role of Object.keys(ROLES) as Role[]) {
  for (const [viewportName, viewport] of Object.entries(VIEWPORTS)) {
    test(`a Books ${role} sees every screen in Kiswahili on ${viewportName}`, async ({
      browser,
      baseURL,
    }) => {
      const context = await signIn(browser, baseURL, role, viewport);
      const page = await context.newPage();
      const record = new WalkRecord(matcher, loadAllowlist());
      await walk(page, record, role, viewport);
      for (const [source, routes] of record.where) {
        if (!where.has(source)) where.set(source, new Set());
        routes.forEach((route) => where.get(source)!.add(route));
      }
      await context.close();
      walked++;
      expect(record.findings, record.report()).toEqual([]);
    });
  }
}
