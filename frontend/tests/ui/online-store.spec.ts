import { expect, request, test, type Page } from '@playwright/test';
import { insertDocument, updateSingle } from './helpers/records';
import {
  useBooksSession,
  waitForBooks,
  withoutBootRights,
} from './helpers/session';

// The Online Store screen: its own route, sections and save (spec 0040).
useBooksSession('/books/online-store');

const SETTINGS = 'Books Store Settings';
const run = Date.now().toString(36);
let stores = 0;

/** A store with one pickup point and one payment option, switched off, so the screen only turns it on. */
async function readyStore(page: Page) {
  const location = await insertDocument(page, 'Books Location', {
    name: `Store Shelf ${run} ${++stores}`,
  });
  await updateSingle(page, SETTINGS, {
    store_enabled: 0,
    store_name: '',
    whatsapp_number: '',
    offer_delivery: 0,
    offer_pickup: 1,
    pickup_points: [
      {
        label: 'Town shop',
        address: 'Mkwepu Street',
        location: location.name,
      },
    ],
    payment_options: [
      {
        label: 'Lipa Namba',
        instructions: 'Lipa Namba 123456',
        payment_method: 'Cash',
      },
    ],
    pay_on_delivery: 0,
  });
  await page.reload();
  await waitForBooks(page);
}

async function save(page: Page) {
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await page.getByRole('button', { name: 'Yes', exact: true }).click();
}

// covers: AC-2, AC-3
test('a manager names the store and turns it on from its own screen', async ({
  page,
}) => {
  await readyStore(page);
  await expect(
    page.getByRole('heading', { name: 'Delivery and pickup' })
  ).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Payments' })).toBeVisible();

  await page.getByLabel('Store is on').check();
  await save(page);
  // The server names the missing field.
  await expect(page.getByText(/Store Name is needed/)).toBeVisible();
  await page.getByRole('button', { name: 'Okay', exact: true }).click();

  await page.getByLabel('Store Name').fill('Kilima Hardware');
  await page.getByLabel('WhatsApp Number').fill('255712345678');
  await page.keyboard.press('Tab');
  await save(page);
  await expect(page.getByText('Saved', { exact: true })).toBeVisible();
  // Saved on its own: no reload prompt as in the Settings dialog.
  await expect(page.getByText('Reload RareBooks?')).toHaveCount(0);
  await expect(page).toHaveURL(/\/books\/online-store$/);
});

// covers: AC-2
test('the sidebar offers the Online Store only to those who can read it', async ({
  page,
}) => {
  await expect(
    page.getByRole('link', { name: 'Online Store', exact: true })
  ).toBeVisible();
  await withoutBootRights(page, SETTINGS, ['read', 'write']);
  await page.goto('/books');
  await waitForBooks(page);
  await expect(
    page.getByRole('link', { name: 'Online Store', exact: true })
  ).toHaveCount(0);
});

// A tiny PNG, its bytes unique per run so no other File shares them.
function png(): Buffer {
  const pixel =
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==';
  return Buffer.concat([Buffer.from(pixel, 'base64'), Buffer.from(run)]);
}

async function savedLogo(page: Page): Promise<string> {
  return await page.evaluate(async (doctype) => {
    const path = [doctype, doctype].map(encodeURIComponent).join('/');
    const result = await fetch(`/api/v2/document/${path}`);
    return (await result.json()).data.logo;
  }, SETTINGS);
}

// covers: AC-9
test('an uploaded logo is saved as a public copy a signed out visitor can load', async ({
  page,
  baseURL,
}) => {
  await readyStore(page);
  await updateSingle(page, SETTINGS, { logo: null });
  await page.reload();
  await waitForBooks(page);

  await page
    .locator('[title="Logo"] input[type=file]')
    .setInputFiles({ name: 'logo.png', mimeType: 'image/png', buffer: png() });
  const preview = page.locator('[title="Logo"] img');
  await expect(preview).toHaveAttribute('src', /\/files\//);
  await save(page);
  await expect(page.getByText('Saved', { exact: true })).toBeVisible();

  const logo = await savedLogo(page);
  expect(logo).toMatch(/^\/files\//);
  // The screen keeps the server's answer, not the private upload.
  await expect(preview).toHaveAttribute('src', logo);

  const guest = await request.newContext({ baseURL });
  const response = await guest.get(logo);
  expect(response.status()).toBe(200);
  expect(response.headers()['content-type']).toContain('image/png');
  await guest.dispose();
});

test.describe('on a phone', () => {
  test.use({ viewport: { width: 375, height: 740 } });

  // covers: AC-2
  test('the screen fits at 375 px and opens a payment option in the row editor', async ({
    page,
  }) => {
    await readyStore(page);
    await expect(page.getByText('Lipa Namba', { exact: true })).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth
    );
    expect(overflow).toBeLessThanOrEqual(0);

    await page.getByText('Lipa Namba', { exact: true }).click();
    await expect(
      page.getByRole('textbox', { name: /^Instructions/ })
    ).toHaveValue('Lipa Namba 123456');
    await page.getByRole('button', { name: 'Done', exact: true }).click();

    // Empty sections start collapsed on a phone; opening them shows their fields.
    await page.getByRole('button', { name: 'General' }).click();
    await page.getByLabel('Store is on').check();
    await page.getByLabel('Store Name').fill('Kilima Hardware');
    await page.getByRole('button', { name: 'Contact' }).click();
    await page.getByLabel('WhatsApp Number').fill('255712345678');
    await page.keyboard.press('Tab');
    await page.getByRole('button', { name: 'Save', exact: true }).click();
    await expect(page.getByText('Saved', { exact: true })).toBeVisible();
    const after = await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth
    );
    expect(after).toBeLessThanOrEqual(0);
  });
});
