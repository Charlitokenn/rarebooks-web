import { expect, test, type Page } from '@playwright/test';
import { useBooksSession, waitForBooks } from './helpers/session';
import { HELPERS, SIZES, closeStore, openStore } from './helpers/store';
import {
  bench,
  benchExecute,
  expectNoSidewaysScroll,
  site,
} from './helpers/subscription';

// Working online orders in Books (spec 0045). One order in each state is made before each test.
test.skip(!bench || !site, 'Requires an explicit Frappe test bench and site');

type State =
  | 'waiting'
  | 'on_delivery'
  | 'on_pickup'
  | 'paid'
  | 'ended'
  | 'expired'
  | 'fulfilled'
  | 'cancelled'
  | 'cancelled_paid';

let orders: Record<State, string>;

test.use({ serviceWorkers: 'block' });
test.beforeAll(async ({ request }) => {
  test.setTimeout(150_000);
  await openStore(request);
});
test.beforeEach(async () => {
  orders = JSON.parse(await benchExecute(`${HELPERS}.make_orders`));
});
test.afterAll(closeStore);
useBooksSession();

const method = (name: string) =>
  `**/api/method/frappe_books.store.fulfilment.${name}`;
// An Indian shop groups digits as 1,06,200, a Tanzanian one as 106,200.
const TOTAL = /1,?06,200/;
const dialog = (page: Page) => page.getByRole('dialog');
const button = (page: Page, name: string) =>
  page.getByRole('button', { name, exact: true });
const inDialog = (page: Page, name: string) =>
  dialog(page).getByRole('button', { name, exact: true });
const isPhone = (page: Page) => page.viewportSize()!.width < 640;

async function openOrder(page: Page, state: State) {
  await page.goto(`/books/edit/OnlineOrder/${orders[state]}`);
  await waitForBooks(page);
  await expect(button(page, 'Copy order link')).toBeVisible();
}

async function valuesOf(state: State) {
  return JSON.parse(
    await benchExecute(`${HELPERS}.order_values`, { args: [orders[state]] })
  );
}

/** Opens the menu that holds every action but the main one. */
async function openMenu(page: Page) {
  await page
    .locator('header')
    .getByRole('button', { name: /^(More actions|Actions|Menu|\.\.\.)$/ })
    .last()
    .click();
}

async function pickAction(page: Page, name: string) {
  await openMenu(page);
  await page
    .getByRole('menuitem', { name, exact: true })
    .or(dialog(page).getByRole('button', { name, exact: true }))
    .first()
    .click();
}

async function pickReason(page: Page, reason: string) {
  if (isPhone(page)) {
    await dialog(page).getByRole('button', { name: 'Pick a reason' }).click();
    await page.getByRole('option', { name: reason, exact: true }).click();
  } else {
    await dialog(page)
      .getByRole('combobox', { name: /^Reason/ })
      .click();
    await page.getByRole('option', { name: reason, exact: true }).click();
  }
}

// covers: AC-1, AC-3
test('the list opens on open orders, and search finds every state', async ({
  page,
}) => {
  await page.getByText('Sales', { exact: true }).click();
  await page.getByRole('link', { name: 'Online Orders', exact: true }).click();
  await expect(page).toHaveURL(/\/list\/OnlineOrder/);
  const row = (state: State) =>
    page
      .locator('[role="row"], a, li')
      .filter({ hasText: orders[state] })
      .first();
  for (const [state, label] of [
    ['waiting', 'Waiting for payment'],
    ['on_delivery', 'Pay on delivery'],
    ['on_pickup', 'Pay on pickup'],
    ['paid', 'Paid'],
    ['ended', 'Hold ended'],
  ] as const) {
    await expect(row(state)).toContainText(label);
  }
  await expect(page.getByText(orders.expired, { exact: true })).toHaveCount(0);
  await expect(button(page, 'New')).toHaveCount(0);

  // The expired order's buyer, by part of the phone.
  await page
    .getByRole('searchbox', { name: 'Search all orders' })
    .fill('33313');
  await expect(row('expired')).toContainText('Expired');
  await expect(page.getByText(orders.waiting, { exact: true })).toHaveCount(0);

  await page.getByRole('searchbox', { name: 'Search all orders' }).fill('');
  await expect(row('waiting')).toBeVisible();
  await expect(page.getByText(orders.expired, { exact: true })).toHaveCount(0);

  await button(page, '1 filter applied').click();
  await page.getByRole('button', { name: /^Clear/ }).click();
  await expect(row('cancelled_paid')).toContainText('Cancelled, was paid');
  await expect(row('fulfilled')).toContainText('Fulfilled');
});

