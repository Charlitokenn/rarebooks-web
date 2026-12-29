import { expect, test, type Page } from '@playwright/test';
import { serveFixture } from './helpers/fixture-server';

// covers: spec 0050 AC-1, AC-2, AC-3, AC-4, AC-13, AC-14, AC-15, AC-19, AC-25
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

    test('a maximum limits the quick picks and what can be typed', async ({
      page,
    }) => {
      await page.evaluate(() => {
        const { pos } = (window as any).posFixture;
        pos.permissions = { ...pos.permissions, maxDiscountPercent: 10 };
      });
      const cart = page.getByRole('complementary', { name: 'Cart' });
      await cart.getByRole('button', { name: 'Add sale discount' }).click();
      const dialog = page.getByRole('dialog', { name: 'Sale discount' });
      await expect(dialog).toContainText('The maximum discount is 10%.');
      await expect(dialog.getByRole('button', { name: '10%' })).toBeVisible();
      await expect(dialog.getByRole('button', { name: '15%' })).toBeHidden();
      await dialog.getByRole('radio', { name: 'Amount' }).click();
      await dialog.getByRole('textbox').fill('49');
      await dialog.getByRole('button', { name: 'Done' }).click();
      await expect(dialog).toContainText(/cannot be more than .*48\.00\./);
      await page.screenshot({ path: test.info().outputPath('maximum.png') });
      await dialog.getByRole('textbox').fill('48');
      await dialog.getByRole('button', { name: 'Done' }).click();
      await expect(cart.getByLabel('Order totals')).toContainText('432.00');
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

    test('a sale discount is given, changed and removed in the dialog', async ({
      page,
    }) => {
      const cart = page.getByRole('complementary', { name: 'Cart' });
      const totals = cart.getByLabel('Order totals');
      await cart.getByRole('button', { name: 'Add sale discount' }).click();

      const dialog = page.getByRole('dialog', { name: 'Sale discount' });
      await expect(
        dialog.getByRole('textbox', { name: 'Discount %' })
      ).toBeFocused();
      await dialog.getByRole('button', { name: '10%' }).click();
      await expect(dialog).toContainText('48.00');
      await expect(dialog).toContainText('432.00');
      await page.screenshot({ path: test.info().outputPath('dialog.png') });
      await dialog.getByRole('button', { name: 'Done' }).click();
      const given = cart.getByRole('button', {
        name: /^Sale discount: 10% off/,
      });
      await expect(given).toContainText('48.00');
      await expect(totals).toContainText('432.00');
      await expect(
        cart.getByRole('button', { name: `Add discount ${tea}` })
      ).toBeHidden();
      await page.screenshot({ path: test.info().outputPath('cart.png') });

      // A percent follows the cart, and an amount stays.
      await addTea(page);
      await expect(totals).toContainText('864.00');
      await given.click();
      await dialog.getByRole('radio', { name: 'Amount' }).click();
      await dialog
        .getByRole('textbox', { name: 'Amount off the whole sale' })
        .fill('60');
      await dialog.getByRole('button', { name: 'Done' }).click();
      await expect(
        cart.getByRole('button', { name: /^Sale discount: .*60\.00 off$/ })
      ).toBeVisible();
      await expect(totals).toContainText('900.00');

      await cart.getByRole('button', { name: /^Sale discount/ }).click();
      await dialog.getByRole('button', { name: 'Remove discount' }).click();
      await dialog.getByRole('button', { name: 'Done' }).click();
      await expect(
        cart.getByRole('button', { name: 'Add sale discount' })
      ).toBeEnabled();
      await expect(totals).toContainText('960.00');
      await expect(
        page.getByText('so the sale discount was removed')
      ).toBeHidden();
    });

    test('an item discount blocks a sale discount and says why', async ({
      page,
    }) => {
      const cart = page.getByRole('complementary', { name: 'Cart' });
      await cart.getByRole('button', { name: `Add discount ${tea}` }).click();
      const dialog = page.getByRole('dialog', { name: 'Discount' });
      await dialog.getByRole('button', { name: '10%' }).click();
      await dialog.getByRole('button', { name: 'Done' }).click();
      const control = cart.getByRole('button', { name: 'Add sale discount' });
      await expect(control).toBeDisabled();
      await expect(control).toHaveAccessibleDescription(
        'Remove the item discounts first.'
      );
      await page.screenshot({ path: test.info().outputPath('blocked.png') });
    });

    test('a coupon takes the sale discount off, and Cancel brings it back', async ({
      page,
    }) => {
      const cart = page.getByRole('complementary', { name: 'Cart' });
      await giveSaleDiscount(page, 10);
      const given = cart.getByRole('button', {
        name: /^Sale discount: 10% off/,
      });
      await expect(given).toBeVisible();

      await cart.getByRole('button', { name: 'Coupon' }).click();
      const dialog = page.getByRole('dialog', { name: 'Coupon code' });
      await dialog.getByRole('combobox').fill('FOSS');
      await page.getByRole('option', { name: 'FOSSCLUB' }).click();
      await expect(
        page.getByText(
          'A pricing rule or coupon now applies, so the sale discount was removed.'
        )
      ).toBeVisible();
      // The open dialog hides the cart from its role.
      await expect(page.locator('aside dl')).toContainText('456.00');
      await dialog.getByRole('button', { name: 'Cancel' }).click();
      await expect(given).toBeVisible();
      await expect(cart.getByLabel('Order totals')).toContainText('432.00');
    });

    test('an amount above what is left comes off with a message', async ({
      page,
    }) => {
      const cart = page.getByRole('complementary', { name: 'Cart' });
      await giveSaleDiscount(page, 0, 300);
      await expect(cart.getByLabel('Order totals')).toContainText('180.00');
      await page.evaluate(async () => {
        const { pos } = (window as any).posFixture;
        await pos.sinvDoc.items[0].set('quantity', 1);
      });
      await expect(
        page.getByText(
          'The sale discount was more than the sale, so it was removed.'
        )
      ).toBeVisible();
      await expect(cart.getByLabel('Order totals')).toContainText('240.00');
    });

    test('a sale discount that is no longer allowed can only be removed', async ({
      page,
    }) => {
      const cart = page.getByRole('complementary', { name: 'Cart' });
      await expect(
        cart.getByRole('button', { name: 'Add sale discount' })
      ).toBeVisible();
      await setSwitch(page, 'profile', false);
      await expect(
        cart.getByRole('button', { name: 'Add sale discount' })
      ).toBeHidden();
      await giveSaleDiscount(page, 10);
      await cart.getByRole('button', { name: /^Sale discount/ }).click();
      const dialog = page.getByRole('dialog', { name: 'Sale discount' });
      await expect(dialog.getByRole('textbox')).toBeHidden();
      await expect(dialog.getByRole('button', { name: '10%' })).toBeHidden();
      await dialog.getByRole('button', { name: 'Remove discount' }).click();
      await dialog.getByRole('button', { name: 'Done' }).click();
      await expect(
        cart.getByRole('button', { name: /sale discount/i })
      ).toBeHidden();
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
    await settled(page);
    await page.screenshot({ path: test.info().outputPath('cart.png') });
    await button.click();

    const line = page.getByRole('dialog', { name: tea });
    await line.getByRole('button', { name: '10%' }).click();
    await expect(line).toContainText('432');
    await settled(page);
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
    await settled(page);
    await page.screenshot({ path: test.info().outputPath('given.png') });

    await cart.getByRole('button', { name: /80.* off/ }).click();
    await line.getByRole('button', { name: 'Remove discount' }).click();
    await line.getByRole('button', { name: 'Done' }).click();
    await expect(button).toBeVisible();
  });

  test('a sale discount is given and removed from the cart totals', async ({
    page,
  }) => {
    await openPOS(page);
    await addTea(page);
    await page.getByRole('button', { name: /2 items/ }).click();
    const cart = page.getByRole('dialog', { name: 'Cart', exact: true });
    const add = cart.getByRole('button', { name: 'Add sale discount' });
    expect((await add.boundingBox())!.height).toBeGreaterThanOrEqual(32);
    await settled(page);
    await page.screenshot({ path: test.info().outputPath('cart.png') });
    await add.click();

    const sheet = page.getByRole('dialog', { name: 'Sale discount' });
    await sheet.getByRole('button', { name: '10%' }).click();
    await expect(sheet).toContainText('432.00');
    await settled(page);
    await page.screenshot({ path: test.info().outputPath('sheet.png') });
    await sheet.getByRole('button', { name: 'Done' }).click();

    const given = cart.getByRole('button', { name: 'Sale discount: 10% off' });
    await expect(given).toBeVisible();
    await expect(cart).toContainText('48.00');
    await settled(page);
    await page.screenshot({ path: test.info().outputPath('given.png') });

    await cart.getByRole('button', { name: tea, exact: true }).click();
    const line = page.getByRole('dialog', { name: tea });
    await expect(line).toContainText(
      'Remove the sale discount to discount one item.'
    );
    await expect(line.getByRole('button', { name: '10%' })).toBeHidden();
    await settled(page);
    await page.screenshot({ path: test.info().outputPath('line.png') });
    await line.getByRole('button', { name: 'Done' }).click();

    await given.click();
    await sheet.getByRole('button', { name: 'Remove discount' }).click();
    await sheet.getByRole('button', { name: 'Done' }).click();
    await expect(add).toBeEnabled();
    await expect(cart).toContainText('480.00');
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

/** Gives the open sale a discount without its sheet: a percent, or an amount. */
async function giveSaleDiscount(page: Page, percent: number, amount = 0) {
  await page.evaluate(
    async ([percent, amount]) => {
      const { pos, fyo } = (window as any).posFixture;
      await pos.saleDiscount.set(
        amount
          ? { type: 'Amount', value: fyo.pesa(amount) }
          : { type: 'Percent', value: percent }
      );
    },
    [percent, amount] as const
  );
}

/** Waits until sheets stop sliding, so a picture shows them in place. */
async function settled(page: Page) {
  await page.waitForFunction(() =>
    document.getAnimations().every(({ playState }) => playState !== 'running')
  );
  await page.waitForTimeout(400);
}
