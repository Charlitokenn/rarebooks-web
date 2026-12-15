import { expect, test, type Page } from '@playwright/test';
import {
  getLeafAccounts,
  insertDocument,
  updateSingle,
} from './helpers/records';
import { useBooksSession, waitForBooks } from './helpers/session';

// Spec 0029: income and expenses carry the shop location they belong to.
useBooksSession('/books/list/Expense');
// The switch is one site wide setting, so these tests take turns.
test.describe.configure({ mode: 'serial' });

const SETTINGS = 'Books Accounting Settings';
const run = Date.now().toString(36);
const shopA = `Shop A ${run}`;
const shopB = `Shop B ${run}`;

async function setTracking(page: Page, on: boolean) {
  await updateSingle(page, SETTINGS, { enable_location_tracking: on ? 1 : 0 });
  // The settings the screens read load once per page.
  await page.reload();
  await waitForBooks(page);
}

let madeLocations = false;

// Tracking needs two locations; made once, after the session's beforeEach signs in.
test.beforeEach(async ({ page }) => {
  if (madeLocations) return;
  for (const name of [shopA, shopB]) {
    await insertDocument(page, 'Books Location', { name });
  }
  madeLocations = true;
});

test.afterEach(async ({ page }) => {
  await updateSingle(page, SETTINGS, { enable_location_tracking: 0 });
});

