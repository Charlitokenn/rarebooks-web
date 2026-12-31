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

// The Lipa Namba panel (spec 0035) with its plan choice (spec 0053) on a locked Tanzanian site, at 375px and
// 1280px. AC numbers are spec 0035's unless they say spec 0053.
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
const MONTHLY = {
  billing_period: 'Monthly',
  amount: 40000,
  amount_text: 'TZS 40,000',
};
const YEARLY = {
  billing_period: 'Yearly',
  amount: 400000,
  amount_text: 'TZS 400,000',
};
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
    currency: 'TZS',
    prices: [MONTHLY, YEARLY],
    yearly_saving_text: 'Save TZS 80,000',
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

const NO_PRICES = { prices: [], yearly_saving_text: null };

/** Answers `get_subscription` with the real status plus `values`, and serves the cached image. */
async function stubStatus(page: Page, values: Record<string, unknown>) {
  await page.route(
    '**/api/method/frappe_books.subscription.get_subscription*',
    async (route: Route) => {
      const response = await route.fetch();
      const body = await response.json();
      Object.assign(
        body.message,
        {
          offered_provider: 'Lipa Namba',
          offered_periods: ['Monthly', 'Yearly'],
        },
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
  body: () => Promise<void>,
  usr = process.env.BOOKS_TEST_USER ?? 'Administrator'
) {
  const user = `/api/resource/User/${encodeURIComponent(usr)}`;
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
  await expect(
    page.getByTestId('lipa-namba').or(page.getByTestId('subscription-plans'))
  ).toBeVisible();
}

const panel = (page: Page) => page.getByTestId('lipa-namba');
const plans = (page: Page) => page.getByTestId('subscription-plans');
const plan = (page: Page, name: RegExp) =>
  panel(page).getByRole('radio', { name });
const amount = (page: Page) => page.getByTestId('lipa-namba-amount');
const imageButton = (page: Page) => page.getByTestId('lipa-namba-open');
const fullView = (page: Page) => page.getByTestId('lipa-namba-view');

for (const layout of LAYOUTS) {
  test.describe(layout.name, () => {
    test.use(layout.use);
    test.setTimeout(120_000);

    test.beforeEach(async ({ page }) => {
      // The fake control site can't be reached, so the page has a plans_error (spec 0053 AC-6).
      await setPhase(page, 'locked');
    });

    test('billing down shows the image, number and amount, with no error and no WhatsApp button', async ({
      page,
    }) => {
      // covers: AC-2, AC-4 (no WhatsApp button), AC-10, spec 0053 AC-5 (no Subscribe button), AC-6
      await stubStatus(page, { lipa_namba: block() });
      await openSubscription(page);

      await expect(page.getByText(BILLING_DOWN)).toHaveCount(0);
      await expect(plans(page)).toHaveCount(0);
      await expect(
        panel(page).getByRole('button', { name: 'Subscribe' })
      ).toHaveCount(0);
      await expect(
        panel(page).getByRole('heading', { name: 'Pay by M-Pesa Lipa Namba' })
      ).toBeVisible();
      await expect(
        panel(page).getByRole('img', {
          name: `Lipa Namba ${NUMBER}, ${ACCOUNT}`,
        })
      ).toBeVisible();
      await expect(page.getByTestId('lipa-namba-number')).toHaveText(NUMBER);
      await expect(amount(page)).toHaveText('TZS 40,000');
      await expect(page.getByTestId('lipa-namba-instruction')).toHaveText(
        INSTRUCTION.unlock.en
      );
      await expect(page.getByTestId('lipa-namba-whatsapp')).toHaveCount(0);
      await expect(page.getByTestId('lipa-namba-ask')).toHaveCount(0);
    });

    test('Monthly and Yearly sit side by side and the amount follows the pick', async ({
      page,
    }) => {
      // covers: spec 0053 AC-5, AC-21 (375px and 1280px)
      await stubStatus(page, { lipa_namba: block() });
      await openSubscription(page);

      await expect(plan(page, /Monthly/)).toBeChecked();
      await expect(plan(page, /Monthly TZS 40,000/)).toBeVisible();
      await expect(
        plan(page, /Yearly TZS 400,000 Save TZS 80,000/)
      ).toBeVisible();
      const monthly = (await page
        .getByTestId('lipa-namba-plan-Monthly')
        .boundingBox())!;
      const yearly = (await page
        .getByTestId('lipa-namba-plan-Yearly')
        .boundingBox())!;
      expect(Math.abs(monthly.y - yearly.y)).toBeLessThanOrEqual(1);
      expect(yearly.x).toBeGreaterThan(monthly.x);

      // The whole card is the target, not only the circle.
      await page.getByTestId('lipa-namba-plan-Yearly').click();
      await expect(amount(page)).toHaveText('TZS 400,000');
      await page.getByTestId('lipa-namba-plan-Monthly').click();
      await expect(amount(page)).toHaveText('TZS 40,000');
      await expectNoSidewaysScroll(page);
    });

    test('the plans can be picked with the keyboard', async ({ page }) => {
      // covers: spec 0053 AC-21
      await stubStatus(page, { lipa_namba: block() });
      await openSubscription(page);
      const card = page.getByTestId('lipa-namba-plan-Yearly');
      const shadow = () =>
        card.evaluate((node) => getComputedStyle(node).boxShadow);
      const resting = await shadow();

      // Tab back from the image reaches the checked plan, and the arrows move the choice.
      await imageButton(page).focus();
      await page.keyboard.press('Shift+Tab');
      await expect(plan(page, /Monthly/)).toBeFocused();
      await page.keyboard.press('ArrowRight');
      await expect(plan(page, /Yearly/)).toBeFocused();
      await expect(plan(page, /Yearly/)).toBeChecked();
      await expect(amount(page)).toHaveText('TZS 400,000');
      expect(await shadow()).not.toBe(resting);
      await page.keyboard.press('ArrowLeft');
      await expect(amount(page)).toHaveText('TZS 40,000');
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
      // Only the labels /books renders: the alt text comes from the server (the Python tests prove its
      // Swahili), and here it is the stub's English. The chat button's Swahili is in the chat block below.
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
        await expect(plan(page, /Kila mwezi TZS 40,000/)).toBeChecked();
        await plan(page, /Kila mwaka TZS 400,000/).check();
        await expect(amount(page)).toHaveText('TZS 400,000');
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

    test('Copy without clipboard access never says Copied and keeps the number on screen', async ({
      page,
    }) => {
      // covers: AC-2 (Copy, when the browser refuses the clipboard the number is still there to type)
      await page.addInitScript(() => {
        Object.defineProperty(navigator, 'clipboard', {
          configurable: true,
          value: {
            writeText: () => Promise.reject(new DOMException('Denied')),
          },
        });
      });
      await stubStatus(page, { lipa_namba: block() });
      await openSubscription(page);

      const copy = page.getByTestId('lipa-namba-copy');
      await copy.click();
      // Give a wrongly shown "Copied" the chance to appear before asserting it never did.
      await page.waitForTimeout(300);
      await expect(copy).toHaveText('Copy');
      await expect(page.getByTestId('lipa-namba-number')).toHaveText(NUMBER);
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

    test('no image shows the prices and "Ask us how to pay." with the email line', async ({
      page,
    }) => {
      // covers: AC-3 (no payment details, no WhatsApp button), AC-4 (email line with chat off), spec 0053 AC-6
      await stubStatus(page, {
        lipa_namba: block({
          ...NO_IMAGE,
          support_email: 'help@example.com',
        }),
      });
      await openSubscription(page);

      await expect(page.getByTestId('lipa-namba-ask')).toHaveText(
        'Ask us how to pay.'
      );
      await expect(plan(page, /Monthly TZS 40,000/)).toBeVisible();
      await expect(plan(page, /Yearly TZS 400,000/)).toBeVisible();
      await expect(panel(page).getByRole('img')).toHaveCount(0);
      await expect(page.getByTestId('lipa-namba-number')).toHaveCount(0);
      await expect(page.getByTestId('lipa-namba-amount')).toHaveCount(0);
      await expect(page.getByTestId('lipa-namba-save')).toHaveCount(0);
      await expect(page.getByTestId('lipa-namba-instruction')).toHaveCount(0);
      for (const line of Object.values(INSTRUCTION)) {
        await expect(panel(page)).not.toContainText(line.en);
      }
      await expect(page.getByTestId('lipa-namba-whatsapp')).toHaveCount(0);
      await expect(page.getByTestId('lipa-namba-chat')).toHaveCount(0);
      await expect(page.getByTestId('lipa-namba-email')).toHaveText(
        'Email us at help@example.com'
      );
      await expectNoSidewaysScroll(page);
    });

    test('with an image and chat off, the email line follows the payment details', async ({
      page,
    }) => {
      // covers: AC-4 (chat not shown and books_support_email set: "Email us at", no button), AC-14
      await stubStatus(page, {
        lipa_namba: block({ support_email: 'help@example.com' }),
      });
      await openSubscription(page);

      await expect(page.getByTestId('lipa-namba-instruction')).toHaveText(
        INSTRUCTION.unlock.en
      );
      await expect(page.getByTestId('lipa-namba-email')).toHaveText(
        'Email us at help@example.com'
      );
      await expect(page.getByTestId('lipa-namba-chat')).toHaveCount(0);
      await expect(page.getByTestId('lipa-namba-whatsapp')).toHaveCount(0);
      await expectNoSidewaysScroll(page);
    });

    test('with neither chat nor email the panel offers no contact option', async ({
      page,
    }) => {
      // covers: AC-4 (with neither chat nor email, no contact option), AC-15 (no support card either)
      await stubStatus(page, { lipa_namba: block({ support_email: null }) });
      await openSubscription(page);

      await expect(page.getByTestId('lipa-namba-number')).toHaveText(NUMBER);
      await expect(page.getByTestId('lipa-namba-contact')).toHaveCount(0);
      await expect(page.getByTestId('lipa-namba-chat')).toHaveCount(0);
      await expect(page.getByTestId('lipa-namba-email')).toHaveCount(0);
      await expect(page.getByTestId('lipa-namba-whatsapp')).toHaveCount(0);
      await expect(page.getByTestId('subscription-support-chat')).toHaveCount(
        0
      );
    });
  });
}

test.describe('show rule', () => {
  test.use({ viewport: { width: 1280, height: 900 } });
  test.setTimeout(120_000);

  test.beforeEach(async ({ page }) => {
    await setPhase(page, 'locked');
  });

  test('the plan the site pays by now is picked first', async ({ page }) => {
    // covers: spec 0053 AC-5
    await stubStatus(page, { billing_period: 'Yearly', lipa_namba: block() });
    await openSubscription(page);
    await expect(plan(page, /Yearly/)).toBeChecked();
    await expect(amount(page)).toHaveText('TZS 400,000');
  });

  test('with one plan offered there is nothing to pick', async ({ page }) => {
    // covers: spec 0053 AC-5
    await stubStatus(page, {
      billing_period: 'Yearly',
      lipa_namba: block({ prices: [MONTHLY], yearly_saving_text: null }),
    });
    await openSubscription(page);
    await expect(panel(page).getByRole('radio')).toHaveCount(0);
    await expect(page.getByTestId('lipa-namba-plan-Monthly')).toHaveText(
      /Monthly\s*TZS 40,000/
    );
    await expect(amount(page)).toHaveText('TZS 40,000');
    await expect(page.getByTestId('lipa-namba-saving')).toHaveCount(0);
  });

  test('with no price known the panel asks, and Retry brings the prices', async ({
    page,
  }) => {
    // covers: spec 0053 AC-6
    await stubStatus(page, { lipa_namba: block(NO_PRICES) });
    await openSubscription(page);
    await expect(page.getByTestId('lipa-namba-number')).toHaveText(NUMBER);
    await expect(
      panel(page).getByRole('img', { name: `Lipa Namba ${NUMBER}, ${ACCOUNT}` })
    ).toBeVisible();
    await expect(page.getByTestId('lipa-namba-ask-amount')).toHaveText(
      'Ask us for the amount.'
    );
    await expect(amount(page)).toHaveCount(0);
    await expect(panel(page).getByRole('alert')).toContainText(BILLING_DOWN);
    await expect(plans(page)).toHaveCount(0);

    await stubStatus(page, { plans_error: null, lipa_namba: block() });
    await panel(page).getByRole('button', { name: 'Retry' }).click();
    await expect(amount(page)).toHaveText('TZS 40,000');
    await expect(panel(page).getByRole('alert')).toHaveCount(0);
    await expect(page.getByTestId('lipa-namba-ask-amount')).toHaveCount(0);
  });

  test('a site abroad keeps its plans and gets no panel', async ({ page }) => {
    // covers: spec 0053 AC-5
    await stubStatus(page, {
      offered_provider: 'PayPal',
      plans_error: null,
      plans: [
        {
          provider: 'PayPal',
          billing_period: 'Monthly',
          amount: 9,
          currency: 'USD',
          label: null,
        },
      ],
      lipa_namba: null,
    });
    await openSubscription(page);
    await expect(
      page
        .getByTestId('plan-Monthly')
        .getByRole('button', { name: 'Subscribe' })
    ).toBeVisible();
    await expect(panel(page)).toHaveCount(0);
  });

  test('a site with no country still reads "Finish setup first."', async ({
    page,
  }) => {
    // covers: spec 0053 AC-5
    await stubStatus(page, {
      offered_provider: null,
      plans_error: null,
      plans: [],
      lipa_namba: null,
    });
    await openSubscription(page);
    await expect(plans(page)).toContainText('Finish setup first.');
    await expect(panel(page)).toHaveCount(0);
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
  // of the page shows. The fake control site can't be reached, so each has a plans_error.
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

test.describe('with the support chat', () => {
  // The chat never shows for Administrator (spec 0009), so these run as a Books Manager, who also sees
  // the panel. The chat keys are test values in this site's own config.
  const CHAT_MANAGER = {
    usr: 'books-lipa-chat@books.test',
    pwd: 'Books-Lipa-Chat-Test-1',
  };
  let chatCookies: Awaited<ReturnType<ReturnType<Page['context']>['cookies']>>;

  test.describe.configure({ mode: 'serial' });
  test.setTimeout(180_000);

  test.beforeAll(async ({ browser, baseURL }) => {
    await benchExecute('frappe_books.tests.subscription.make_user', {
      args: [CHAT_MANAGER.usr, 'Books Manager', CHAT_MANAGER.pwd],
    });
    await benchExecute('frappe_books.tests.support_chat.turn_chat_on');
    const context = await browser.newContext({ baseURL });
    const response = await context.request.post('/api/method/login', {
      form: CHAT_MANAGER,
    });
    expect(response.ok()).toBe(true);
    chatCookies = await context.cookies();
    await context.close();
  });

  test.afterAll(() =>
    benchExecute('frappe_books.tests.support_chat.turn_chat_off')
  );

  test.beforeEach(async ({ page }) => {
    await page.context().clearCookies();
    await page.context().addCookies(chatCookies);
    await setPhase(page, 'locked');
    // Web workers cache site_config.json for 60 seconds, so the chat may take a while to reach the boot.
    await expect
      .poll(
        async () => {
          await page.goto('/books');
          await waitForBooks(page);
          return page.evaluate(
            () => !!(window as any).frappe?.boot?.books?.support_chat
          );
        },
        { timeout: 90_000, intervals: [2_000, 5_000] }
      )
      .toBe(true);
  });

  for (const layout of LAYOUTS) {
    test(`${layout.name}: with an image, one full width "Send payment confirmation" button and no support card`, async ({
      page,
    }) => {
      // covers: AC-2, AC-4 (solid, full width, the only button), AC-14 (375px and 1280px), AC-15
      await page.setViewportSize(layout.use.viewport);
      await stubStatus(page, { lipa_namba: block() });
      await openSubscription(page);

      const chat = page.getByTestId('lipa-namba-chat');
      await expect(chat).toHaveText('Send payment confirmation');
      await expect(page.getByTestId('lipa-namba-whatsapp')).toHaveCount(0);
      await expect(page.getByTestId('lipa-namba-email')).toHaveCount(0);
      await expect(page.getByTestId('subscription-support-chat')).toHaveCount(
        0
      );
      await expect(
        page.getByText('Questions about your subscription?')
      ).toHaveCount(0);

      const button = await chat.boundingBox();
      const row = await page.getByTestId('lipa-namba-contact').boundingBox();
      expect(button && row).toBeTruthy();
      expect(Math.abs(button!.width - row!.width)).toBeLessThanOrEqual(1);
      await expectNoSidewaysScroll(page);
    });
  }

  test('with no image the button reads "Chat with support"', async ({
    page,
  }) => {
    // covers: AC-3 (the label before anything is paid, no WhatsApp button), AC-15
    await stubStatus(page, { lipa_namba: block(NO_IMAGE) });
    await openSubscription(page);
    await expect(page.getByTestId('lipa-namba-ask')).toBeVisible();
    await expect(page.getByTestId('lipa-namba-chat')).toHaveText(
      'Chat with support'
    );
    await expect(page.getByTestId('lipa-namba-whatsapp')).toHaveCount(0);
    await expect(page.getByTestId('subscription-support-chat')).toHaveCount(0);
  });

  test('with no panel the support card shows again', async ({ page }) => {
    // covers: AC-15 (the card is hidden only while the panel shows)
    await stubStatus(page, { lipa_namba: null });
    await openSubscription(page);
    await expect(panel(page)).toHaveCount(0);
    await expect(page.getByTestId('subscription-support-chat')).toBeVisible();
  });

  test('in Swahili the button reads "Tuma uthibitisho wa malipo" and fits', async ({
    page,
  }) => {
    // covers: AC-4, AC-14 (Swahili, 375px)
    await page.setViewportSize({ width: 375, height: 740 });
    await withLanguage(
      page,
      'sw',
      async () => {
        await stubStatus(page, { lipa_namba: block() });
        await openSubscription(page);
        await expect(page.getByTestId('lipa-namba-chat')).toHaveText(
          'Tuma uthibitisho wa malipo'
        );
        await expectNoSidewaysScroll(page);
      },
      CHAT_MANAGER.usr
    );
  });
});
