import assert from 'node:assert/strict';
import { test } from 'node:test';
import { loadFrappeModels } from './helpers/frappeModels.mjs';
import {
  analytics,
  frappeModels,
  fyo,
  newFrappeDoc,
  shallowRef,
  usePOSCheckout,
} from './helpers/frappe.mjs';

const paymentMethods = [
  { name: 'Cash', type: 'Cash', requires_clearance_date: 0 },
  { name: 'Card', type: 'Bank', requires_clearance_date: 0 },
  { name: 'Cheque', type: 'Bank', requires_clearance_date: 1 },
];

let isNextLookupDenied = false;
/** How the next counter payments fail before one goes through. */
let paymentFailures = [];
/** What the server works out otherwise from the next preview on. */
let nextPreviewChange = {};
const requests = await loadFrappeModels(frappeModels, respond);
fyo.singles.AccountingSettings = {};

/** Answers as the server does for a POS checkout. */
function respond({ path, body }) {
  const method = path.split('.').pop();
  if (method === 'get_list' && isNextLookupDenied) {
    isNextLookupDenied = false;
    return { status: 417, body: { exc_type: 'PermissionError' } };
  }
  if (method === 'get_list') {
    const isMethods = body.doctype === 'Books Payment Method';
    return { message: isMethods ? paymentMethods : [{ parent: 'PAY-1001' }] };
  }
  if (method === 'get_sale_shortfalls') {
    return { message: [] };
  }
  if (method === 'pay_pos_invoice' && paymentFailures.length) {
    return { status: 500, body: { exc_type: paymentFailures.shift() } };
  }
  if (method === 'pay_pos_invoice') {
    return { message: ['PAY-2001'] };
  }
  if (path === '/api/v2/document/Books Sales Invoice') {
    return { data: { ...withServerDefaults(body), name: 'SINV-1001' } };
  }
  if (path.endsWith('run_doc_method')) {
    const docstatus = body.method === 'submit' ? 1 : 0;
    const change = nextPreviewChange;
    nextPreviewChange = {};
    return {
      docs: [{ ...withServerDefaults(body.document), ...change, docstatus }],
    };
  }
  return { data: [] };
}

function withServerDefaults(values) {
  return { ...values, make_auto_payment: 0, make_auto_stock_transfer: 1 };
}

/** A previewed POS sale of 500 for Asha. */
function makeSale(values = {}) {
  const sale = newFrappeDoc('SalesInvoice', {
    is_pos: true,
    number_series: 'SINV-',
    party: 'Asha',
    account: 'Debtors',
    date: new Date('2026-10-04T00:00:00Z'),
    items: [
      { item: 'Pen', account: 'Sales', quantity: 2, rate: fyo.pesa(250) },
    ],
    grand_total: fyo.pesa(500),
    base_grand_total: fyo.pesa(500),
    outstanding_amount: fyo.pesa(500),
    ...values,
  });
  return sale;
}

function markSubmitted(sale, name = 'SINV-0900') {
  Object.assign(sale, { name, docstatus: 1, _notInserted: false });
  return sale;
}

/** A checkout of `sale`, started, with `method` chosen. */
async function startCheckout(sale, method = 'Cash') {
  const checkout = usePOSCheckout(() => sale);
  await checkout.start();
  checkout.selectMethod(method);
  return checkout;
}

const amounts = (values) => values.map((value) => value.float);

/** The values the last checkout saved the sale with. */
function getInserted() {
  const path = '/api/v2/document/Books Sales Invoice';
  return requests.find((request) => request.path === path).body;
}

test('a partly paid sale is due what it still owes, and a short tender leaves a balance', async () => {
  const sale = markSubmitted(makeSale({ outstanding_amount: fyo.pesa(200) }));
  const checkout = await startCheckout(sale, 'Card');

  assert.equal(checkout.due.float, 200);
  assert.equal(checkout.tender.amount.float, 200);
  assert.equal(checkout.settlement, null);

  checkout.setAmount(fyo.pesa(150));
  assert.equal(checkout.settlement.label, 'Balance due');
  assert.equal(checkout.settlement.amount.float, 50);
  assert.equal(checkout.settlement.isChange, false);
});

