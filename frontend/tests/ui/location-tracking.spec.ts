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
});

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
