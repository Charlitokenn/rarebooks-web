import { expect, test, type Page } from '@playwright/test';
import { serveFixture } from './helpers/fixture-server';

// covers: spec 0050 AC-1, AC-2, AC-3, AC-4, AC-13, AC-14, AC-15, AC-19, AC-25,
// AC-28, AC-30, AC-31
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

    test('a cart above the maximum amount warns and blocks Pay until the discount is lowered', async ({
      page,
    }) => {
      const cart = page.getByRole('complementary', { name: 'Cart' });
      const pay = cart.getByRole('button', { name: /^Pay/ });
      await setLimits(page, { maxAmount: 50 });
      await giveSaleDiscount(page, 10);
      await expect(pay).toBeEnabled();

      await addTea(page);
      const warning = cart.getByRole('status').filter({
        hasText: 'The discounts on this sale come to 96. The maximum is 50.',
      });
      await expect(warning).toBeVisible();
      await expect(pay).toBeDisabled();
      await page.keyboard.press('ControlOrMeta+Shift+KeyP');
      await expect(page.getByRole('dialog')).toBeHidden();
      await page.screenshot({ path: test.info().outputPath('warning.png') });

      // A lower discount is applied though it is still above the maximum.
      await cart.getByRole('button', { name: /^Sale discount/ }).click();
      const dialog = page.getByRole('dialog', { name: 'Sale discount' });
      await expect(dialog).toContainText(/You can take off up to .*50\.00\./);
      const percent = dialog.getByRole('textbox', { name: 'Discount %' });
      await percent.fill('12');
      await percent.press('Enter');
      await expect(dialog).toContainText(/cannot be more than .*50\.00\./);
      await page.screenshot({ path: test.info().outputPath('sheet.png') });
      await percent.fill('8');
      await percent.press('Enter');
      await dialog.getByRole('button', { name: 'Done' }).click();
      await expect(cart.getByRole('status')).toContainText('come to 76.8.');
      await expect(pay).toBeDisabled();

      await cart.getByRole('button', { name: /^Sale discount/ }).click();
      await dialog.getByRole('button', { name: 'Remove discount' }).click();
      await dialog.getByRole('button', { name: 'Done' }).click();
      await expect(cart.getByRole('status')).toBeEmpty();
      await pay.click();
      await expect(page.getByRole('dialog')).toBeVisible();
    });

    test('a cart that shrinks past the maximum percent warns and blocks Pay', async ({
      page,
    }) => {
      const cart = page.getByRole('complementary', { name: 'Cart' });
      await setLimits(page, { maxPercent: 10 });
      await giveSaleDiscount(page, 0, 48);
      await expect(cart.getByRole('button', { name: /^Pay/ })).toBeEnabled();
      await page.evaluate(() =>
        (window as any).posFixture.pos.sinvDoc.items[0].set('quantity', 1)
      );
      await expect(cart.getByRole('status')).toContainText(
        'above the maximum of 10%, which is 24.'
      );
      await expect(cart.getByRole('button', { name: /^Pay/ })).toBeDisabled();
    });

    test('a line sheet offers only what the other discounts leave', async ({
      page,
    }) => {
      const cart = page.getByRole('complementary', { name: 'Cart' });
      await setLimits(page, { maxAmount: 60 });
      await page.evaluate(async () => {
        const { pos } = (window as any).posFixture;
        await pos.addItem(pos.items[2], 1);
        await pos.sinvDoc.items[1].set('item_discount_percent', 10);
        await pos.sinvDoc.preview();
      });
      // The mug is 510, so its 10% leaves 9 of the 60.
      await cart.getByRole('button', { name: `Add discount ${tea}` }).click();
      const dialog = page.getByRole('dialog', { name: 'Discount' });
      await expect(dialog).toContainText(/up to .*9\.00\./);
      await expect(dialog.getByRole('button', { name: '5%' })).toBeHidden();
    });

    test('a line discount that a rule takes over can only be removed', async ({
      page,
    }) => {
      const cart = page.getByRole('complementary', { name: 'Cart' });
      await cart.getByRole('button', { name: `Add discount ${tea}` }).click();
      const dialog = page.getByRole('dialog', { name: 'Discount' });
      await dialog.getByRole('button', { name: '10%' }).click();
      await expect(dialog).toContainText('432');
      await dialog.getByRole('button', { name: 'Done' }).click();
      await setLimits(page, { hasRateRule: true, maxAmount: 20 });
      await expect(cart.getByRole('status')).toContainText('come to 48.');

      await cart.getByRole('button', { name: `10% off ${tea}` }).click();
      await expect(dialog.getByRole('textbox')).toBeHidden();
      await expect(dialog.getByRole('button', { name: '5%' })).toBeHidden();
      await page.screenshot({ path: test.info().outputPath('ruled.png') });
      await dialog.getByRole('button', { name: 'Remove discount' }).click();
      await dialog.getByRole('button', { name: 'Done' }).click();
      await expect(cart.getByRole('status')).toBeEmpty();
      await expect(cart.getByRole('button', { name: /off/ })).toBeHidden();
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

    test('Escape in the coupon dialog brings back an amount, with None still to clear it', async ({
      page,
    }) => {
      const cart = page.getByRole('complementary', { name: 'Cart' });
      await giveSaleDiscount(page, 0, 30);
      await cart.getByRole('button', { name: 'Coupon' }).click();
      const coupons = page.getByRole('dialog', { name: 'Coupon code' });
      await coupons.getByRole('combobox').fill('FOSS');
      await page.getByRole('option', { name: 'FOSSCLUB' }).click();
      await expect(page.locator('aside dl')).toContainText('456.00');
      await coupons.getByRole('button', { name: 'Done' }).focus();
      await page.keyboard.press('Escape');
      await expect(coupons).toBeHidden();
      await expect(cart.getByLabel('Order totals')).toContainText('450.00');

      await cart.getByRole('button', { name: /^Sale discount: .*30/ }).click();
      const dialog = page.getByRole('dialog', { name: 'Sale discount' });
      await dialog.getByRole('radio', { name: '%' }).click();
      // Switching alone keeps the amount.
      await expect(dialog).toContainText('450.00');
      await dialog.getByRole('button', { name: 'None' }).click();
      await expect(dialog).toContainText('480.00');
      await expect(
        dialog.getByRole('button', { name: 'Remove discount' })
      ).toBeHidden();
    });

    test('the keyboard alone gives a discount, and focus returns to its button', async ({
      page,
    }) => {
      const cart = page.getByRole('complementary', { name: 'Cart' });
      await cart.getByRole('button', { name: `Add discount ${tea}` }).focus();
      await page.keyboard.press('Enter');
      const dialog = page.getByRole('dialog', { name: 'Discount' });
      await expect(
        dialog.getByRole('textbox', { name: 'Discount %' })
      ).toBeFocused();

      await page.keyboard.type('150');
      await page.keyboard.press('Enter');
      await expect(dialog.getByRole('alert')).toHaveText(
        'Discount percent cannot be greater than 100.'
      );
      await dialog.getByRole('textbox').focus();
      await page.keyboard.press('ControlOrMeta+A');
      await page.keyboard.type('10');
      await page.keyboard.press('Enter');
      await expect(dialog).toContainText('432.00');
      await page.keyboard.press('Escape');
      await expect(dialog).toBeHidden();
      await expect(
        cart.getByRole('button', { name: `10% off ${tea}` })
      ).toBeFocused();
    });

    test('Enter presses the button in the sheet that has the focus', async ({
      page,
    }) => {
      const cart = page.getByRole('complementary', { name: 'Cart' });
      await cart.getByRole('button', { name: `Add discount ${tea}` }).click();
      const dialog = page.getByRole('dialog', { name: 'Discount' });
      const quickPick = dialog.getByRole('button', { name: '10%', exact: true });
      const none = dialog.getByRole('button', { name: 'None', exact: true });

      await quickPick.press('Enter');
      await expect(quickPick).toHaveAttribute('aria-pressed', 'true');
      await expect(dialog).toContainText('432.00');
      await none.press('Enter');
      await expect(none).toHaveAttribute('aria-pressed', 'true');

      await quickPick.press('Enter');
      const remove = dialog.getByRole('button', { name: 'Remove discount' });
      await remove.press('Enter');
      await expect(remove).toBeHidden();
      await expect(none).toHaveAttribute('aria-pressed', 'true');
    });

    test('the open sheet holds back the quantity keys', async ({ page }) => {
      const cart = page.getByRole('complementary', { name: 'Cart' });
      const getQuantity = () =>
        page.evaluate(
          () => (window as any).posFixture.pos.sinvDoc.items[0].quantity
        );
      const typeQuantity = async (digit: number) => {
        await page.keyboard.down('q');
        await page.keyboard.press(`Digit${digit}`);
        await page.keyboard.up('q');
      };
      // The app adds these when it shows the POS, which the fixture skips.
      await page.evaluate(() => {
        (window as any).posFixture.pos.addQuickQtyListeners();
        (document.activeElement as HTMLElement | null)?.blur();
      });
      await typeQuantity(3);
      await expect.poll(getQuantity).toBe(3);

      await cart.getByRole('button', { name: 'Add sale discount' }).click();
      const dialog = page.getByRole('dialog', { name: 'Sale discount' });
      await dialog.getByRole('button', { name: '10%' }).click();
      await expect(dialog).toContainText('648.00');
      await dialog.getByRole('button', { name: 'Done' }).focus();
      await typeQuantity(5);
      expect(await getQuantity()).toBe(3);
    });

    for (const [action, key] of [
      ['Pay', 'KeyP'],
      ['saved orders', 'KeyH'],
    ]) {
      test(`the open sheet holds back the ${action} shortcut`, async ({
        page,
      }) => {
        const cart = page.getByRole('complementary', { name: 'Cart' });
        await cart.getByRole('button', { name: 'Add sale discount' }).click();
        const dialog = page.getByRole('dialog', { name: 'Sale discount' });
        await expect(dialog.getByRole('textbox')).toBeFocused();

        await page.keyboard.press(`ControlOrMeta+Shift+${key}`);

        // The other dialog would open over it, and hide both from a screen reader.
        await expect(
          page.getByRole('dialog', { includeHidden: true })
        ).toHaveCount(1);
        await expect(dialog).toBeVisible();
      });
    }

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

  test('a cart above the maximum amount warns above Pay until the discount goes', async ({
    page,
  }) => {
    await openPOS(page);
    await addTea(page);
    await setLimits(page, { maxAmount: 50 });
    await giveSaleDiscount(page, 10);
    await addTea(page);
    await page.getByRole('button', { name: /4 items/ }).click();
    const cart = page.getByRole('dialog', { name: 'Cart', exact: true });
    const warning = cart.getByRole('status');
    const pay = cart.getByRole('button', { name: /^Pay/ });
    await expect(warning).toContainText('come to 96. The maximum is 50.');
    await expect(pay).toBeDisabled();
    await settled(page);
    await page.screenshot({ path: test.info().outputPath('warning.png') });

    await cart.getByRole('button', { name: /^Sale discount/ }).click();
    const sheet = page.getByRole('dialog', { name: 'Sale discount' });
    await expect(sheet).toContainText(/up to .*50\.00\./);
    await expect(sheet.getByRole('button', { name: '5%' })).toBeVisible();
    await expect(sheet.getByRole('button', { name: '10%' })).toBeHidden();
    await settled(page);
    await page.screenshot({ path: test.info().outputPath('sheet.png') });
    await sheet.getByRole('button', { name: 'Remove discount' }).click();
    await sheet.getByRole('button', { name: 'Done' }).click();
    await expect(warning).toBeEmpty();
    await expect(pay).toBeEnabled();
  });

  test('a line discount that a rule takes over can only be removed, and then paid', async ({
    page,
  }) => {
    await openPOS(page);
    await addTea(page);
    await page.evaluate(async () => {
      const { pos } = (window as any).posFixture;
      await pos.sinvDoc.items[0].set('item_discount_percent', 10);
    });
    await setLimits(page, { hasRateRule: true, maxAmount: 20 });
    await page.getByRole('button', { name: /2 items/ }).click();
    const cart = page.getByRole('dialog', { name: 'Cart', exact: true });
    await expect(cart.getByRole('status')).toContainText('come to 48.');

    await cart.getByRole('button', { name: `10% off ${tea}` }).click();
    const line = page.getByRole('dialog', { name: tea });
    await expect(line.getByRole('button', { name: '5%' })).toBeHidden();
    await settled(page);
    await page.screenshot({ path: test.info().outputPath('ruled.png') });
    await line.getByRole('button', { name: 'Remove discount' }).click();
    await expect(
      line.getByRole('button', { name: 'Remove discount' })
    ).toBeHidden();
    await settled(page);
    await page.screenshot({ path: test.info().outputPath('removed.png') });
    await line.getByRole('button', { name: 'Done' }).click();
    await expect(line).toBeHidden();
    await expect(cart.getByRole('status')).toBeEmpty();
    await expect(cart.getByRole('button', { name: /^Pay/ })).toBeEnabled();
  });

  // covers: spec 0050 AC-21
  test('a long translated quick pick shows its whole label', async ({
    page,
  }) => {
    await openPOS(page);
    await page.evaluate(() =>
      (window as any).posFixture.useTranslations({ None: 'Hakuna' })
    );
    await addTea(page);
    await page.getByRole('button', { name: /2 items/ }).click();
    const cart = page.getByRole('dialog', { name: 'Cart', exact: true });

    for (const [button, title] of [
      [`Add discount ${tea}`, tea],
      ['Add sale discount', 'Sale discount'],
    ]) {
      await cart.getByRole('button', { name: button }).click();
      const sheet = page.getByRole('dialog', { name: title });
      const picks = sheet.getByRole('group', { name: 'Quick discounts' });
      await expect(picks.getByRole('button', { name: 'Hakuna' })).toBeVisible();
      for (const width of [360, 390, 430]) {
        await page.setViewportSize({ width, height: 844 });
        await settled(page);
        const { cut, rows } = await picks.evaluate((group) => ({
          cut: [...group.querySelectorAll('*')]
            .filter((element) => element.scrollWidth > element.clientWidth)
            .filter(
              (element) => getComputedStyle(element).overflow !== 'visible'
            )
            .map((element) => element.textContent?.trim()),
          rows: new Set(
            [...group.children].map((pick) => pick.getBoundingClientRect().top)
          ).size,
        }));
        expect.soft({ width, title, cut, rows }).toEqual({
          width,
          title,
          cut: [],
          rows: 1,
        });
        await page.screenshot({
          path: test.info().outputPath(`${title}-${width}.png`),
        });
      }
      await sheet.getByRole('button', { name: 'Done' }).click();
    }
  });
});

/** Sets what the server allows, and previews the sale with it. */
async function setLimits(
  page: Page,
  limits: { maxPercent?: number; maxAmount?: number; hasRateRule?: boolean }
) {
  await page.evaluate(async (limits) => {
    const { pos, useServerMaths } = (window as any).posFixture;
    useServerMaths(limits);
    pos.permissions = {
      ...pos.permissions,
      maxDiscountPercent: limits.maxPercent ?? 0,
    };
    await pos.sinvDoc.preview();
  }, limits);
}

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
