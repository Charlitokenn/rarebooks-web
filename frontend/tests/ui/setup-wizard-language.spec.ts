import {
  expect,
  request as playwrightRequest,
  test,
  type APIRequestContext,
  type Browser,
  type Page,
} from '@playwright/test';

// The setup wizard opens with a Language select that saves the owner's own language (spec 0033 AC-12).
// The test site is set up already, so the wizard is opened by answering the Accounting Settings read
// with setup not complete. The language save and the reload are real; the full setup in Swahili, with
// System Settings still `en` and seed names in English, is the Python test
// `test_setup_in_swahili_keeps_the_site_and_its_records_in_english`.

const ADMIN = {
  usr: process.env.BOOKS_TEST_USER ?? 'Administrator',
  pwd: process.env.BOOKS_TEST_PASSWORD ?? 'admin',
};
const PHONE = { width: 390, height: 844 };
const ACCOUNTING_SETTINGS =
  /\/api\/v2\/document\/Books%20Accounting%20Settings\/Books%20Accounting%20Settings/;

let admin: APIRequestContext;

async function setLanguage(language: string) {
  const response = await admin.put(
    `/api/resource/User/${encodeURIComponent(ADMIN.usr)}`,
    { data: { language } }
  );
  expect(response.ok()).toBe(true);
}

async function getLanguage(): Promise<string> {
  const response = await admin.get(
    `/api/resource/User/${encodeURIComponent(ADMIN.usr)}`
  );
  return ((await response.json()) as { data: { language: string } }).data
    .language;
}

async function getSiteLanguage(): Promise<string> {
  const response = await admin.get(
    '/api/resource/System Settings/System Settings'
  );
  return ((await response.json()) as { data: { language: string } }).data
    .language;
}

/** Opens /books with setup not complete, so the wizard shows; the route stays across reloads. */
async function openWizard(
  browser: Browser,
  baseURL: string | undefined,
  viewport = { width: 1440, height: 1000 }
) {
  const context = await browser.newContext({ baseURL, viewport });
  const login = await context.request.post('/api/method/login', {
    form: ADMIN,
  });
  expect(login.ok()).toBe(true);
  const page = await context.newPage();
  await page.route(ACCOUNTING_SETTINGS, async (route) => {
    if (route.request().method() !== 'GET') {
      return route.fallback();
    }
    const response = await route.fetch();
    const body = (await response.json()) as {
      data: Record<string, unknown>;
    };
    body.data.setup_complete = 0;
    await route.fulfill({ response, json: body });
  });
  await page.goto('/books');
  return { context, page };
}

/** The desktop select is a listbox; phones open the same options in a sheet. */
async function pickLanguage(page: Page, name: RegExp) {
  await page
    .getByTestId('setup-language')
    .locator('button, [role="combobox"]')
    .first()
    .click();
  await page.getByRole('option', { name }).click();
}

const heading = (page: Page, name: string) =>
  page.getByRole('heading', { name, exact: true }).first();

test.beforeAll(async ({ baseURL }) => {
  admin = await playwrightRequest.newContext({ baseURL });
  expect((await admin.post('/api/method/login', { form: ADMIN })).ok()).toBe(
    true
  );
});

test.afterEach(async () => {
  await setLanguage('en');
});

test.afterAll(async () => {
  await admin.dispose();
});

for (const [device, viewport] of [
  ['desktop', undefined],
  ['phone', PHONE],
] as const) {
  // covers: AC-12, AC-2, AC-4, AC-5
  test(`on ${device}, the owner picks Kiswahili and the wizard reloads in it`, async ({
    browser,
    baseURL,
  }) => {
    await setLanguage('en');
    const { context, page } = await openWizard(browser, baseURL, viewport);
    await expect(heading(page, 'Set up your organization')).toBeVisible();
    // The select starts on the user's current language.
    await expect(page.getByTestId('setup-language')).toContainText('English');

    await pickLanguage(page, /^Kiswahili/);

    // The page reloads in Swahili, and the select shows the new language.
    await expect(heading(page, 'Sanidi taasisi yako')).toBeVisible();
    await expect(page.getByTestId('setup-language')).toContainText('Kiswahili');
    expect(
      await page.evaluate(
        () =>
          (window as Window & { frappe?: { boot?: { lang?: string } } }).frappe
            ?.boot?.lang
      )
    ).toBe('sw');
    // Only the owner's own language changed, never the site's.
    expect(await getLanguage()).toBe('sw');
    expect(await getSiteLanguage()).toBe('en');
    await context.close();
  });
}

// covers: AC-12, AC-1a
test('a wizard with typed values asks before it reloads, and Cancel keeps them', async ({
  browser,
  baseURL,
}) => {
  await setLanguage('en');
  const { context, page } = await openWizard(browser, baseURL);
  await expect(heading(page, 'Set up your organization')).toBeVisible();
  const company = page.getByLabel('Company Name', { exact: false }).first();
  await company.fill('ZZT Wizard Shop');
  await company.blur();
  await page.evaluate(() => ((window as { stayed?: boolean }).stayed = true));

  await pickLanguage(page, /^Kiswahili/);
  const dialog = page.getByRole('dialog');
  await expect(dialog).toContainText(
    'You have unsaved changes. Switch language and lose them?'
  );
  await dialog.getByRole('button', { name: 'Cancel' }).click();

  // Nothing saved, nothing reloaded, the typed value kept.
  await expect(company).toHaveValue('ZZT Wizard Shop');
  expect(
    await page.evaluate(() => (window as { stayed?: boolean }).stayed === true)
  ).toBe(true);
  expect(await getLanguage()).toBe('en');
  await expect(page.getByTestId('setup-language')).toContainText('English');
  await context.close();
});