test('cash beyond what is due is change, offered with round amounts', async () => {
  const checkout = await startCheckout(
    makeSale({ outstanding_amount: fyo.pesa(437) })
  );

  assert.deepEqual(amounts(checkout.quickAmounts), [437, 440, 450]);
  checkout.setAmount(fyo.pesa(500));
  assert.deepEqual(
    [checkout.settlement.label, checkout.settlement.amount.float],
    ['Change to return', 63]
  );
  assert.equal(checkout.settlement.isChange, true);
});

test('a refund is due its total and gives no change', async () => {
  const sale = makeSale({
    return_against: 'SINV-0800',
    grand_total: fyo.pesa(-500),
    outstanding_amount: fyo.pesa(-500),
  });
  const checkout = await startCheckout(sale);

  assert.equal(checkout.due.float, 500);
  assert.deepEqual(amounts(checkout.quickAmounts), [500]);
  checkout.setAmount(fyo.pesa(600));
  assert.equal(checkout.settlement, null);
});

/** Lets watchers run. */
const settle = () => new Promise((resolve) => setImmediate(resolve));

test('an amount still at what was due follows a coupon or points that change it', async () => {
  const sale = makeSale();
  const checkout = await startCheckout(sale);

  sale.outstanding_amount = fyo.pesa(450);
  await settle();
  assert.equal(checkout.tender.amount.float, 450);

  checkout.setAmount(fyo.pesa(1000));
  sale.outstanding_amount = fyo.pesa(400);
  await settle();
  assert.equal(checkout.tender.amount.float, 1000);
});

test('a tender can pay once it has a method, an amount and what the method needs', async () => {
  const checkout = usePOSCheckout(() => makeSale());
  await checkout.start();
  assert.equal(checkout.canPay, false);

  checkout.selectMethod('Cash');
  assert.equal(checkout.canPay, true);
  checkout.setAmount(null);
  assert.equal(checkout.canPay, false);

  checkout.selectMethod('Cheque');
  assert.deepEqual(checkout.requirements, {
    isCash: false,
    requiresReferenceId: true,
    requiresClearanceDate: true,
  });
  checkout.setReference('CHQ-77');
  assert.equal(checkout.canPay, false);
  checkout.setClearanceDate(new Date('2026-10-05T00:00:00Z'));
  assert.equal(checkout.canPay, true);
});

test('a method keeps only the payment details it needs', async () => {
  const checkout = await startCheckout(makeSale(), 'Cheque');
  checkout.setReference('CHQ-77');
  checkout.setClearanceDate(new Date('2026-10-05T00:00:00Z'));

  checkout.selectMethod('Card');
  assert.deepEqual(
    [checkout.tender.reference_id, checkout.tender.clearance_date],
    ['CHQ-77', undefined]
  );
  checkout.selectMethod('Cash');
  assert.equal(checkout.tender.reference_id, undefined);
});

test('a draft sale is submitted with the tender as its payment row', async () => {
  const sale = makeSale();
  const checkout = await startCheckout(sale, 'Card');
  checkout.setReference('TXN-9');
  requests.length = 0;

  const { invoice, payments } = await checkout.checkout({ pay: true });

  assert.equal(invoice, 'SINV-1001');
  assert.deepEqual(await payments, ['PAY-1001']);
  const [row] = getInserted().payments;
  assert.deepEqual(
    [row.payment_method, Number(row.amount), row.reference_id],
    ['Card', 500, 'TXN-9']
  );
  const paths = requests.map(({ path, body }) => body.method ?? path);
  assert.deepEqual(paths.slice(-2), [
    'submit',
    '/api/method/frappe.client.get_list',
  ]);
  assert.equal(sale.isSubmitted, true);
});

// covers: spec 0050 AC-32
test('a sale found above a limit while it is paid stops with that reason first', async () => {
  const sale = makeSale();
  const checkout = await startCheckout(sale);
  const reason = 'The discounts on this sale come to 60. The maximum is 50.';
  nextPreviewChange = {
    discount_limit_message: reason,
    grand_total: 550,
    outstanding_amount: 550,
  };
  requests.length = 0;

  await assert.rejects(checkout.checkout({ pay: true }), { message: reason });

  assert.deepEqual(sale.payments ?? [], []);
  assert.equal(sale.isSubmitted, false);
  const methods = requests.map(({ path, body }) => body?.method ?? path);
  assert.ok(!methods.includes('submit'));
  assert.ok(!methods.includes('/api/v2/document/Books Sales Invoice'));
});

