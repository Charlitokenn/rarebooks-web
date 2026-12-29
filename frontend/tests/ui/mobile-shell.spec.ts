import { expect, test, type Page } from '@playwright/test';
import {
  openWithPOS,
  useBooksSession,
  waitForBooks,
  withBoot,
} from './helpers/session';

test.use({
  viewport: { width: 390, height: 844 },
  isMobile: true,
  hasTouch: true,
});

useBooksSession();

const navSheet = (page: Page) => page.getByRole('dialog', { name: 'Books' });
const tabs = (page: Page) => page.locator('[data-slot="mobile-nav"]');
const tab = (page: Page, name: string) =>
  tabs(page).getByRole('button', { name, exact: true });

const tabLabels = (page: Page) => tabs(page).getByRole('button');
const litTabs = (page: Page) => tabs(page).locator('[data-state="active"]');

/** One counter with this open shift, or none, whatever the site has. */
async function routeCounter(page: Page, shift: string | null) {
  await page.route(/pos_profiles\.get_pos_profiles/, (route) =>
    route.fulfill({
      json: {
        message: [{ name: null, inventory: 'Stores', open_shift: shift }],
      },
    })
  );
  await page.route(/books_pos_opening_shift\.get_open_shift/, (route) =>
    route.fulfill({ json: { message: shift } })
  );
  await page.route(
    (url) =>
      url.pathname ===
      `/api/v2/document/Books%20Pos%20Opening%20Shift/${shift}`,
    (route) =>
      route.fulfill({
        json: {
          data: {
            name: shift,
            docstatus: 1,
            opening_date: '2026-10-01 08:00:00',
            opening_cash: [],
            opening_amounts: [],
          },
        },
      })
  );
}

const saveButton = (page: Page) =>
  page.getByRole('button', { name: 'Save', exact: true });

/** Opens Settings from the menu and turns POS on or off, without a save. */
async function switchPOSInSettings(page: Page, enabled: boolean) {
  await page.getByRole('button', { name: 'Menu' }).click();
  await navSheet(page).getByRole('button', { name: 'Setup' }).click();
  await navSheet(page).getByRole('link', { name: 'Settings' }).click();
  await page.getByRole('radio', { name: 'Inventory' }).click();
  const pos = page.getByRole('switch', { name: 'Enable Point of Sale' });
  await expect(pos).toBeChecked({ checked: !enabled });
  await pos.click();
  await expect(saveButton(page)).toBeVisible();
}

