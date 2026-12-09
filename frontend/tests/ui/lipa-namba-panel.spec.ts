import { expect, test, type Page, type Route } from '@playwright/test';
import { crc32, deflateSync } from 'node:zlib';
import { useBooksSession, waitForBooks } from './helpers/session';
import {
  bench,
  benchExecute,
  expectNoSidewaysScroll,
  setPhase,
  site,
} from './helpers/subscription';

// The Lipa Namba panel of spec 0035 on a locked Tanzanian site, at 375px and 1280px (AC-14).
// The server side of the block is proved in frappe_books/tests/test_subscription_lipa_namba.py; here
// `get_subscription` answers with a made up block (never the real numbers, AC-5) and the cached image is
// served from this file, so the test checks what /books does with that answer.
test.skip(!bench || !site, 'Requires an explicit Frappe test bench and site');
useBooksSession();

test.afterAll(() =>
  benchExecute('frappe_books.tests.subscription.unlock_self_hosted_site')
);

const LAYOUTS = [
  { name: 'phone', use: { viewport: { width: 375, height: 740 } } },
  { name: 'desktop', use: { viewport: { width: 1280, height: 900 } } },
];

const IMAGE_URL = '/files/books-lipa-namba-0123456789ab.png';
const NUMBER = '12345678';
const ACCOUNT = 'LIPA DUKA LA MFANO';
const WHATSAPP_URL = `https://wa.me/255700000001?text=${encodeURIComponent(
  'I paid TZS 120,000 by Lipa Namba for shop.example.com. My confirmation message:'
)}`;
// The line after paying: read only says unlock, a subscription that exists says renew, else activate (AC-2).
const INSTRUCTION = {
  unlock: {
    en: 'After paying, send us your confirmation message so we can unlock your books.',
    sw: 'Baada ya kulipa, tutumie ujumbe wako wa uthibitisho ili tufungue vitabu vyako.',
  },
  renew: {
    en: 'After paying, send us your confirmation message so we can renew your subscription.',
    sw: 'Baada ya kulipa, tutumie ujumbe wako wa uthibitisho ili tuongeze muda wa usajili wako.',
  },
  activate: {
    en: 'After paying, send us your confirmation message so we can activate your subscription.',
    sw: 'Baada ya kulipa, tutumie ujumbe wako wa uthibitisho ili tuwezeshe usajili wako.',
  },
};
const BILLING_DOWN = "Couldn't reach billing. Try again.";

/** A tall, valid PNG, so the 70% height cap has something to cut. */
function tallPng(width = 300, height = 1500): Buffer {
  const chunk = (type: string, data: Buffer) => {
    const length = Buffer.alloc(4);
    length.writeUInt32BE(data.length);
    const body = Buffer.concat([Buffer.from(type, 'ascii'), data]);
    const sum = Buffer.alloc(4);
    sum.writeUInt32BE(crc32(body));
    return Buffer.concat([length, body, sum]);
  };
  const header = Buffer.alloc(13);
  header.writeUInt32BE(width, 0);
  header.writeUInt32BE(height, 4);
  header.set([8, 2, 0, 0, 0], 8); // 8 bit RGB
  const row = Buffer.concat([Buffer.from([0]), Buffer.alloc(width * 3, 0x2a)]);
  const pixels = Buffer.concat(Array.from({ length: height }, () => row));
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk('IHDR', header),
    chunk('IDAT', deflateSync(pixels)),
    chunk('IEND', Buffer.alloc(0)),
  ]);
}

const PNG = tallPng();

/** `get_subscription`'s `lipa_namba` block with an image (AC-2), as the server builds it. */
function block(overrides: Record<string, unknown> = {}) {
  return {
    image_url: IMAGE_URL,
    alt: `Lipa Namba ${NUMBER}, ${ACCOUNT}`,
    number: NUMBER,
    account_name: ACCOUNT,
    amount: 120000,
    amount_text: 'TZS 120,000',
    currency: 'TZS',
    whatsapp_url: WHATSAPP_URL,
    support_email: null,
    ...overrides,
  };
}

