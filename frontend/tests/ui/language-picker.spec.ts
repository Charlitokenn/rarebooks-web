import {
  expect,
  request as playwrightRequest,
  test,
  type APIRequestContext,
  type Browser,
  type Page,
} from '@playwright/test';
import { waitForBooks } from './helpers/session';

// Each user picks their own language from the app menu (spec 0033 AC-1 to AC-9).
// Users and their languages are set through the REST API as Administrator, so no bench is needed.

const ADMIN = {
  usr: process.env.BOOKS_TEST_USER ?? 'Administrator',
  pwd: process.env.BOOKS_TEST_PASSWORD ?? 'admin',
};
const CASHIER = {
  usr: 'language-cashier@example.com',
  pwd: 'Language-Cashier-Test-1',
};
const PHONE = { width: 390, height: 844 };
const SET_MY_LANGUAGE = '**/api/method/frappe_books.language.set_my_language';

let admin: APIRequestContext;

async function setLanguage(user: string, language: string) {
  const response = await admin.put(
    `/api/resource/User/${encodeURIComponent(user)}`,
    { data: { language } }
  );
  expect(response.ok()).toBe(true);
}

async function getLanguage(user: string): Promise<string> {
  const response = await admin.get(
    `/api/resource/User/${encodeURIComponent(user)}`
  );
  return ((await response.json()) as { data: { language: string } }).data
    .language;
}

async function signIn(
  browser: Browser,
  baseURL: string | undefined,
  user: typeof ADMIN,
  viewport = { width: 1440, height: 1000 }
) {
  const context = await browser.newContext({ baseURL, viewport });
  const response = await context.request.post('/api/method/login', {
    form: user,
  });
  expect(response.ok()).toBe(true);
  return context;
}

async function open(page: Page, path = '/books') {
  await page.goto(path);
  await waitForBooks(page);
}

/** The app menu sits behind the company name; phones reach it through the Menu sheet. */
async function openAppMenu(page: Page, phone = false, menuLabel = 'Menu') {
  if (phone) {
    await page.getByRole('button', { name: menuLabel }).click();
  }
  await page.getByTestId('company-name').getByRole('button').last().click();
}

async function pickLanguage(page: Page, name: string, itemLabel = 'Language') {
  await page.getByRole('menuitem', { name: itemLabel }).click();
  await page.getByRole('menuitem', { name: new RegExp(`^${name}`) }).click();
}

const bootLanguage = (page: Page) =>
  page.evaluate(
    () =>
      (window as Window & { frappe?: { boot?: { lang?: string } } }).frappe
        ?.boot?.lang
  );

/** A marker a reload wipes, to prove a page did not reload. */
const markPage = (page: Page) =>
  page.evaluate(() => ((window as { stayed?: boolean }).stayed = true));
const pageStayed = (page: Page) =>
  page.evaluate(() => (window as { stayed?: boolean }).stayed === true);

test.beforeAll(async ({ baseURL }) => {
  admin = await playwrightRequest.newContext({ baseURL });
  expect((await admin.post('/api/method/login', { form: ADMIN })).ok()).toBe(
    true
  );
  const existing = await admin.get(
    `/api/resource/User/${encodeURIComponent(CASHIER.usr)}`
  );
  if (!existing.ok()) {
    const created = await admin.post('/api/resource/User', {
      data: {
        email: CASHIER.usr,
        first_name: 'Language Cashier',
        send_welcome_email: 0,
        new_password: CASHIER.pwd,
        roles: [{ role: 'Books Cashier' }],
      },
    });
    expect(created.ok()).toBe(true);
  }
});

test.afterEach(async () => {
  await setLanguage(CASHIER.usr, 'en');
  await setLanguage(ADMIN.usr, 'en');
});

test.afterAll(async () => {
  await admin.dispose();
});