test.describe('the third bottom tab (spec 0049)', () => {
  // The app's service worker would answer loads under /books/ past the routes set here.
  test.use({ serviceWorkers: 'block' });

  // covers: AC-2, AC-5
  test('is Purchases with POS off, and each tab lights on its own pages', async ({
    page,
  }) => {
    await openWithPOS(page, false);
    await expect(tabLabels(page)).toHaveText([
      'Dashboard',
      'Sales',
      'Purchases',
      'Reports',
      'Search',
    ]);
    await expect(tab(page, 'Dashboard')).toHaveAttribute(
      'data-state',
      'active'
    );

    await tab(page, 'Purchases').click();
    await expect(page).toHaveURL(/\/books\/list\/PurchaseInvoice$/);
    await expect(tab(page, 'Purchases')).toHaveAttribute(
      'data-state',
      'active'
    );

    await tab(page, 'Sales').click();
    await expect(page).toHaveURL(/\/books\/list\/SalesInvoice$/);
    await tab(page, 'Reports').click();
    await expect(page).toHaveURL(/\/books\/report\/GeneralLedger$/);
    await expect(tab(page, 'Reports')).toHaveAttribute('data-state', 'active');

    await page.goto('/books/list/Payment/Purchase%20Payments');
    await expect(tab(page, 'Purchases')).toHaveAttribute(
      'data-state',
      'active'
    );
    await expect(tab(page, 'Sales')).toHaveAttribute('data-state', 'inactive');
  });

  // covers: AC-1, AC-7
  test('is POS with POS on, which opens full screen and goes back', async ({
    page,
  }) => {
    await routeCounter(page, null);
    await openWithPOS(page, true);
    await expect(tabLabels(page)).toHaveText([
      'Dashboard',
      'Sales',
      'POS',
      'Reports',
      'Search',
    ]);

    await tab(page, 'POS').click();
    await expect(page).toHaveURL(/\/books\/pos$/);
    await expect(tabs(page)).toHaveCount(0);

    const shift = page.getByRole('dialog', { name: 'Open POS shift' });
    await shift.getByRole('button', { name: 'Back' }).click();
    await expect(shift).toBeHidden();
    await expect(page).toHaveURL(/\/books\/?$/);
    await expect(tab(page, 'Dashboard')).toHaveAttribute(
      'data-state',
      'active'
    );
  });

  // covers: AC-5, AC-6
  test('leaves Purchases in the menu with POS on, and its pages light no tab', async ({
    page,
  }) => {
    await openWithPOS(page, true);
    await expect(litTabs(page)).toHaveCount(1);
    await page.getByRole('button', { name: 'Menu' }).click();
    await expect(
      navSheet(page).getByText('POS', { exact: true })
    ).toBeVisible();
    await navSheet(page).getByRole('button', { name: 'Purchases' }).click();
    await navSheet(page)
      .getByRole('link', { name: 'Purchase Invoices' })
      .click();

    await expect(page).toHaveURL(/\/books\/list\/PurchaseInvoice$/);
    await expect(tab(page, 'POS')).toBeVisible();
    await expect(litTabs(page)).toHaveCount(0);
  });

  // covers: AC-7
  test('leaving POS with an open shift goes to the sales invoices', async ({
    page,
  }) => {
    await routeCounter(page, 'ZZT-SHIFT');
    await openWithPOS(page, true);
    await tab(page, 'POS').click();

    const exit = page.getByRole('button', { name: 'Exit POS' });
    await expect(exit).toBeVisible();
    await expect(page).toHaveURL(/\/books\/pos$/);
    await expect(tabs(page)).toHaveCount(0);

    await exit.click();
    await expect(page).toHaveURL(/\/books\/list\/SalesInvoice$/);
    await expect(tab(page, 'Sales')).toHaveAttribute('data-state', 'active');
    await expect(litTabs(page)).toHaveCount(1);
  });

  // covers: AC-3
  test('is Purchases for a user who may not open a POS shift', async ({
    page,
  }) => {
    await withBoot(page, ({ user }) => {
      user.can_create = user.can_create.filter(
        (name) => name !== 'Books Pos Opening Shift'
      );
    });
    await openWithPOS(page, true);
    await expect(tabLabels(page)).toHaveText([
      'Dashboard',
      'Sales',
      'Purchases',
      'Reports',
      'Search',
    ]);

    await page.getByRole('button', { name: 'Menu' }).click();
    await expect(
      navSheet(page).getByRole('button', { name: 'Purchases' })
    ).toBeVisible();
    await expect(navSheet(page).getByText('POS', { exact: true })).toHaveCount(
      0
    );
  });

  // covers: AC-8
  for (const [from, to, enabled] of [
    ['Purchases', 'POS', true],
    ['POS', 'Purchases', false],
  ] as const) {
    test(`turns from ${from} to ${to} with the reload Settings offers`, async ({
      page,
    }) => {
      await openWithPOS(page, !enabled);
      await expect(tab(page, from)).toBeVisible();
      await switchPOSInSettings(page, enabled);
      await saveButton(page).click();

      const reloaded = page.waitForEvent('load');
      await page.getByRole('button', { name: 'Yes', exact: true }).click();
      await reloaded;
      await waitForBooks(page);
      await expect(page).toHaveURL(/\/books\/settings/);
      await expect(tab(page, to)).toBeVisible();
      await expect(tab(page, from)).toHaveCount(0);
    });
  }

  test('stays with the menu when the reload is refused', async ({ page }) => {
    await openWithPOS(page, false);
    await switchPOSInSettings(page, true);
    await saveButton(page).click();
    await page.getByRole('button', { name: 'No', exact: true }).click();

    await expect(tab(page, 'Purchases')).toBeVisible();
    await expect(tab(page, 'POS')).toHaveCount(0);
    await page.getByRole('button', { name: 'Menu' }).click();
    await expect(
      navSheet(page).getByRole('button', { name: 'Purchases' })
    ).toBeVisible();
    await expect(navSheet(page).getByText('POS', { exact: true })).toHaveCount(
      0
    );
  });

  test('ignores a POS switch left unsaved in Settings', async ({ page }) => {
    await openWithPOS(page, false);
    await switchPOSInSettings(page, true);
    await page.getByRole('button', { name: 'Menu' }).click();
    await navSheet(page).getByRole('link', { name: 'Dashboard' }).click();

    await expect(page).toHaveURL(/\/books\/?$/);
    await expect(tab(page, 'Purchases')).toBeVisible();
    await expect(tab(page, 'POS')).toHaveCount(0);
  });
});

