import {
  expect,
  request as playwrightRequest,
  test,
  type APIRequestContext,
  type Browser,
  type Page,
} from '@playwright/test';
import { waitForBooks } from './helpers/session';

// Month and weekday names follow the signed in user's language (spec 0033 AC-18).
// The user's language and the site date format are set through the REST API as
// Administrator, then put back, so no bench is needed.

const ADMIN = {
  usr: process.env.BOOKS_TEST_USER ?? 'Administrator',
  pwd: process.env.BOOKS_TEST_PASSWORD ?? 'admin',
};
const PHONE = { width: 390, height: 844 };
const SETTINGS = '/api/resource/Books System Settings/Books System Settings';
const SWAHILI_WEEKDAYS = ['Jpi', 'Jtt', 'Jnn', 'Jtn', 'Alh', 'Iju', 'Jmo'];
const ENGLISH_WEEKDAYS = ['S', 'M', 'T', 'W', 'T', 'F', 'S'];

let admin: APIRequestContext;
let originalLanguage: string | null;
let originalDateFormat: string;

async function put(path: string, data: Record<string, unknown>) {
  const response = await admin.put(path, { data });
  expect(response.ok()).toBe(true);
}

const setLanguage = (language: string | null) =>
  put(`/api/resource/User/${encodeURIComponent(ADMIN.usr)}`, { language });

async function signIn(
  browser: Browser,
  baseURL: string | undefined,
  viewport = { width: 1440, height: 1000 }
) {
  const context = await browser.newContext({ baseURL, viewport });
  const response = await context.request.post('/api/method/login', {
    form: ADMIN,
  });
  expect(response.ok()).toBe(true);
  return context;
}

async function open(page: Page, path: string) {
  await page.goto(path);
  await waitForBooks(page);
}

/** The month name Intl gives the shown language, as the picker header shows it. */
const shortMonth = (language: string, date: Date) =>
  new Intl.DateTimeFormat(`${language}-u-nu-latn`, {
    month: 'short',
    timeZone: 'UTC',
  }).format(date);

/** Opens the new Journal Entry's Date picker ("Tarehe" in Swahili) and returns its input. */
async function openDatePicker(page: Page, label: string) {
  await open(page, '/books/edit/JournalEntry/new');
  const input = // The name carries the required marker, "Tarehe (required)".
    page.getByRole('combobox', { name: new RegExp(`^${label}( \\(|$)`) });
  await input.click();
  await expect(page.getByRole('grid', { name: /./ })).toBeVisible();
  return input;
}

/** The weekday headers as written (the row is shown uppercase by CSS). */
async function weekdayHeaders(page: Page) {
  const grid = page.locator('[role="grid"]');
  const headers = await grid
    .locator(':scope > div')
    .first()
    .locator(':scope > div')
    .allTextContents();
  return headers.map((text) => text.trim());
}

async function typeDate(
  page: Page,
  input: ReturnType<Page['getByRole']>,
  text: string
) {
  await input.fill(text);
  await input.press('Enter');
  await expect(input).toHaveValue(/2026/);
  return input.inputValue();
}

test.describe.configure({ mode: 'serial' });

test.beforeAll(async ({ baseURL }) => {
  admin = await playwrightRequest.newContext({ baseURL });
  const login = await admin.post('/api/method/login', { form: ADMIN });
  expect(login.ok()).toBe(true);

  const user = await admin.get(
    `/api/resource/User/${encodeURIComponent(ADMIN.usr)}`
  );
  originalLanguage = (
    (await user.json()) as { data: { language: string | null } }
  ).data.language;
  const settings = await admin.get(SETTINGS);
  originalDateFormat = (
    (await settings.json()) as { data: { date_format: string } }
  ).data.date_format;

  // The default format, so dates show a month name.
  await put(SETTINGS, { date_format: 'MMM d, y' });
});

test.afterAll(async () => {
  await setLanguage(originalLanguage);
  await put(SETTINGS, { date_format: originalDateFormat });
  await admin.dispose();
});

test('a Kiswahili user sees Swahili month and weekday names in the picker (AC-18)', async ({
  browser,
  baseURL,
}) => {
  await setLanguage('sw');
  const context = await signIn(browser, baseURL);
  const page = await context.newPage();
  const input = await openDatePicker(page, 'Tarehe');

  const today = new Date();
  await expect(
    page.getByText(`${shortMonth('sw', today)} ${today.getFullYear()}`).first()
  ).toBeVisible();
  expect(await weekdayHeaders(page)).toEqual(SWAHILI_WEEKDAYS);

  // Sunday first: the first cell of the grid is a Sunday.
  const first = await page
    .locator('[role="gridcell"][data-value]')
    .first()
    .getAttribute('data-value');
  expect(new Date(`${first}T12:00:00Z`).getUTCDay()).toBe(0);

  // The three typed forms give the same date, shown with the Swahili name.
  expect(await typeDate(page, input, 'Mac 5, 2026')).toBe('Mac 05, 2026');
  expect(await typeDate(page, input, 'Mar 5, 2026')).toBe('Mac 05, 2026');
  expect(await typeDate(page, input, '2026-03-05')).toBe('Mac 05, 2026');

  await context.close();
});

test('an English user sees the picker as before (AC-18)', async ({
  browser,
  baseURL,
}) => {
  await setLanguage('en');
  const context = await signIn(browser, baseURL);
  const page = await context.newPage();
  const input = await openDatePicker(page, 'Date');

  const today = new Date();
  await expect(
    page.getByText(`${shortMonth('en', today)} ${today.getFullYear()}`).first()
  ).toBeVisible();
  expect(await weekdayHeaders(page)).toEqual(ENGLISH_WEEKDAYS);
  expect(await typeDate(page, input, 'Mar 5, 2026')).toBe('Mar 05, 2026');

  await context.close();
});

test('the dashboard chart axis names its months in the user language on a phone (AC-18)', async ({
  browser,
  baseURL,
}) => {
  // A phone's date field is the browser's own input, which names months in
  // the browser's language; the dates /books formats itself follow the user's.
  for (const [language, march] of [
    ['sw', 'Mac'],
    ['en', 'Mar'],
  ]) {
    await setLanguage(language);
    const context = await signIn(browser, baseURL, PHONE);
    const page = await context.newPage();
    await open(page, '/books/');
    await expect(page.getByText(march, { exact: true }).first()).toBeVisible();
    await context.close();
  }
});