// covers: spec 0050 AC-23
test('a sale whose total or discount changed is not submitted, and keeps no payments', async () => {
  for (const change of [
    { grand_total: 550, outstanding_amount: 550 },
    { sale_discount_type: null },
  ]) {
    const sale = makeSale({
      sale_discount_type: 'Percent',
      sale_discount_percent: 10,
    });
    const checkout = await startCheckout(sale);
    nextPreviewChange = change;
    requests.length = 0;

    await assert.rejects(
      checkout.checkout({ pay: true }),
      /The total is now .*(500|550)\.00\. Check the payment and try again\./
    );
    assert.equal(sale.isSubmitted, false);
    assert.equal(sale.notInserted, true);
    assert.equal(sale.payments, null);
    assert.deepEqual(
      requests.map(({ body }) => body.method),
      ['preview']
    );

    // The cashier saw the new total, so the next try goes through.
    checkout.selectMethod('Cash');
    await checkout.checkout({ pay: true });
    assert.equal(sale.isSubmitted, true);
  }
});

// covers: spec 0050 AC-23, AC-29
test("the stopped checkout says the new total in the sale's own currency", async (t) => {
  fyo.currencySymbols = { USD: '$', TZS: 'TSh' };
  fyo.singles.SystemSettings = { currency: 'TZS' };
  t.after(() => {
    fyo.currencySymbols = {};
    fyo.singles.SystemSettings = undefined;
  });
  for (const [currency, exchange_rate, total] of [
    ['TZS', 1, 'TSh 550.00'],
    ['USD', 2500, '$ 550.00'],
  ]) {
    const checkout = await startCheckout(makeSale({ currency, exchange_rate }));
    nextPreviewChange = { grand_total: 550, outstanding_amount: 550 };
    await assert.rejects(checkout.checkout({ pay: true }), {
      message: `The total is now ${total}. Check the payment and try again.`,
    });
  }
});

test('a draft sale submitted unpaid has no payment rows and names no payments', async () => {
  const sale = makeSale({
    payments: [{ payment_method: 'Cash', amount: fyo.pesa(500) }],
  });
  const checkout = usePOSCheckout(() => sale);
  requests.length = 0;

  const { payments } = await checkout.checkout({ pay: false });

  assert.deepEqual(await payments, []);
  assert.deepEqual(getInserted().payments, []);
});

test('a failed payment lookup does not fail the checkout', async () => {
  const sale = makeSale();
  const checkout = await startCheckout(sale);
  isNextLookupDenied = true;

  const { payments } = await checkout.checkout({ pay: true });

  assert.equal(sale.isSubmitted, true);
  await assert.rejects(payments);
});

test('a submitted sale is paid at the counter', async () => {
  const sale = markSubmitted(makeSale({ outstanding_amount: fyo.pesa(200) }));
  const checkout = await startCheckout(sale, 'Cheque');
  checkout.setReference('CHQ-77');
  checkout.setClearanceDate(new Date('2026-10-05T12:00:00Z'));
  requests.length = 0;

  const { invoice, payments } = await checkout.checkout({ pay: true });

  assert.equal(invoice, 'SINV-0900');
  assert.deepEqual(await payments, ['PAY-2001']);
  assert.equal(requests.length, 1);
  assert.match(requests[0].path, /pay_pos_invoice$/);
  assert.deepEqual(requests[0].body, {
    invoice: 'SINV-0900',
    payments: [
      {
        payment_method: 'Cheque',
        amount: 200,
        reference_id: 'CHQ-77',
        clearance_date: '2026-10-05',
      },
    ],
  });
});

// covers: spec 0050 AC-31
test('a submitted sale is paid whatever its discounts and the limits are now', async () => {
  const sale = markSubmitted(
    makeSale({ discount_limit_message: 'The maximum is 50.' })
  );
  const checkout = await startCheckout(sale);
  const { payments } = await checkout.checkout({ pay: true });
  assert.deepEqual(await payments, ['PAY-2001']);
});

test('a counter payment the database rolled back is sent again', async (t) => {
  t.after(() => (paymentFailures = []));
  const checkout = await startCheckout(markSubmitted(makeSale()));
  paymentFailures = ['QueryDeadlockError'];
  requests.length = 0;

  const { payments } = await checkout.checkout({ pay: true });

  assert.deepEqual(await payments, ['PAY-2001']);
  assert.equal(requests.length, 2);
  assert.deepEqual(requests[1].body, requests[0].body);
});