test('the menu opens a nav sheet that works as an accordion', async ({
  page,
}) => {
  await page.getByRole('button', { name: 'Menu' }).click();
  await expect(navSheet(page)).toBeVisible();

  const sales = navSheet(page).getByRole('button', {
    name: 'Sales',
    exact: true,
  });
  await sales.click();
  await expect(sales).toHaveAttribute('aria-expanded', 'true');
  await navSheet(page).getByRole('button', { name: 'Purchases' }).click();
  await expect(sales).toHaveAttribute('aria-expanded', 'false');

  await navSheet(page).getByRole('link', { name: 'Purchase Invoices' }).click();
  await expect(navSheet(page)).toBeHidden();
  await expect(page).toHaveURL(/\/books\/list\/PurchaseInvoice$/);
});

test('desktop-only pages are left out and redirect home', async ({ page }) => {
  await page.getByRole('button', { name: 'Menu' }).click();
  await navSheet(page).getByRole('button', { name: 'Setup' }).click();
  await expect(
    navSheet(page).getByRole('link', { name: 'Settings' })
  ).toBeVisible();
  for (const name of [
    'Chart of Accounts',
    'Import Wizard',
    'Print Templates',
  ]) {
    await expect(navSheet(page).getByRole('link', { name })).toHaveCount(0);
  }

  await page.goto('/books/chart-of-accounts');
  await waitForBooks(page);
  await expect(page).toHaveURL(/\/books\/?$/);
});

test('pushed pages show a back button instead of the menu', async ({
  page,
}) => {
  await page.goto('/books/edit/SalesInvoice/new-phone-shell');
  await waitForBooks(page);
  await expect(page.getByRole('button', { name: 'Back' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Menu' })).toHaveCount(0);
  await expect(tabs(page)).toHaveCount(0);
});

test('a report title switches to the other reports', async ({ page }) => {
  await tab(page, 'Reports').click();
  await page
    .getByRole('button', { name: 'General Ledger', exact: true })
    .click();

  const sheet = page.getByRole('dialog', { name: 'Reports' });
  await expect(sheet.getByRole('option')).toContainText([
    'General Ledger',
    'Profit and Loss',
    'Balance Sheet',
    'Trial Balance',
  ]);
  await expect(
    sheet.getByRole('option', { name: 'General Ledger' })
  ).toHaveAttribute('aria-selected', 'true');

  await sheet.getByRole('option', { name: 'Balance Sheet' }).click();
  await expect(sheet).toBeHidden();
  await expect(page).toHaveURL(/\/books\/report\/BalanceSheet$/);
  await expect(
    page.getByRole('button', { name: 'Balance Sheet', exact: true })
  ).toBeVisible();
});

test('back closes the nav sheet before leaving the page', async ({ page }) => {
  await page.getByRole('button', { name: 'Menu' }).click();
  await navSheet(page)
    .getByRole('button', { name: 'Sales', exact: true })
    .click();
  await navSheet(page).getByRole('link', { name: 'Sales Quotes' }).click();
  await expect(page).toHaveURL(/\/books\/list\/SalesQuote$/);

  await page.getByRole('button', { name: 'Menu' }).click();
  await expect(navSheet(page)).toBeVisible();
  await page.evaluate(() => history.back());

  await expect(navSheet(page)).toBeHidden();
  await expect(page).toHaveURL(/\/books\/list\/SalesQuote$/);
});

test('back closes an open menu before leaving the page', async ({ page }) => {
  await tab(page, 'Sales').click();
  await expect(page).toHaveURL(/\/books\/list\/SalesInvoice$/);
  await tab(page, 'Dashboard').click();
  await page.getByRole('button', { name: 'Create' }).click();
  await expect(page.getByRole('menu')).toBeVisible();
  await page.evaluate(() => history.back());

  await expect(page.getByRole('menu')).toBeHidden();
  await expect(page).toHaveURL(/\/books\/?$/);
});

test('a right-to-left language lays Books out right to left', async ({
  page,
}) => {
  // Frappe sets the direction from the user's language, as for Arabic.
  await page.route(
    (url) => url.pathname === '/books',
    async (route) => {
      const response = await route.fetch();
      const body = (await response.text())
        .replace('dir="ltr"', 'dir="rtl"')
        .replace("layout_direction = 'ltr'", "layout_direction = 'rtl'");
      await route.fulfill({ response, body });
    }
  );
  await page.goto('/books');
  await waitForBooks(page);
  await expect(page.locator('#books-app')).toHaveAttribute('dir', 'rtl');

  await page.getByRole('button', { name: 'Menu' }).click();
  await expect(navSheet(page)).toBeVisible();
  await expect(navSheet(page)).toHaveCSS('direction', 'rtl');
});