const NO_IMAGE = {
  image_url: null,
  alt: null,
  number: null,
  account_name: null,
};

const CLICKPESA_YEARLY = {
  provider: 'ClickPesa',
  billing_period: 'Yearly',
  amount: 120000,
  currency: 'TZS',
  label: null,
};

/** Answers `get_subscription` with the real status plus `values`, and serves the cached image. */
async function stubStatus(page: Page, values: Record<string, unknown>) {
  await page.route(
    '**/api/method/frappe_books.subscription.get_subscription*',
    async (route: Route) => {
      const response = await route.fetch();
      const body = await response.json();
      Object.assign(
        body.message,
        { offered_provider: 'ClickPesa', offered_periods: ['Yearly'] },
        values
      );
      await route.fulfill({ response, json: body });
    }
  );
  await page.route(`**${IMAGE_URL}`, (route) =>
    route.fulfill({ body: PNG, contentType: 'image/png' })
  );
}

/**
 * Runs `body` with the test user's language set to `language`, then puts it back. The site may be locked,
 * so the language goes through the one method the lock lets a user call for it (spec 0033 AC-5), as a
 * customer on a locked site would pick it.
 */
async function withLanguage(
  page: Page,
  language: string,
  body: () => Promise<void>
) {
  const user = `/api/resource/User/${encodeURIComponent(
    process.env.BOOKS_TEST_USER ?? 'Administrator'
  )}`;
  const read = await page.request.get(user);
  const original = ((await read.json()) as { data: { language: string } }).data
    .language;
  const setLanguage = async (value: string) =>
    expect(
      (
        await page.request.post(
          '/api/method/frappe_books.language.set_my_language',
          {
            data: { language: value },
            headers: {
              'X-Frappe-CSRF-Token': await page.evaluate(
                () => (window as any).csrf_token
              ),
            },
          }
        )
      ).ok()
    ).toBe(true);
  await setLanguage(language);
  try {
    await body();
  } finally {
    await setLanguage(original || 'en');
  }
}

async function openSubscription(page: Page) {
  await page.goto('/books/subscription');
  await waitForBooks(page);
  await expect(page.getByTestId('subscription-plans')).toBeVisible();
}

const panel = (page: Page) => page.getByTestId('lipa-namba');
const imageButton = (page: Page) => page.getByTestId('lipa-namba-open');
const fullView = (page: Page) => page.getByTestId('lipa-namba-view');