// covers: AC-1, AC-2, AC-4, AC-5, AC-6, AC-9
test('a cashier on a phone picks Kiswahili, and every open tab reloads in it', async ({
  browser,
  baseURL,
}) => {
  const context = await signIn(browser, baseURL, CASHIER, PHONE);
  const page = await context.newPage();
  const other = await context.newPage();
  await open(page);
  await open(other, '/books/pos');
  const route = page.url();
  // A price the POS shows, formatted from the site's locale (AC-9).
  const firstPrice = () =>
    other
      .getByText(/^\D*\d[\d,.]*\.\d{2}$/)
      .first()
      .textContent();
  const priceBefore = await firstPrice();
  expect(priceBefore).toBeTruthy();
  const formatsBefore = await page.evaluate(() => ({
    dir: document.documentElement.dir,
    sysdefaults: JSON.stringify(
      (window as { frappe?: { boot?: { sysdefaults?: unknown } } }).frappe?.boot
        ?.sysdefaults
    ),
  }));

  await openAppMenu(page, true);
  await page.getByRole('menuitem', { name: 'Language' }).click();
  // Every enabled language is listed by its own name; Swahili carries the Draft badge.
  const swahili = page.getByRole('menuitem', { name: /^Kiswahili/ });
  await expect(swahili).toContainText('Draft');
  await expect(
    page.getByRole('menuitem', { name: 'English', exact: true })
  ).toBeVisible();

  await Promise.all([
    page.waitForEvent('load'),
    other.waitForEvent('load'),
    swahili.click(),
  ]);
  await waitForBooks(page);
  await waitForBooks(other);

  // The same route, now in Swahili, in both tabs; saved for this user only.
  expect(page.url()).toBe(route);
  expect(await bootLanguage(page)).toBe('sw');
  expect(await bootLanguage(other)).toBe('sw');
  expect(await getLanguage(CASHIER.usr)).toBe('sw');
  expect(await getLanguage(ADMIN.usr)).toBe('en');
  expect(other.url()).toMatch(/\/books\/pos$/);
  await openAppMenu(page, true, 'Menyu');
  await expect(page.getByRole('menuitem', { name: 'Lugha' })).toBeVisible();
  // The badge is translated too, with its own context.
  await page.getByRole('menuitem', { name: 'Lugha' }).click();
  await expect(
    page.getByRole('menuitem', { name: /^Kiswahili/ })
  ).toContainText('Rasimu');

  // Formats and direction don't follow the language (AC-9).
  expect(await firstPrice()).toBe(priceBefore);
  expect(
    await page.evaluate(() => ({
      dir: document.documentElement.dir,
      sysdefaults: JSON.stringify(
        (window as { frappe?: { boot?: { sysdefaults?: unknown } } }).frappe
          ?.boot?.sysdefaults
      ),
    }))
  ).toEqual(formatsBefore);
  await context.close();
});

// covers: AC-1a
test('with an edited form, a switch asks first and Cancel keeps the edits', async ({
  browser,
  baseURL,
}) => {
  const context = await signIn(browser, baseURL, ADMIN);
  const page = await context.newPage();
  await open(page, '/books/list/Party');
  await page.getByRole('button', { name: 'New', exact: true }).click();
  const name = page.getByRole('textbox', {
    name: 'Name (required)',
    exact: true,
  });
  await name.fill('ZZT Language Party');
  let saves = 0;
  page.on('request', (request) => {
    if (request.url().includes('set_my_language')) {
      saves += 1;
    }
  });

  await openAppMenu(page);
  await pickLanguage(page, 'Kiswahili');
  await expect(
    page.getByText('You have unsaved changes. Switch language and lose them?')
  ).toBeVisible();
  await page.getByRole('button', { name: 'Cancel', exact: true }).click();

  await expect(name).toHaveValue('ZZT Language Party');
  expect(saves).toBe(0);
  expect(await getLanguage(ADMIN.usr)).toBe('en');
  await context.close();
});

// covers: AC-1a, AC-6
test('another tab with an edited form reloads only once its edits are gone', async ({
  browser,
  baseURL,
}) => {
  const context = await signIn(browser, baseURL, ADMIN);
  const page = await context.newPage();
  const other = await context.newPage();
  await open(page);
  await open(other, '/books/list/Party');
  await other.getByRole('button', { name: 'New', exact: true }).click();
  const partyName = `ZZT Language Party ${Date.now()}`;
  const name = other.getByRole('textbox', {
    name: 'Name (required)',
    exact: true,
  });
  await name.fill(partyName);
  // The form takes a typed value when the field loses focus, as it does when the user leaves the tab.
  await name.blur();
  await markPage(other);

  await openAppMenu(page);
  await Promise.all([
    page.waitForEvent('load'),
    pickLanguage(page, 'Kiswahili'),
  ]);
  await waitForBooks(page);
  expect(await bootLanguage(page)).toBe('sw');

  // The edited tab waits.
  await other.waitForTimeout(2_500);
  expect(await pageStayed(other)).toBe(true);

  // Saving clears the edits; the tab then follows on its own.
  const reloaded = other.waitForEvent('load');
  await other.getByRole('button', { name: 'Save', exact: true }).click();
  await other.getByRole('button', { name: 'Yes', exact: true }).click();
  await reloaded;
  await waitForBooks(other);
  expect(await bootLanguage(other)).toBe('sw');
  await context.close();
});

// covers: AC-7
test('a failed save shows a toast and changes nothing', async ({
  browser,
  baseURL,
}) => {
  const context = await signIn(browser, baseURL, ADMIN);
  const page = await context.newPage();
  await open(page);
  await page.route(SET_MY_LANGUAGE, (route) =>
    route.abort('internetdisconnected')
  );
  await markPage(page);

  await openAppMenu(page);
  await pickLanguage(page, 'Kiswahili');
  await expect(
    page.getByText(
      'Your language could not be changed. Check your connection and try again.'
    )
  ).toBeVisible();
  expect(await pageStayed(page)).toBe(true);
  expect(await bootLanguage(page)).toBe('en');
  expect(await getLanguage(ADMIN.usr)).toBe('en');
  await context.close();
});