// covers: AC-1, AC-20
test('with tracking off, an expense has no Location field or column', async ({
  page,
}) => {
  await setTracking(page, false);
  await expect(
    page.getByRole('columnheader', { name: 'Location' })
  ).toHaveCount(0);
  await page.getByRole('button', { name: 'New', exact: true }).click();
  await expect(page).toHaveURL(/\/books\/edit\/Expense\//);
  await expect(
    page.getByRole('combobox', { name: 'Paid From (required)' })
  ).toBeVisible();
  await expect(page.getByRole('combobox', { name: /^Location/ })).toHaveCount(
    0
  );
});

// covers: AC-1, AC-3, AC-13
test('with tracking on, an expense needs a location and lists it', async ({
  page,
}) => {
  await setTracking(page, true);
  const [rent] = await getLeafAccounts(page, 'Expense');
  const cash = await getCashAccount(page);
  await page.getByRole('button', { name: 'New', exact: true }).click();
  await expect(page).toHaveURL(/\/books\/edit\/Expense\//);

  const location = page.getByRole('combobox', {
    name: 'Location (required)',
  });
  await expect(location).toBeVisible();
  await pickLink(page, 'Location (required)', shopB);
  await pickLink(page, 'Paid From (required)', cash);
  const row = page.getByRole('row').nth(1);
  await pickLink(page, 'Account', rent, row);
  await row.getByRole('textbox').last().fill('12');
  await page.keyboard.press('Tab');

  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await page.getByRole('button', { name: 'Yes', exact: true }).click();
  await expect(page).toHaveURL(/\/books\/edit\/Expense\/EXP-[^/]+$/);
  const expense = page.url().split('/').pop()!;

  await page.goto('/books/list/Expense');
  await waitForBooks(page);
  await expect(
    page.getByRole('columnheader', { name: 'Location' })
  ).toBeVisible();
  await expect(
    page.getByRole('row').filter({ hasText: expense }).getByText(shopB)
  ).toBeVisible();
});

// covers: AC-11
test('the profit and loss report filters by location', async ({ page }) => {
  await setTracking(page, true);
  await page.goto('/books/report/ProfitAndLoss');
  await waitForBooks(page);
  const filters = page.getByRole('group', { name: 'Filters', exact: true });
  const location = filters.getByRole('combobox', { name: 'Location' });
  await expect(location).toBeVisible();
  await location.click();
  for (const name of ['All locations', shopA, shopB, 'No location']) {
    await expect(page.getByRole('option', { name, exact: true })).toBeVisible();
  }
  await page.getByRole('option', { name: shopA, exact: true }).click();
  await expect(location).toContainText(shopA);
});

// covers: AC-12
test('the general ledger filters by location', async ({ page }) => {
  await setTracking(page, true);
  await page.goto('/books/report/GeneralLedger');
  await waitForBooks(page);
  const filters = page.getByRole('group', { name: 'Filters', exact: true });
  const location = filters.getByRole('combobox', { name: 'Location' });
  await expect(location).toBeVisible();
  await location.click();
  await page.getByRole('option', { name: shopB, exact: true }).click();
  await expect(location).toContainText(shopB);
  await expect(
    page.getByRole('columnheader', { name: 'Location' })
  ).toBeVisible();
});

// covers: AC-1, AC-7, AC-13, AC-20
test('invoice lists and journal rows show the location only while tracking is on', async ({
  page,
}) => {
  for (const on of [false, true]) {
    await setTracking(page, on);
    await page.goto('/books/list/SalesInvoice');
    await waitForBooks(page);
    await expect(
      page.getByRole('columnheader', { name: 'Location' })
    ).toHaveCount(on ? 1 : 0);
    await page.goto('/books/list/JournalEntry');
    await waitForBooks(page);
    await page.getByRole('button', { name: 'New', exact: true }).click();
    await expect(page).toHaveURL(/\/books\/edit\/JournalEntry\//);
    await expect(
      page.getByRole('columnheader', { name: /^Location/ })
    ).toHaveCount(on ? 1 : 0);
  }
});

// covers: AC-15
test('the location form lists its users and saves them as user permissions', async ({
  page,
}) => {
  const user = `books-location-ui-${run}@example.com`;
  await insertDocument(page, 'User', {
    email: user,
    first_name: 'Location UI',
    send_welcome_email: 0,
    roles: [{ role: 'Books User' }],
  });
  await page.goto(`/books/edit/Location/${encodeURIComponent(shopA)}`);
  await waitForBooks(page);
  await expect(page.getByRole('columnheader', { name: 'User' })).toBeVisible();
  await expect(
    page.getByRole('columnheader', { name: 'Default' })
  ).toBeVisible();

  await page.getByText('Add row', { exact: true }).click();
  // The whole address, since many test users start alike.
  const userInput = page.getByRole('row').nth(1).getByRole('combobox');
  await userInput.click();
  await userInput.fill(user);
  await page.getByRole('option', { name: user }).click();
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await page.getByRole('button', { name: 'Yes', exact: true }).click();
  await expect(page.getByText('Saved', { exact: true })).toBeVisible();
  await expect.poll(() => getLocationPermissions(page, user)).toEqual([shopA]);

  // Taking the user off again lifts the limit.
  await page.getByRole('button', { name: 'Delete row' }).first().click();
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await page.getByRole('button', { name: 'Yes', exact: true }).click();
  await expect(
    page.getByText(`${user} can now see every location.`)
  ).toBeVisible();
  await expect.poll(() => getLocationPermissions(page, user)).toEqual([]);
});

// covers: AC-14
test('the dashboard picks a location, remembers it, and keeps balances for all', async ({
  page,
}) => {
  await setTracking(page, true);
  await page.goto('/books');
  await waitForBooks(page);
  const picker = page.getByRole('combobox', { name: 'Location' });
  await expect(picker).toContainText('All locations');
  await picker.click();
  for (const name of ['All locations', shopA, shopB, 'No location']) {
    await expect(page.getByRole('option', { name, exact: true })).toBeVisible();
  }
  const reload = page.waitForRequest(
    (request) =>
      /get_profit_and_loss/.test(request.url()) &&
      request.postDataJSON()?.location === shopA
  );
  await page.getByRole('option', { name: shopA, exact: true }).click();
  await reload;
  await expect(picker).toContainText(shopA);
  await expect(page.getByText(/^All locations, as of /).first()).toBeVisible();

  // The pick is remembered in this browser.
  await page.reload();
  await waitForBooks(page);
  await expect(page.getByRole('combobox', { name: 'Location' })).toContainText(
    shopA
  );
});

// covers: AC-1, AC-14, AC-20
test('with tracking off the dashboard has no picker and sends no location', async ({
  page,
}) => {
  await setTracking(page, false);
  const sent: unknown[] = [];
  page.on('request', (request) => {
    if (/reports\.dashboard\.get_profit_and_loss/.test(request.url())) {
      sent.push(request.postDataJSON()?.location);
    }
  });
  await page.goto('/books');
  await waitForBooks(page);
  await expect(page.getByText('Profit and Loss').first()).toBeVisible();
  await expect(page.getByRole('combobox', { name: 'Location' })).toHaveCount(0);
  await expect.poll(() => sent.length).toBeGreaterThan(0);
  expect(sent.every((location) => location === undefined)).toBe(true);
});

test.describe('on a phone', () => {
  test.use({
    viewport: { width: 390, height: 844 },
    isMobile: true,
    hasTouch: true,
  });

  // covers: AC-11, AC-21
  test('the profit and loss shows the location filter', async ({ page }) => {
    await setTracking(page, true);
    await page.goto('/books/report/ProfitAndLoss');
    await waitForBooks(page);
    // The location chip comes first, so the shop shows without scrolling the chips.
    const chip = page.getByText('Location', { exact: true }).first();
    await expect(chip).toBeInViewport();
  });

  // covers: AC-15, AC-21
  test('the location form shows its users table', async ({ page }) => {
    await page.goto(`/books/edit/Location/${encodeURIComponent(shopB)}`);
    await waitForBooks(page);
    await expect(page.getByText('Users').first()).toBeVisible();
    await expect(page.getByText('Add row', { exact: true })).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth
    );
    expect(overflow).toBe(false);
  });
  // covers: AC-14, AC-21
  test('the dashboard location sheet changes the location', async ({
    page,
  }) => {
    await setTracking(page, true);
    await page.goto('/books');
    await waitForBooks(page);
    await page.getByRole('button', { name: 'All locations' }).click();
    const sheet = page.getByRole('dialog', { name: 'Location' });
    await expect(
      sheet.getByRole('option', { name: 'No location' })
    ).toBeVisible();
    await sheet.getByRole('option', { name: shopB }).click();
    await expect(sheet).toBeHidden();
    await expect(page.getByRole('button', { name: shopB })).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth
    );
    expect(overflow).toBe(false);
  });
});

async function getLocationPermissions(
  page: Page,
  user: string
): Promise<string[]> {
  return await page.evaluate(async (user) => {
    const filters = JSON.stringify([
      ['user', '=', user],
      ['allow', '=', 'Books Location'],
    ]);
    const fields = JSON.stringify(['for_value']);
    const result = await fetch(
      `/api/v2/document/User Permission?filters=${encodeURIComponent(filters)}&fields=${encodeURIComponent(fields)}`
    );
    const { data } = await result.json();
    return data.map((row: { for_value: string }) => row.for_value);
  }, user);
}

async function getCashAccount(page: Page): Promise<string> {
  return await page.evaluate(async () => {
    const filters = JSON.stringify([
      ['is_group', '=', 0],
      ['account_type', '=', 'Cash'],
    ]);
    const result = await fetch(
      `/api/v2/document/Books Account?filters=${encodeURIComponent(filters)}&limit=1`
    );
    const { data } = await result.json();
    return data[0].name as string;
  });
}

async function pickLink(
  page: Page,
  label: string,
  value: string,
  scope = page.locator('body')
) {
  const input = scope.getByRole('combobox', { name: label }).last();
  await input.click();
  await input.fill(value.slice(0, 6));
  await page.getByRole('option', { name: value }).first().click();
}