for (const layout of LAYOUTS) {
  test.describe(layout.name, () => {
    test.use(layout.use);
    test.setTimeout(120_000);

    test.beforeEach(async ({ page }) => {
      // The fake control site can't be reached, so the page has a plans_error (AC-1).
      await setPhase(page, 'locked');
    });

    test('billing down shows the image, number, amount and WhatsApp link', async ({
      page,
    }) => {
      // covers: AC-1 (plans_error), AC-2, AC-4, AC-6, AC-10
      await stubStatus(page, { lipa_namba: block() });
      await openSubscription(page);

      await expect(
        page.getByTestId('subscription-plans').getByRole('alert')
      ).toContainText(BILLING_DOWN);
      await expect(
        panel(page).getByRole('heading', { name: 'Pay by M-Pesa Lipa Namba' })
      ).toBeVisible();
      await expect(
        panel(page).getByRole('img', {
          name: `Lipa Namba ${NUMBER}, ${ACCOUNT}`,
        })
      ).toBeVisible();
      await expect(page.getByTestId('lipa-namba-number')).toHaveText(NUMBER);
      await expect(page.getByTestId('lipa-namba-amount')).toHaveText(
        'TZS 120,000'
      );
      await expect(page.getByTestId('lipa-namba-instruction')).toHaveText(
        INSTRUCTION.unlock.en
      );
      await expect(
        panel(page).getByRole('link', { name: 'Send on WhatsApp' })
      ).toHaveAttribute('href', WHATSAPP_URL);
      await expect(page.getByTestId('lipa-namba-ask')).toHaveCount(0);
    });

    test('the image fits: at most 70% of the screen height, no sideways scroll', async ({
      page,
    }) => {
      // covers: AC-2 (image size), AC-14 (375px and 1280px, view open and closed)
      await stubStatus(page, { lipa_namba: block() });
      await openSubscription(page);
      const image = page.getByTestId('lipa-namba-image');
      await expect(image).toBeVisible();
      await expect
        .poll(() => image.evaluate((node: HTMLImageElement) => node.complete))
        .toBe(true);

      const viewport = page.viewportSize()!;
      const box = (await image.boundingBox())!;
      expect(box.height).toBeLessThanOrEqual(viewport.height * 0.7 + 1);
      expect(box.width).toBeLessThanOrEqual(viewport.width);
      await expectNoSidewaysScroll(page);

      await imageButton(page).click();
      await expect(fullView(page)).toBeVisible();
      const viewBox = (await fullView(page).boundingBox())!;
      expect(viewBox.x).toBeGreaterThanOrEqual(0);
      expect(viewBox.x + viewBox.width).toBeLessThanOrEqual(viewport.width);
      expect(viewBox.height).toBeLessThanOrEqual(viewport.height);
      await expectNoSidewaysScroll(page);
    });

    test('in Swahili the panel reads in Swahili and still fits', async ({
      page,
    }) => {
      // covers: AC-14 (Swahili, 375px and 1280px, view open and closed)
      // Only the labels /books renders: the alt text and WhatsApp message come from the server (the
      // Python tests prove their Swahili), and here they are the stub's English.
      await withLanguage(page, 'sw', async () => {
        await stubStatus(page, { lipa_namba: block() });
        await openSubscription(page);
        await expect(
          panel(page).getByRole('heading', {
            name: 'Lipa kwa M-Pesa Lipa Namba',
          })
        ).toBeVisible();
        await expect(page.getByTestId('lipa-namba-instruction')).toHaveText(
          INSTRUCTION.unlock.sw
        );
        await expect(
          panel(page).getByRole('button', { name: 'Nakili' })
        ).toBeVisible();
        await expect(
          panel(page).getByRole('link', { name: 'Hifadhi picha' })
        ).toBeVisible();
        await expect(
          panel(page).getByRole('link', { name: 'Tuma kwa WhatsApp' })
        ).toHaveAttribute('href', WHATSAPP_URL);
        await expectNoSidewaysScroll(page);

        await imageButton(page).click();
        await expect(fullView(page)).toBeVisible();
        await expectNoSidewaysScroll(page);
      });
    });

    test('Escape, the close button and the backdrop each close the full screen view', async ({
      page,
    }) => {
      // covers: AC-2 (full screen modal; focus goes back to the image)
      await stubStatus(page, { lipa_namba: block() });
      await openSubscription(page);

      const closers: [string, () => Promise<void>][] = [
        ['Escape', () => page.keyboard.press('Escape')],
        [
          'close button',
          () => fullView(page).getByRole('button', { name: 'Close' }).click(),
        ],
        // The top left corner is outside the image, on the dark backdrop.
        ['backdrop', () => page.mouse.click(2, 2)],
      ];
      for (const [label, close] of closers) {
        await test.step(label, async () => {
          await imageButton(page).click();
          await expect(fullView(page)).toBeVisible();
          await expect(
            page.getByRole('dialog', {
              name: `Lipa Namba ${NUMBER}, ${ACCOUNT}`,
            })
          ).toBeVisible();
          await close();
          await expect(fullView(page)).toBeHidden();
          await expect(imageButton(page)).toBeFocused();
        });
      }
    });

    test('the image button shows a focus ring when reached by keyboard', async ({
      page,
    }) => {
      // covers: AC-2 (keyboard focus on the image)
      await stubStatus(page, { lipa_namba: block() });
      await openSubscription(page);
      const shadow = () =>
        imageButton(page).evaluate((node) => getComputedStyle(node).boxShadow);
      const resting = await shadow();
      await imageButton(page).focus();
      await page.keyboard.press('Shift+Tab');
      await page.keyboard.press('Tab');
      await expect(imageButton(page)).toBeFocused();
      // Tailwind gives every element a box-shadow, so compare with the resting one.
      expect(await shadow()).not.toBe(resting);

      await page.keyboard.press('Enter');
      await expect(fullView(page)).toBeVisible();
      await page.keyboard.press('Escape');
      await expect(imageButton(page)).toBeFocused();
    });

    test('Copy puts the number on the clipboard and says Copied for 2 seconds', async ({
      page,
      context,
    }) => {
      // covers: AC-2 (Copy)
      await context.grantPermissions(['clipboard-read', 'clipboard-write']);
      await stubStatus(page, { lipa_namba: block() });
      await openSubscription(page);

      const copy = page.getByTestId('lipa-namba-copy');
      await expect(copy).toHaveText('Copy');
      await copy.click();
      await expect(copy).toHaveText('Copied');
      expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(
        NUMBER
      );
      await expect(copy).toHaveText('Copy', { timeout: 4_000 });
    });

    test('Save image downloads the cached file as lipa-namba.png', async ({
      page,
    }) => {
      // covers: AC-2 (`<a download="lipa-namba.<ext>">` on the same origin file)
      await stubStatus(page, { lipa_namba: block() });
      await openSubscription(page);

      const save = panel(page).getByRole('link', { name: 'Save image' });
      await expect(save).toHaveAttribute('href', IMAGE_URL);
      await expect(save).toHaveAttribute('download', 'lipa-namba.png');
      const download = page.waitForEvent('download');
      await save.click();
      expect((await download).suggestedFilename()).toBe('lipa-namba.png');
    });

    test('no image shows only "Ask us how to pay." with WhatsApp and the email line', async ({
      page,
    }) => {
      // covers: AC-3 (no payment details; WhatsApp alone still shows), AC-4 (email line), AC-6 (no amount)
      await stubStatus(page, {
        lipa_namba: block({
          ...NO_IMAGE,
          amount: null,
          amount_text: null,
          support_email: 'help@example.com',
        }),
      });
      await openSubscription(page);

      await expect(page.getByTestId('lipa-namba-ask')).toHaveText(
        'Ask us how to pay.'
      );
      await expect(panel(page).getByRole('img')).toHaveCount(0);
      await expect(page.getByTestId('lipa-namba-number')).toHaveCount(0);
      await expect(page.getByTestId('lipa-namba-amount')).toHaveCount(0);
      await expect(page.getByTestId('lipa-namba-save')).toHaveCount(0);
      await expect(page.getByTestId('lipa-namba-instruction')).toHaveCount(0);
      for (const line of Object.values(INSTRUCTION)) {
        await expect(panel(page)).not.toContainText(line.en);
      }
      await expect(
        panel(page).getByRole('link', { name: 'Send on WhatsApp' })
      ).toBeVisible();
      await expect(page.getByTestId('lipa-namba-email')).toHaveText(
        'Email us at help@example.com'
      );
      await expectNoSidewaysScroll(page);
    });

    test('no WhatsApp number hides the WhatsApp button', async ({ page }) => {
      // covers: AC-4 (`whatsapp_url` null hides the button)
      await stubStatus(page, {
        lipa_namba: block({ ...NO_IMAGE, whatsapp_url: null }),
      });
      await openSubscription(page);
      await expect(page.getByTestId('lipa-namba-ask')).toBeVisible();
      await expect(page.getByTestId('lipa-namba-whatsapp')).toHaveCount(0);
    });
  });
}

