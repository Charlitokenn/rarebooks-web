import { expect, test, type Page } from '@playwright/test';
import { choose, setValue } from './helpers/filter-fixture';
import { insertDocument } from './helpers/records';
import { useBooksSession, waitForBooks } from './helpers/session';

// Bulk publish from the Item list (spec 0040 AC-8).
useBooksSession('/books/list/Item');

const run = Date.now().toString(36);
let batches = 0;

/** One item that sells and one that is only bought, newest first in the list. */
async function twoItems(page: Page) {
  const batch = `${run}-${++batches}`;
  const sold = `Store Hammer ${batch}`;
  const bought = `Store Cement ${batch}`;
  for (const [name, item_usage] of [
    [bought, 'Purchases'],
    [sold, 'Both'],
  ]) {
    await insertDocument(page, 'Books Item', {
      name,
      item_usage,
      rate: 100,
      income_account: 'Sales',
      expense_account: 'Cost of Goods Sold',
    });
  }
  await page.reload();
  await waitForBooks(page);
  return { sold, bought };
}

function row(page: Page, name: string) {
  return page.getByRole('row').filter({ hasText: name });
}

// covers: AC-7, AC-8
test('a manager publishes the selected items and sees the one that was skipped', async ({
  page,
}) => {
  const { sold, bought } = await twoItems(page);
  await expect(
    page.getByRole('columnheader', { name: 'Published' })
  ).toBeVisible();
  await expect(row(page, sold)).toContainText('Not published');

  await page.getByRole('button', { name: 'Select', exact: true }).click();
  for (const name of [sold, bought]) {
    await row(page, name).getByRole('checkbox').check();
  }
  await page.getByRole('button', { name: 'Online store', exact: true }).click();
  await page.getByRole('menuitem', { name: 'Publish on store' }).click();

  await expect(
    page.getByText('Published on the online store: 1', { exact: true })
  ).toBeVisible();
  const skipped = page.getByRole('dialog', {
    name: 'These items were skipped',
  });
  await expect(skipped).toContainText(
    `${bought}: Only items that are sold can be shown on the online store.`
  );
  await skipped.getByRole('button', { name: 'Okay', exact: true }).click();
  await expect(row(page, sold)).toContainText('Published');
  await expect(row(page, sold)).not.toContainText('Not published');
  await expect(row(page, bought)).toContainText('Not published');

  // The filter on the same field narrows the list to published items.
  await page.getByRole('button', { name: 'Filter', exact: true }).click();
  await page.getByRole('button', { name: 'Add a filter', exact: true }).click();
  await choose(page, 'Field', 'Show on online store');
  await setValue(page, 'Yes');
  await page.getByRole('button', { name: 'Apply', exact: true }).click();
  await expect(row(page, sold)).toBeVisible();
  await expect(row(page, bought)).toHaveCount(0);
});

// covers: AC-8
test('a refused call shows the message and keeps the selection to try again', async ({
  page,
}) => {
  const { sold } = await twoItems(page);
  const message = 'Choose at most 500 items at a time.';
  await page.route('**/frappe_books.store.items.set_published', (route) =>
    route.fulfill({
      status: 417,
      json: {
        exc_type: 'ValidationError',
        _server_messages: JSON.stringify([JSON.stringify({ message })]),
      },
    })
  );
  await page.getByRole('button', { name: 'Select', exact: true }).click();
  await row(page, sold).getByRole('checkbox').check();
  await page.getByRole('button', { name: 'Online store', exact: true }).click();
  await page.getByRole('menuitem', { name: 'Publish on store' }).click();

  await expect(page.getByText(message)).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(row(page, sold).getByRole('checkbox')).toBeChecked();
  await expect(row(page, sold)).toContainText('Not published');
});

// covers: AC-8
test('a lost connection still shows its message when the list cannot reload either', async ({
  page,
}) => {
  const { sold } = await twoItems(page);
  await page.getByRole('button', { name: 'Select', exact: true }).click();
  await row(page, sold).getByRole('checkbox').check();
  await page.route('**/api/**', (route) => route.abort());
  await page.getByRole('button', { name: 'Online store', exact: true }).click();
  await page.getByRole('menuitem', { name: 'Publish on store' }).click();

  await expect(page.getByRole('dialog')).toBeVisible();
  await page.unroute('**/api/**');
});

test.describe('on a phone', () => {
  test.use({ viewport: { width: 375, height: 740 }, hasTouch: true });

  // covers: AC-8
  test('the selection footer removes items from the store', async ({
    page,
  }) => {
    const { sold } = await twoItems(page);
    await page.getByRole('button', { name: 'Select', exact: true }).tap();
    await page.getByText(sold, { exact: true }).tap();
    await expect(page.getByText('1 selected')).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth
    );
    expect(overflow).toBeLessThanOrEqual(0);

    await page.getByRole('button', { name: 'Online store', exact: true }).tap();
    await page
      .getByRole('dialog', { name: 'Online store' })
      .getByRole('button', { name: 'Publish on store' })
      .tap();
    await expect(
      page.getByText('Published on the online store: 1', { exact: true })
    ).toBeVisible();

    await page.getByRole('button', { name: 'Select', exact: true }).tap();
    await page.getByText(sold, { exact: true }).tap();
    await page.getByRole('button', { name: 'Online store', exact: true }).tap();
    await page
      .getByRole('dialog', { name: 'Online store' })
      .getByRole('button', { name: 'Remove from store' })
      .tap();
    await expect(
      page.getByText('Removed from the online store: 1', { exact: true })
    ).toBeVisible();
  });
});

// covers: spec 0042 AC-4
test('a manager writes the store description of a published item', async ({
  page,
}) => {
  const item = await insertDocument(page, 'Books Item', {
    name: `Described ${Date.now()}`,
    show_in_store: 1,
  });
  const path = encodeURIComponent(item.name as string);
  await page.goto(`/books/edit/Item/${path}`);
  const box = page.getByRole('textbox', { name: 'Store description' });
  await box.fill('For buyers\nin two lines');
  await box.blur();
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await page.getByRole('button', { name: 'Yes', exact: true }).click();
  await expect
    .poll(async () => {
      const response = await page.request.get(
        `/api/resource/Books Item/${path}`
      );
      return (await response.json()).data.store_description;
    })
    .toBe('For buyers\nin two lines');
});