for (const { name, viewport } of SIZES) {
  test.describe(name, () => {
    test.use({ viewport });

    // covers: AC-2, AC-4, AC-5, AC-6, AC-25, AC-26
    test('an order is marked paid, then not paid, and both show in its history', async ({
      page,
    }) => {
      await openOrder(page, 'waiting');
      await expectNoSidewaysScroll(page);
      await expect(page.getByText('Token', { exact: true })).toHaveCount(0);

      await button(page, 'Mark as paid').click();
      await expect(dialog(page)).toContainText(TOTAL);
      await expectNoSidewaysScroll(page);
      await dialog(page).getByLabel('Payment reference').fill('QX12AB');
      await inDialog(page, 'Mark as paid').click();
      await expect(dialog(page)).toHaveCount(0);
      const history = page.getByRole('region', { name: 'History' });
      await expect(history).toContainText('Marked as paid');
      await expect(history).toContainText('QX12AB');
      await expect(button(page, 'Fulfil')).toBeVisible();
      expect((await valuesOf('waiting')).is_paid).toBe(1);

      await pickAction(page, 'Mark as not paid');
      await inDialog(page, 'Mark as not paid').click();
      await expect(history).toContainText('Marked as not paid');
      await expect(button(page, 'Mark as paid')).toBeVisible();
    });

    // covers: AC-9, AC-22, AC-26
    test('a pay on delivery order is fulfilled with the money, and cancelling its invoice warns first', async ({
      page,
    }) => {
      await openOrder(page, 'on_delivery');
      await button(page, 'Fulfil').click();
      await expect(dialog(page)).toContainText('Browser town shelf');
      for (const answer of ['Yes, now', 'Not yet']) {
        await expect(
          dialog(page).getByRole('radio', { name: answer })
        ).not.toBeChecked();
      }

      await inDialog(page, 'Fulfil').click();
      await expect(dialog(page).getByRole('alert')).toHaveText(
        'Say whether you received the money.'
      );
      await dialog(page).getByRole('radio', { name: 'Yes, now' }).click();
      await expectNoSidewaysScroll(page);
      await inDialog(page, 'Fulfil').click();
      await expect(dialog(page)).toHaveCount(0);
      await expect(page.getByRole('region', { name: 'History' })).toContainText(
        'Fulfilled'
      );
      await expect(button(page, 'Fulfil')).toHaveCount(0);
      expect(await valuesOf('on_delivery')).toMatchObject({
        status: 'Fulfilled',
        is_paid: 1,
      });

      const invoice = await page.evaluate(async (order) => {
        const filters = JSON.stringify([['online_order', '=', order]]);
        const result = await fetch(
          `/api/v2/document/Books Sales Invoice?filters=${encodeURIComponent(filters)}`
        );
        return (await result.json()).data[0].name as string;
      }, orders.on_delivery);
      const link = isPhone(page)
        ? page.getByText(invoice, { exact: true })
        : page.getByLabel('Sales Invoice', { exact: true });
      await expect(link).toBeVisible();
      await page.goto(`/books/edit/SalesInvoice/${invoice}`);
      await pickAction(page, 'Cancel');
      await expect(dialog(page)).toContainText(
        `This also cancels online order ${orders.on_delivery}, and it can't be opened again.`
      );
      await dialog(page)
        .getByRole('button', { name: /^Cancel/ })
        .last()
        .click();
      await expect
        .poll(async () => (await valuesOf('on_delivery')).status)
        .toBe('Cancelled');
      await openOrder(page, 'on_delivery');
      await expect(page.locator('body')).toContainText('Sale cancelled');
    });

    // covers: AC-13, AC-26
    test('cancelling asks for a reason and warns about a paid order', async ({
      page,
    }) => {
      await openOrder(page, 'paid');
      await pickAction(page, 'Cancel order');
      await expect(dialog(page)).toContainText(
        /The buyer paid \D*1,?06,200\.00\. Give the money back yourself\. Books posts nothing for it\./
      );
      await inDialog(page, 'Cancel order').click();
      await expect(dialog(page).getByRole('alert').last()).toHaveText(
        'Pick a reason.'
      );
      await pickReason(page, 'Other');
      await inDialog(page, 'Cancel order').click();
      await expect(dialog(page).getByRole('alert').last()).toHaveText(
        'Write a note that says why.'
      );
      await dialog(page).getByLabel('Note').fill('Bought it in the shop');
      await inDialog(page, 'Cancel order').click();
      await expect(dialog(page)).toHaveCount(0);
      await expect(page.locator('body')).toContainText('Cancelled, was paid');
      expect(await valuesOf('paid')).toMatchObject({
        status: 'Cancelled',
        is_paid: 1,
        cancel_reason: 'Other',
        cancel_note: 'Bought it in the shop',
      });
    });

    // covers: AC-16, AC-26
    test('picked orders are cancelled together, and a paid one is skipped by name', async ({
      page,
    }) => {
      await page.goto('/books/list/OnlineOrder');
      await waitForBooks(page);
      await expect(page.getByText(orders.waiting)).toBeVisible();
      await button(page, 'Select').click();
      for (const state of ['waiting', 'on_delivery', 'paid'] as const) {
        await page.getByText(orders[state], { exact: true }).click();
      }
      await button(page, 'Cancel orders').click();
      await expectNoSidewaysScroll(page);
      await pickReason(page, 'Not paid');
      await inDialog(page, 'Cancel orders').click();
      await expect(dialog(page)).toContainText('2 orders cancelled.');
      await expect(dialog(page)).toContainText(
        `${orders.paid}: Paid. Open it to cancel.`
      );
      expect(await valuesOf('waiting')).toMatchObject({
        status: 'Cancelled',
        cancel_reason: 'Not paid',
      });
      expect((await valuesOf('paid')).status).toBe('Open');
    });
  });
}