test.describe('show rule', () => {
  test.use({ viewport: { width: 1280, height: 900 } });
  test.setTimeout(120_000);

  test.beforeEach(async ({ page }) => {
    await setPhase(page, 'locked');
  });

  test('working ClickPesa plans show Subscribe and no panel', async ({
    page,
  }) => {
    // covers: AC-1 (no failure, no panel)
    await stubStatus(page, {
      plans_error: null,
      plans: [CLICKPESA_YEARLY],
      lipa_namba: block(),
    });
    await openSubscription(page);
    await expect(
      page.getByTestId('plan-Yearly').getByRole('button', { name: 'Subscribe' })
    ).toBeVisible();
    await expect(panel(page)).toHaveCount(0);
  });

  test('no ClickPesa Yearly plan shows the panel without an error', async ({
    page,
  }) => {
    // covers: AC-1 (the plans hold no ClickPesa Yearly plan)
    await stubStatus(page, {
      plans_error: null,
      plans: [],
      lipa_namba: block(),
    });
    await openSubscription(page);
    await expect(
      page.getByTestId('subscription-plans').getByRole('alert')
    ).toHaveCount(0);
    await expect(panel(page)).toBeVisible();
  });

  test('a failed Subscribe with PaymentUnavailable brings the panel', async ({
    page,
  }) => {
    // covers: AC-1 (Subscribe fails with PaymentUnavailable)
    await stubStatus(page, {
      plans_error: null,
      plans: [CLICKPESA_YEARLY],
      lipa_namba: block(),
    });
    await page.route(
      '**/api/method/frappe_books.subscription.start_checkout*',
      (route) =>
        route.fulfill({
          status: 417,
          json: {
            exc_type: 'PaymentUnavailable',
            exception: `frappe_books.subscription.api.PaymentUnavailable: ${BILLING_DOWN}`,
            _server_messages: JSON.stringify([
              JSON.stringify({ message: BILLING_DOWN, indicator: 'red' }),
            ]),
          },
        })
    );
    await openSubscription(page);
    await expect(panel(page)).toHaveCount(0);
    await page
      .getByTestId('plan-Yearly')
      .getByRole('button', { name: 'Subscribe' })
      .click();
    await expect(panel(page)).toBeVisible();
    await expect(page.getByTestId('lipa-namba-number')).toHaveText(NUMBER);
  });

  test('a null block never shows the panel, even with billing down', async ({
    page,
  }) => {
    // covers: AC-1 (PayPal, no provider, exempt and the refusals all send `lipa_namba: null`)
    await stubStatus(page, { lipa_namba: null });
    await openSubscription(page);
    await expect(
      page.getByTestId('subscription-plans').getByRole('alert')
    ).toContainText(BILLING_DOWN);
    await expect(panel(page)).toHaveCount(0);
  });
});

