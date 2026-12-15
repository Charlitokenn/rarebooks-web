import { expect, test, type Page } from '@playwright/test';
import { serveFixture } from './helpers/fixture-server';

// The POS profile picker, the remembered pick and the header label (spec 0028 AC-3).
const url = serveFixture('pos');
const twoProfiles = () => `${url()}?profiles=two`;

async function openPOS(page: Page, address: string) {
  await page.goto(address);
  await page.waitForFunction(() => (window as any).posFixture);
  await page.evaluate(() => document.fonts.ready);
}

function picker(page: Page) {
  return page.getByRole('dialog', { name: 'Choose a POS profile' });
}

function profileButton(page: Page, name: string) {
  return picker(page).getByRole('button', { name: new RegExp(`^${name}`) });
}

test('one allowed profile opens straight on it, with no switch', async ({
  page,
}) => {
  await openPOS(page, url());

  await expect(picker(page)).toBeHidden();
  await expect(page.getByTestId('pos-profile-label')).toHaveText(
    'Default counter'
  );
  await expect(
    page.getByRole('button', { name: 'Switch profile' })
  ).toBeHidden();
});

test('several profiles ask for a pick, remembered on reload', async ({
  page,
}) => {
  await openPOS(page, twoProfiles());

  await expect(picker(page)).toBeVisible();
  await expect(profileButton(page, 'Front Counter')).toContainText(
    'POS Counter'
  );
  await expect(profileButton(page, 'Front Counter')).toContainText(
    'Shift open'
  );
  await expect(profileButton(page, 'Harbour Shop')).toContainText(
    'Harbour Store'
  );
  await expect(profileButton(page, 'Harbour Shop')).toContainText(
    'No open shift'
  );
  await page.screenshot({
    animations: 'disabled',
    path: test.info().outputPath('picker.png'),
  });

  await profileButton(page, 'Front Counter').click();
  await expect(picker(page)).toBeHidden();
  await expect(page.getByTestId('pos-profile-label')).toHaveText(
    'Front Counter'
  );
  await expect(page.getByText('No items yet')).toBeVisible();
  // The shift is the picked profile's.
  const shiftCalls = await page.evaluate(() =>
    (window as any).posCalls
      .filter(({ method }: any) => method.endsWith('get_open_shift'))
      .map(({ body }: any) => body)
  );
  expect(shiftCalls.at(-1)).toEqual({ pos_profile: 'Front Counter' });

  await openPOS(page, twoProfiles());
  await expect(page.getByTestId('pos-profile-label')).toHaveText(
    'Front Counter'
  );
  await expect(picker(page)).toBeHidden();
});

test('switching profile offers the others and keeps the pick', async ({
  page,
}) => {
  await openPOS(page, twoProfiles());
  await profileButton(page, 'Front Counter').click();
  await expect(page.getByTestId('pos-profile-label')).toHaveText(
    'Front Counter'
  );

  await page.getByRole('button', { name: 'Switch profile' }).click();
  await expect(picker(page)).toBeVisible();
  await expect(profileButton(page, 'Front Counter')).toHaveAttribute(
    'aria-current',
    'true'
  );
  await picker(page).getByRole('button', { name: 'Cancel' }).click();
  await expect(page.getByTestId('pos-profile-label')).toHaveText(
    'Front Counter'
  );

  await page.getByRole('button', { name: 'Switch profile' }).click();
  await profileButton(page, 'Harbour Shop').click();
  await expect(page.getByTestId('pos-profile-label')).toHaveText(
    'Harbour Shop'
  );

  await openPOS(page, twoProfiles());
  await expect(page.getByTestId('pos-profile-label')).toHaveText(
    'Harbour Shop'
  );
});

test('a sale in the cart stays put until it is held or cleared', async ({
  page,
}) => {
  await openPOS(page, twoProfiles());
  await profileButton(page, 'Front Counter').click();
  await expect(page.getByText('No items yet')).toBeVisible();
  await page.getByText('Organic Assam Tea', { exact: true }).click();
  await expect(page.getByText('No items yet')).toBeHidden();

  await page.getByRole('button', { name: 'Switch profile' }).click();

  await expect(
    page.getByText('Hold or clear this sale before you switch profile.')
  ).toBeVisible();
  await expect(picker(page)).toBeHidden();
});

test('a remembered profile no longer allowed asks again', async ({ page }) => {
  await page.goto(twoProfiles());
  await page.evaluate(() =>
    localStorage.setItem('books:pos-profile:', JSON.stringify('Closed Shop'))
  );

  await openPOS(page, twoProfiles());

  await expect(picker(page)).toBeVisible();
});

test.describe('on a phone', () => {
  test.use({
    viewport: { width: 390, height: 844 },
    isMobile: true,
    hasTouch: true,
  });

  test('the picker is a sheet and the menu switches profile', async ({
    page,
  }) => {
    await openPOS(page, twoProfiles());

    await expect(picker(page)).toBeVisible();
    const sheet = (await picker(page).boundingBox())!;
    expect(sheet.x).toBeGreaterThanOrEqual(0);
    expect(sheet.x + sheet.width).toBeLessThanOrEqual(390);
    await page.screenshot({
      animations: 'disabled',
      path: test.info().outputPath('picker-phone.png'),
    });
    await profileButton(page, 'Harbour Shop').click();

    await expect(page.getByTestId('pos-mobile-subtitle')).toContainText(
      'Harbour Shop'
    );
    await page.getByRole('button', { name: 'POS actions' }).click();
    await page.getByRole('menuitem', { name: 'Switch profile' }).click();
    await expect(picker(page)).toBeVisible();
  });
});
