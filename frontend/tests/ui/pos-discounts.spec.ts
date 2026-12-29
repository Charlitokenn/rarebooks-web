import { expect, test, type Page } from '@playwright/test';
import { serveFixture } from './helpers/fixture-server';

// covers: spec 0050 AC-1, AC-2, AC-3
const url = serveFixture('pos');
const tea = 'Organic Assam Tea';
const phone = {
  viewport: { width: 390, height: 844 },
  isMobile: true,
  hasTouch: true,
};

async function openPOS(page: Page) {
  await page.goto(url());
  await page.waitForFunction(() => (window as any).posFixture);
  await page.evaluate(() => (window as any).posFixture.useServerMaths());
  await page.evaluate(() => document.fonts.ready);
}

for (const layout of ['Classic', 'Modern']) {
  test.describe(`web, ${layout}`, () => {
    test.use({ viewport: { width: 1280, height: 800 } });

    test.beforeEach(async ({ page }) => {
      await openPOS(page);
      await page.evaluate(
        (modern) => (window as any).posFixture.setLayout(modern),
        layout === 'Modern'
      );
      await addTea(page);
    });

    test('a line discount is given, changed and removed in the dialog', async ({
      page,
    }) => {
      const cart = page.getByRole('complementary', { name: 'Cart' });
      const button = cart.getByRole('button', {
        name: `Add discount ${tea}`,
      });
      await button.click();

      const dialog = page.getByRole('dialog', { name: 'Discount' });
      const percent = dialog.getByRole('textbox', { name: 'Discount %' });
      await expect(percent).toBeFocused();
      await expect(dialog).toContainText('480');
      await dialog.getByRole('button', { name: '10%' }).click();
      await expect(dialog).toContainText('432');
      await expect(percent).toHaveValue(/^10/);
      await page.screenshot({ path: test.info().outputPath('dialog.png') });

      await dialog.getByRole('radio', { name: 'Amount' }).click();
      await expect(dialog).toContainText('432');
      await expect(dialog.getByRole('button', { name: '10%' })).toBeHidden();
      const amount = dialog.getByRole('textbox', {
        name: 'Amount off the whole line',
      });
      await amount.fill('50');
      await dialog.getByRole('button', { name: 'Done' }).click();
      await expect(dialog).toBeHidden();

      const given = cart.getByRole('button', { name: /50.* off/ });
      await expect(given).toBeVisible();
      await expect(cart.getByLabel('Order totals')).toContainText('430');
      await page.screenshot({ path: test.info().outputPath('cart.png') });

      await given.click();
      await dialog.getByRole('button', { name: 'Remove discount' }).click();
      await dialog.getByRole('button', { name: 'Done' }).click();
      await expect(button).toBeVisible();
      await expect(cart.getByLabel('Order totals')).toContainText('480');
    });

    test('a refused value stays in the field under its message', async ({
      page,
    }) => {
      const cart = page.getByRole('complementary', { name: 'Cart' });
      await cart.getByRole('button', { name: /^Add discount/ }).click();
      const dialog = page.getByRole('dialog', { name: 'Discount' });
      await dialog.getByRole('textbox', { name: 'Discount %' }).fill('150');
      await dialog.getByRole('button', { name: 'Done' }).click();
      await expect(dialog).toContainText(
        'Discount percent cannot be greater than 100.'
      );
      await expect(
        dialog.getByRole('textbox', { name: 'Discount %' })
      ).toHaveValue(/^150/);
      await dialog.getByRole('radio', { name: 'Amount' }).click();
      await dialog.getByRole('textbox').fill('481');
      await dialog.getByRole('textbox').press('Enter');
      await expect(dialog).toContainText('The discount cannot be more than');
      await dialog.getByRole('button', { name: 'Close' }).click();
      await expect(
        cart.getByRole('button', { name: /^Add discount/ })
      ).toBeVisible();
    });

    test('the button hides with each switch off', async ({ page }) => {
      const button = page.getByRole('button', { name: /^Add discount/ });
      await expect(button).toBeVisible();
      await setSwitch(page, 'profile', false);
      await expect(button).toBeHidden();
      await setSwitch(page, 'profile', true);
      await expect(button).toBeVisible();
      await setSwitch(page, 'feature', false);
      await expect(button).toBeHidden();
    });

    test('the opened row has no discount fields', async ({ page }) => {
      const cart = page.getByRole('complementary', { name: 'Cart' });
      await cart.getByRole('button', { name: tea }).first().click();
      await expect(cart.getByText('Rate', { exact: true })).toBeVisible();
      await expect(cart.getByText('Discount Percent')).toBeHidden();
      await expect(cart.getByText('Discount Amount')).toBeHidden();
    });
  });
}

test.describe('phone', () => {
  test.use(phone);

  test('a line discount is given, changed and removed in the line sheet', async ({
    page,
  }) => {
    await openPOS(page);
    await addTea(page);
    await page.getByRole('button', { name: /2 items/ }).click();
    const cart = page.getByRole('dialog', { name: 'Cart', exact: true });
    const button = cart.getByRole('button', { name: `Add discount ${tea}` });
    expect((await button.boundingBox())!.height).toBeGreaterThanOrEqual(32);
    await page.screenshot({ path: test.info().outputPath('cart.png') });
    await button.click();

    const line = page.getByRole('dialog', { name: tea });
    await line.getByRole('button', { name: '10%' }).click();
    await expect(line).toContainText('432');
    await page.screenshot({ path: test.info().outputPath('line.png') });
    await line.getByRole('button', { name: 'Done' }).click();

    await cart.getByRole('button', { name: `10% off ${tea}` }).click();
    await line.getByRole('radio', { name: 'Amount' }).click();
    await line
      .getByRole('textbox', { name: 'Amount off the whole line' })
      .fill('80');
    await line.getByRole('button', { name: 'Done' }).click();
    await expect(cart.getByRole('button', { name: /80.* off/ })).toBeVisible();
    await expect(cart).toContainText('400');
    await page.screenshot({ path: test.info().outputPath('given.png') });

    await cart.getByRole('button', { name: /80.* off/ }).click();
    await line.getByRole('button', { name: 'Remove discount' }).click();
    await line.getByRole('button', { name: 'Done' }).click();
    await expect(button).toBeVisible();
  });
});

/** Two of the tea, at 240 each. */
async function addTea(page: Page) {
  await page.evaluate(async () => {
    const { pos } = (window as any).posFixture;
    await pos.addItem(pos.items[0], 2);
  });
}

async function setSwitch(
  page: Page,
  name: 'feature' | 'profile',
  isOn: boolean
) {
  await page.evaluate(
    ([name, isOn]) => {
      const { pos, fyo } = (window as any).posFixture;
      if (name === 'feature') {
        fyo.singles.AccountingSettings.enable_discounting = isOn;
      } else {
        pos.permissions = { ...pos.permissions, canEditDiscount: isOn };
      }
    },
    [name, isOn] as const
  );
}