// covers: AC-14
test('the buyer is one tap away, and the order link is copied', async ({
  page,
  context,
}) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  await openOrder(page, 'waiting');
  const whatsapp = page.getByRole('link', { name: 'WhatsApp' });
  await expect(whatsapp).toHaveAttribute(
    'href',
    /^https:\/\/wa\.me\/255713333318\?text=/
  );
  const text = decodeURIComponent(
    (await whatsapp.getAttribute('href'))!.split('text=')[1]
  );
  expect(text).toContain(`We have your order ${orders.waiting}`);
  await expect(page.getByRole('link', { name: 'Call' })).toHaveAttribute(
    'href',
    'tel:+255713333318'
  );
  await button(page, 'Copy order link').click();
  await expect(page.getByText('Link copied.')).toBeVisible();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toMatch(
    /\/order\/\w+$/
  );
});

// covers: AC-7, AC-8, AC-23
test('an ended hold is kept longer, and the order moves to another customer', async ({
  page,
}) => {
  await openOrder(page, 'expired');
  await pickAction(page, 'Keep longer');
  await expect
    .poll(async () => (await valuesOf('expired')).status)
    .toBe('Open');
  const history = page.getByRole('region', { name: 'History' });
  await expect(history).toContainText('Kept until');

  await pickAction(page, 'Change customer');
  const customer = dialog(page).getByRole('combobox');
  await customer.fill('Buyer 1 ');
  await page.getByRole('option', { name: /Buyer 1 Mushi/ }).click();
  await inDialog(page, 'Change customer').click();
  await expect(history).toContainText('Customer changed to Buyer 1 Mushi');
  expect((await valuesOf('expired')).party).toBe('Buyer 1 Mushi');
});

// covers: AC-15
test('an order somebody else just cancelled is not fulfilled, and is read again', async ({
  page,
}) => {
  await openOrder(page, 'paid');
  await button(page, 'Fulfil').click();
  const cancelled = await page.evaluate(async (name) => {
    const result = await fetch(
      '/api/method/frappe_books.store.fulfilment.cancel_order',
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-Frappe-CSRF-Token': (window as any).csrf_token,
        },
        body: JSON.stringify({ name, reason: 'Buyer asked', was_paid: true }),
      }
    );
    return result.ok;
  }, orders.paid);
  expect(cancelled).toBe(true);
  await inDialog(page, 'Fulfil').click();
  await expect(dialog(page)).toContainText(
    'This order was just cancelled. Check it again.'
  );
  await page.keyboard.press('Escape');
  await expect(button(page, 'Fulfil')).toHaveCount(0);
  await expect(page.locator('body')).toContainText('Cancelled, was paid');
});

// covers: AC-15
test('an answer that never comes back shows the order as it is now', async ({
  page,
}) => {
  await openOrder(page, 'paid');
  // The server does it, and the connection drops before the answer.
  await page.route(method('fulfil'), async (route) => {
    await route.fetch();
    await route.abort();
  });
  await button(page, 'Fulfil').click();
  await inDialog(page, 'Fulfil').click();
  await expect(dialog(page)).toContainText('No answer came back');
  await page.keyboard.press('Escape');
  await expect(button(page, 'Fulfil')).toHaveCount(0);
  await expect(page.getByRole('region', { name: 'History' })).toContainText(
    'Fulfilled'
  );
});

