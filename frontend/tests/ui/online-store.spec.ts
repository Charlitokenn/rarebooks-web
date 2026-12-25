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
    // Empty, so Contact starts collapsed on a phone whatever ran before.
    phone: null,
    email: null,
    instagram_url: null,
    tiktok_url: null,
    facebook_url: null,
    contact_address: null,
    return_policy: null,
    offer_delivery: 0,
    delivery_fee: 0,
    delivery_fee_item: null,
    tiktok_pixel_id: null,
    meta_pixel_id: null,
    usd_rate: 0,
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

// covers: AC-12, AC-14, AC-18, AC-19
test('a manager sets the fee, contact links and policies, and copies the store address', async ({
  page,
  context,
}) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  await readyStore(page);

  const address = (await page.getByTestId('url-value').textContent())!.trim();
  expect(address).toMatch(/^https?:\/\//);
  await page.getByRole('button', { name: 'Copy', exact: true }).click();
  await expect(
    page.getByRole('button', { name: 'Copied', exact: true })
  ).toBeVisible();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(
    address
  );

  // A bad value shows its message at the field, before any save.
  await page.getByLabel('WhatsApp Number').fill('0712 345 678');
  await page.keyboard.press('Tab');
  await expect(page.getByText(/with its country code/)).toBeVisible();
  await page.getByLabel('WhatsApp Number').fill('+255 712 345 678');
  await page.keyboard.press('Tab');
  await expect(page.getByText(/with its country code/)).toHaveCount(0);

  // The item is asked for only once delivery has a fee.
  await expect(page.getByText('Bill Delivery Fee As')).toHaveCount(0);
  await page.getByLabel('Offer delivery').check();
  await page.getByLabel('Delivery Fee', { exact: true }).fill('5000');
  await page.keyboard.press('Tab');
  await expect(page.getByText('Bill Delivery Fee As')).toBeVisible();
  await page.getByLabel('Delivery Fee', { exact: true }).fill('0');
  await page.keyboard.press('Tab');
  await expect(page.getByText('Bill Delivery Fee As')).toHaveCount(0);

  await page.getByLabel('Instagram').fill('http://instagram.com/kilima');
  await page.getByLabel('Return Policy').fill('Returns within 7 days.');
  await page.keyboard.press('Tab');
  await save(page);
  await expect(page.getByText('Saved', { exact: true })).toBeVisible();
  // The screen shows what the server stored.
  await expect(page.getByLabel('WhatsApp Number')).toHaveValue('255712345678');
  await expect(page.getByLabel('Instagram')).toHaveValue(
    'https://instagram.com/kilima'
  );
});

// covers: spec 0046 AC-1, AC-2, AC-3
test('a manager pastes the pixel code of an ad network and its ID is kept', async ({
  page,
}) => {
  await readyStore(page);
  const tiktok = page.getByLabel('TikTok Pixel ID');
  const refused = page.getByText(
    /We couldn't find a pixel ID in TikTok Pixel ID/
  );
  await tiktok.fill('my pixel');
  await tiktok.blur();
  await expect(refused.first()).toBeVisible();

  await tiktok.fill(
    `<script>ttq.load('CABCDEFGHIJ123456789');\n ttq.page();</script>`
  );
  await page.getByLabel('Meta Pixel ID').fill('123456789012345');
  await page.getByLabel('Rate for 1 US Dollar').fill('2600');
  await page.getByLabel('Rate for 1 US Dollar').blur();
  await save(page);
  await expect(tiktok).toHaveValue('CABCDEFGHIJ123456789');
  await page.reload();
  await waitForBooks(page);
  await expect(tiktok).toHaveValue('CABCDEFGHIJ123456789');
  await expect(page.getByLabel('Meta Pixel ID')).toHaveValue('123456789012345');

  await updateSingle(page, SETTINGS, {
    tiktok_pixel_id: null,
    meta_pixel_id: null,
    usd_rate: 0,
  });
});

// covers: AC-19
test('a hosted store with no address yet says so, with nothing to copy or open', async ({
  page,
}) => {
  await page.route(
    (url) =>
      decodeURIComponent(url.pathname) ===
      `/api/v2/document/${SETTINGS}/${SETTINGS}`,
    async (route) => {
      const response = await route.fetch();
      const json = await response.json();
      json.data.store_url = '';
      await route.fulfill({ response, json });
    }
  );
  await page.reload();
  await waitForBooks(page);
  await expect(page.getByTestId('url-value')).toHaveText(
    'Your store address is not ready yet'
  );
  for (const name of ['Copy', 'Open']) {
    await expect(page.getByRole('button', { name, exact: true })).toHaveCount(
      0
    );
  }
});

// covers: AC-9
test('a refused banner keeps the saved one and says why', async ({ page }) => {
  await readyStore(page);
  await updateSingle(page, SETTINGS, { banner: null });
  await page.reload();
  await waitForBooks(page);
  const chosen = {
    name: 'banner.png',
    mimeType: 'image/png',
    buffer: Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg">${run}</svg>`),
  };
  await page.locator('[title="Banner"] input[type=file]').setInputFiles(chosen);
  await expect(page.locator('[title="Banner"] img')).toHaveAttribute(
    'src',
    /\/files\//
  );
  await save(page);
  await expect(
    page.getByText('The image could not be prepared for the online store.')
  ).toBeVisible();
  const banner = await page.evaluate(async (doctype) => {
    const path = [doctype, doctype].map(encodeURIComponent).join('/');
    const result = await fetch(`/api/v2/document/${path}`);
    return (await result.json()).data.banner;
  }, SETTINGS);
  expect(banner ?? '').toBe('');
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

    // Not a table column, so only the row editor can take it (AC-23).
    await page.getByText('Town shop', { exact: true }).click();
    await page.getByLabel('Opening Hours').fill('Mon to Sat, 8:00 to 18:00');
    await page.getByRole('button', { name: 'Done', exact: true }).click();

    // General holds the store address, so it starts open; empty sections start collapsed.
    await expect(
      page.getByRole('button', { name: 'Open', exact: true })
    ).toBeVisible();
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
    await page.getByText('Town shop', { exact: true }).click();
    await expect(page.getByLabel('Opening Hours')).toHaveValue(
      'Mon to Sat, 8:00 to 18:00'
    );
  });
});