test('a counter payment that failed otherwise is never sent twice', async (t) => {
  t.after(() => (paymentFailures = []));
  const checkout = await startCheckout(markSubmitted(makeSale()));
  paymentFailures = ['QueryTimeoutError'];
  requests.length = 0;

  await assert.rejects(checkout.checkout({ pay: true }));

  assert.equal(requests.length, 1);
});

test('a reset tender starts again at what the next sale is due', async () => {
  const sale = shallowRef(makeSale());
  const checkout = usePOSCheckout(() => sale.value);
  await checkout.start();
  checkout.selectMethod('Cheque');
  checkout.setReference('CHQ-77');

  checkout.reset();
  assert.deepEqual(
    [checkout.tender.payment_method, checkout.tender.amount.float],
    [undefined, 0]
  );
  assert.equal(checkout.tender.reference_id, undefined);

  sale.value = makeSale({ outstanding_amount: fyo.pesa(80) });
  await checkout.start();
  assert.equal(checkout.tender.amount.float, 80);
  assert.equal(checkout.tender.payment_method, undefined);
});

/** Turns analytics on with a recording PostHog for `run`, then off again (spec 0027). */
async function withAnalytics(run) {
  const captured = [];
  const posthog = {
    init() {},
    identify() {},
    group() {},
    register() {},
    capture: (event, properties) => captured.push([event, properties]),
    captureException() {},
  };
  window.frappe.boot.books.analytics = {
    key: 'phc_test',
    distinct_id: 'person',
    site_key: 'duka.rarebooks.cc',
    roles: ['Books Cashier'],
    country_code: 'tz',
    language: 'en',
  };
  analytics.resetAnalytics();
  analytics.setLoader(async () => posthog);
  await analytics.startAnalytics(window.frappe.boot.books.analytics, '16.1.0');
  try {
    await run();
  } finally {
    delete window.frappe.boot.books.analytics;
    analytics.resetAnalytics();
  }
  return captured;
}

const posEvents = (captured) =>
  captured.filter(([event]) => event === 'pos_sale_completed');

test('a paid POS sale sends pos_sale_completed with its tender count and nothing else', async () => {
  // covers: AC-7
  const captured = await withAnalytics(async () => {
    const checkout = await startCheckout(makeSale(), 'Cash');
    await checkout.checkout({ pay: true });
  });

  assert.deepEqual(posEvents(captured), [
    ['pos_sale_completed', { payment_method_count: 1 }],
  ]);
  // The same sale also sends its doc events, which is intended.
  assert.deepEqual(
    captured.map(([event]) => event),
    ['doc_created', 'doc_submitted', 'pos_sale_completed']
  );
  const sent = JSON.stringify(captured);
  assert.equal(sent.includes('Asha'), false);
  assert.equal(sent.includes('500'), false);
});

test('a POS sale on credit counts no tenders', async () => {
  // covers: AC-7 (value sourcing: payment_method_count is tenders.length)
  const captured = await withAnalytics(async () => {
    const checkout = usePOSCheckout(() => makeSale());
    await checkout.checkout({ pay: false });
  });

  assert.deepEqual(posEvents(captured), [
    ['pos_sale_completed', { payment_method_count: 0 }],
  ]);
});

test('paying a sale submitted earlier sends no pos_sale_completed', async () => {
  // covers: AC-7
  const captured = await withAnalytics(async () => {
    const sale = markSubmitted(makeSale({ outstanding_amount: fyo.pesa(200) }));
    const checkout = await startCheckout(sale, 'Cash');
    await checkout.checkout({ pay: true });
  });

  assert.deepEqual(captured, []);
});

test('a POS sale the server refuses sends no pos_sale_completed', async () => {
  // covers: AC-7
  const captured = await withAnalytics(async () => {
    isNextLookupDenied = false;
    const sale = makeSale();
    const checkout = await startCheckout(sale, 'Cash');
    sale.submit = async () => {
      throw new Error('Account must be of type Receivable');
    };
    await assert.rejects(checkout.checkout({ pay: true }), /Receivable/);
  });

  assert.deepEqual(posEvents(captured), []);
});