// covers: AC-15, AC-16
test('cancelling many with no answer reads the list again', async ({
  page,
}) => {
  await page.goto('/books/list/OnlineOrder');
  await waitForBooks(page);
  await button(page, 'Select').click();
  await page.getByText(orders.waiting, { exact: true }).click();
  await page.route(method('cancel_orders'), async (route) => {
    await route.fetch();
    await route.abort();
  });
  await button(page, 'Cancel orders').click();
  await pickReason(page, 'Not paid');
  await inDialog(page, 'Cancel orders').click();
  await expect(dialog(page)).toContainText('No answer came back');
  await expect(inDialog(page, 'Cancel orders')).toHaveCount(0);
  await page.keyboard.press('Escape');
  await expect(page.getByText(orders.waiting, { exact: true })).toHaveCount(0);
  await expect(button(page, 'Select')).toBeVisible();
  expect((await valuesOf('waiting')).status).toBe('Cancelled');
});

// covers: AC-12
test('short stock shows on the order and in the fulfil dialog, which stays open', async ({
  page,
}) => {
  await page.route(method('order_details'), async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    body.message.shortages = [
      {
        item: 'Workshop clamp',
        needed: '1',
        here: '0',
        location: 'Browser town shelf',
        elsewhere: 'Browser harbour shelf',
      },
    ];
    await route.fulfill({ response, json: body });
  });
  await openOrder(page, 'on_delivery');
  const text =
    'Workshop clamp: 0 of 1 at Browser town shelf. Browser harbour shelf has enough.';
  await expect(page.getByText(text)).toBeVisible();
  await button(page, 'Fulfil').click();
  await expect(dialog(page).getByText(text)).toBeVisible();

  await dialog(page)
    .getByRole('combobox', { name: /^Ship from/ })
    .click();
  await page.getByRole('option', { name: 'Browser harbour shelf' }).click();
  await dialog(page).getByRole('radio', { name: 'Not yet' }).click();
  await inDialog(page, 'Fulfil').click();
  await expect(dialog(page).getByRole('alert').last()).toContainText(
    'Workshop clamp: 0 of 1 at Browser harbour shelf.'
  );
  expect((await valuesOf('on_delivery')).status).toBe('Open');
});

// covers: AC-26
test('the list, an order and its dialogs are in Kiswahili on a phone', async ({
  page,
}) => {
  const setLanguage = (language: string) =>
    page.evaluate(async (language) => {
      const result = await fetch('/api/resource/User/Administrator', {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
          'X-Frappe-CSRF-Token': (window as any).csrf_token,
        },
        body: JSON.stringify({ language }),
      });
      return result.ok;
    }, language);
  await page.setViewportSize({ width: 375, height: 740 });
  expect(await setLanguage('sw')).toBe(true);
  try {
    await page.goto('/books/list/OnlineOrder');
    await expect(page.getByText('Inasubiri malipo')).toBeVisible();
    await expect(
      page.getByRole('searchbox', { name: 'Tafuta oda zote' })
    ).toBeVisible();

    await page.goto(`/books/edit/OnlineOrder/${orders.on_delivery}`);
    await button(page, 'Kamilisha').click();
    await expect(dialog(page)).toContainText('Je, umepokea pesa?');
    await dialog(page).getByRole('radio', { name: 'Ndiyo, sasa' }).click();
    for (const text of ['Safirisha kutoka', 'Imelipwa tarehe', 'Mteja']) {
      await expect(dialog(page)).toContainText(text);
    }
    await expectNoSidewaysScroll(page);
    await inDialog(page, 'Kamilisha').click();
    await expect(page.getByRole('region', { name: 'Historia' })).toContainText(
      'Imewekwa kuwa imelipwa'
    );
  } finally {
    await setLanguage('en');
  }
});

// covers: AC-1
test('a shop with no orders is told so', async ({ page }) => {
  await benchExecute(`${HELPERS}.remove_orders`);
  await page.route('**/api/v2/document/Books%20Online%20Order?**', (route) =>
    route.fulfill({ json: { data: [], has_next_page: false } })
  );
  await page.goto('/books/list/OnlineOrder');
  await expect(page.getByText('No online orders yet.')).toBeVisible();
});