test.describe('instruction line by phase', () => {
  test.use({ viewport: { width: 375, height: 740 } });
  test.setTimeout(120_000);

  // The site is really put in each phase, so the line follows the same `locked` and `phase` the rest
  // of the page shows. The fake control site can't be reached, so each has a plans_error (AC-1).
  const CASES = [
    { phase: 'grace', line: INSTRUCTION.renew },
    { phase: 'renew_soon', line: INSTRUCTION.renew },
    { phase: 'trial', line: INSTRUCTION.activate },
  ] as const;

  for (const { phase, line } of CASES) {
    test(`a ${phase} site that is not read only reads its own line, in English and Swahili`, async ({
      page,
    }) => {
      // covers: AC-2 (the line by read only and phase), AC-14 (Swahili)
      await setPhase(page, phase);
      await stubStatus(page, { lipa_namba: block() });
      await openSubscription(page);
      const instruction = page.getByTestId('lipa-namba-instruction');
      await expect(instruction).toHaveText(line.en);
      await expect(page.getByTestId('lipa-namba-number')).toHaveText(NUMBER);

      await withLanguage(page, 'sw', async () => {
        await openSubscription(page);
        await expect(instruction).toHaveText(line.sw);
        await expectNoSidewaysScroll(page);
      });
    });
  }
});
