import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';
import { loadFrappeModels } from './helpers/frappeModels.mjs';
import {
  effectScope,
  frappeModels,
  fyo,
  getFrappeDoc,
  newFrappeDoc,
  POS,
  posDiscounts,
  shallowRef,
  toast,
  usePOSSaleDiscount,
} from './helpers/frappe.mjs';

const {
  canApplyCoupon,
  canRedeemLoyalty,
  isCouponOffered,
  isLoyaltyOffered,
  isPriceListOffered,
} = posDiscounts;

/** Held sales as the server saved them, with what their previews filled. */
const heldSales = {
  'SINV-1001': { party: 'Asha', loyalty_program: 'Gold', points: 40 },
  'SINV-1002': { party: 'Ravi', loyalty_program: null, points: 0 },
};

/** The previews the server was asked for. */
const previews = [];
/** What the server works out otherwise in the next preview. */
let nextPreviewChange = {};

await loadFrappeModels(frappeModels, ({ path, body }) => {
  if (path.endsWith('run_doc_method')) {
    previews.push(body);
    const change = nextPreviewChange;
    nextPreviewChange = {};
    const checks = { make_auto_payment: 0, make_auto_stock_transfer: 0 };
    return { docs: [{ ...body.document, ...checks, ...change }] };
  }

  const name = decodeURIComponent(path).split('/').pop();
  const held = heldSales[name];
  return held ? { data: toSavedSale(name, held) } : { data: [] };
});

beforeEach(() => {
  fyo.singles.AccountingSettings = {
    enable_coupon_code: true,
    enable_loyalty_program: true,
  };
});

function toSavedSale(name, { party, loyalty_program, points, ...values }) {
  return {
    name,
    docstatus: 0,
    is_pos: 1,
    party,
    loyalty_program,
    available_loyalty_points: points,
    items: [{ name: `${name}-1`, item: 'Pen', quantity: 1 }],
    ...values,
  };
}

/** A sale of a Pen to Asha, whose program has 40 points left. */
function makeSale(values = {}) {
  const sale = newFrappeDoc('SalesInvoice', {
    is_pos: true,
    party: 'Asha',
    loyalty_program: 'Gold',
    available_loyalty_points: 40,
    items: [{ item: 'Pen', quantity: 1 }],
    ...values,
  });
  return sale;
}

const getGates = (sale) => [canApplyCoupon(sale), canRedeemLoyalty(sale)];

test("a reopened held sale shows its own customer's points", async () => {
  const asha = await getFrappeDoc('SalesInvoice', 'SINV-1001');
  const ravi = await getFrappeDoc('SalesInvoice', 'SINV-1002');

  assert.deepEqual(
    [asha.loyalty_program, asha.available_loyalty_points],
    ['Gold', 40]
  );
  assert.equal(canRedeemLoyalty(asha), true);
  assert.equal(canRedeemLoyalty(ravi), false);
});

const getOffers = (sale) => [isCouponOffered(sale), isLoyaltyOffered(sale)];

test('coupons and loyalty need an open sale with items and a customer', () => {
  assert.deepEqual(getGates(makeSale()), [true, true]);
  assert.deepEqual(getGates(makeSale({ items: [] })), [false, false]);
  assert.deepEqual(getGates(makeSale({ party: '' })), [false, false]);
  // The actions stay on offer, so their toasts can say what is missing.
  assert.deepEqual(getOffers(makeSale({ items: [], party: '' })), [true, true]);

  const submitted = makeSale();
  submitted.docstatus = 1;
  assert.deepEqual(getGates(submitted), [false, false]);
  assert.deepEqual(getOffers(submitted), [false, false]);
});

test('another price list is offered while the sale can change', () => {
  fyo.singles.AccountingSettings = { enable_price_list: true };
  const sale = makeSale();
  assert.equal(isPriceListOffered(sale), true);

  sale.docstatus = 1;
  assert.equal(isPriceListOffered(sale), false);
  fyo.singles.AccountingSettings = {};
  assert.equal(isPriceListOffered(makeSale()), false);
});

test('each gate follows its own feature', () => {
  fyo.singles.AccountingSettings = { enable_coupon_code: true };
  assert.deepEqual(getGates(makeSale()), [true, false]);

  fyo.singles.AccountingSettings = { enable_loyalty_program: true };
  assert.deepEqual(getGates(makeSale()), [false, true]);
});

test('loyalty also needs points to redeem on a sale, not a return', () => {
  const noPoints = makeSale({ available_loyalty_points: 0 });
  const noProgram = makeSale({ loyalty_program: null });
  const refund = makeSale({ return_against: 'SINV-0900' });

  for (const sale of [noPoints, noProgram, refund]) {
    assert.deepEqual(getGates(sale), [true, false]);
  }
});

const tenPercent = { sale_discount_type: 'Percent', sale_discount_percent: 10 };
const cashier = {
  canChangeRate: true,
  canEditDiscount: true,
  maxDiscountPercent: 0,
};

/** The only row of a sale with `values` on the row and `saleValues` on the sale. */
function makeRow(values = {}, saleValues = {}) {
  const sale = makeSale({
    items: [{ item: 'Pen', quantity: 1, amount: fyo.pesa(100), ...values }],
    ...saleValues,
  });
  return sale.items[0];
}

// covers: spec 0050 AC-1
test('a cart line takes a discount only when both switches allow it', () => {
  const { canDiscountRow } = posDiscounts;
  fyo.singles.AccountingSettings = { enable_discounting: true };
  assert.equal(canDiscountRow(makeRow(), cashier), true);
  assert.equal(
    canDiscountRow(makeRow(), { ...cashier, canEditDiscount: false }),
    false
  );
  assert.equal(canDiscountRow(makeRow({ is_free_item: true }), cashier), false);
  assert.equal(canDiscountRow(makeRow({ pricing_rule: 'R' }), cashier), false);
  assert.equal(
    canDiscountRow(makeRow({}, { return_against: 'SINV-1' }), cashier),
    false
  );
  const submitted = makeRow();
  submitted.parentdoc.docstatus = 1;
  assert.equal(canDiscountRow(submitted, cashier), false);

  fyo.singles.AccountingSettings = { enable_discounting: false };
  assert.equal(canDiscountRow(makeRow(), cashier), false);
});

// covers: spec 0050 AC-1, AC-3
test('a line discount is set, shown and taken off as one value', async () => {
  const { getDiscountLabel, getRowDiscount, setRowDiscount } = posDiscounts;
  const row = makeRow();
  assert.equal(getRowDiscount(row), null);

  await setRowDiscount(row, { type: 'Percent', value: 10 });
  const getLabel = () => getDiscountLabel(getRowDiscount(row), row.parentdoc);
  assert.equal(getLabel(), '10% off');
  await setRowDiscount(row, { type: 'Amount', value: fyo.pesa(5) });
  assert.match(getLabel(), /5\.00 off$/);
  assert.equal(row.item_discount_percent, 0);

  await setRowDiscount(row, null);
  assert.equal(getRowDiscount(row), null);
  assert.equal(row.set_item_discount_amount, false);
  clearTimeout(row.parentdoc._previewTimer);
});

// covers: spec 0050 AC-2, AC-7
test('a discount comes off the taxed total of a line where it applies after tax', () => {
  const { getUndiscountedAmount } = posDiscounts;
  const taxed = { item_taxed_total: fyo.pesa(118) };
  const getBase = (values) => getUndiscountedAmount(makeRow(taxed, values));
  assert.equal(getBase({ discount_after_tax: false }).float, 100);
  assert.equal(getBase({ discount_after_tax: true }).float, 118);
});

// covers: spec 0050 AC-13
test('a line takes no discount while the sale has one, and its sheet says why', () => {
  const { canDiscountRow, isSaleDiscountInTheWay } = posDiscounts;
  fyo.singles.AccountingSettings = { enable_discounting: true };
  const row = makeRow({}, { ...tenPercent });
  assert.equal(canDiscountRow(row, cashier), false);
  assert.equal(isSaleDiscountInTheWay(row, cashier), true);
  assert.equal(isSaleDiscountInTheWay(makeRow(), cashier), false);
});

// covers: spec 0050 AC-4
test('a POS sale with items is offered a discount, and keeps a way to remove one', () => {
  const { isSaleDiscountOffered } = posDiscounts;
  const noDiscounts = { ...cashier, canEditDiscount: false };
  fyo.singles.AccountingSettings = { enable_discounting: true };
  assert.equal(isSaleDiscountOffered(makeSale(), cashier), true);
  assert.equal(isSaleDiscountOffered(makeSale(), noDiscounts), false);
  assert.equal(isSaleDiscountOffered(makeSale(tenPercent), noDiscounts), true);
  for (const values of [
    { items: [] },
    { is_pos: false },
    { return_against: 'SINV-1' },
  ]) {
    assert.equal(isSaleDiscountOffered(makeSale(values), cashier), false);
  }
  const submitted = makeSale(tenPercent);
  submitted.docstatus = 1;
  assert.equal(isSaleDiscountOffered(submitted, cashier), false);
});

// covers: spec 0050 AC-13
test('a sale with a rule or line discount says why it takes no other', () => {
  const { getSaleDiscountBlock } = posDiscounts;
  const rule = 'A pricing rule or coupon already applies.';
  const line = 'Remove the item discounts first.';
  const withLine = { item: 'Pen', quantity: 1, item_discount_percent: 5 };
  assert.equal(getSaleDiscountBlock(makeSale()), '');
  assert.equal(getSaleDiscountBlock(makeSale({ items: [withLine] })), line);
  assert.equal(
    getSaleDiscountBlock(
      makeSale({ items: [withLine], is_pricing_rule_applied: true })
    ),
    rule
  );
  assert.equal(getSaleDiscountBlock(makeSale(tenPercent)), '');
});

/** An open POS sale and the toasts about its discount. */
async function openSale(t, values = {}) {
  const shown = [];
  const { warning } = toast;
  toast.warning = (message, { id }) =>
    id === 'pos-sale-discount-removed' && shown.push(message);
  const sale = shallowRef(makeSale({ currency: 'TZS', ...values }));
  const scope = effectScope();
  const saleDiscount = scope.run(() => usePOSSaleDiscount(() => sale.value));
  t.after(() => {
    scope.stop();
    toast.warning = warning;
  });
  return { sale, saleDiscount, shown };
}

/** Lets watchers and toasts run. */
const settle = () => new Promise((resolve) => setTimeout(resolve, 5));

/** Previews the sale as a POS server that drops its discount. */
async function drop(sale, values = {}) {
  nextPreviewChange = {
    sale_discount_type: null,
    sale_discount_percent: 0,
    sale_discount_amount: 0,
    ...values,
  };
  await sale.preview();
}

// covers: spec 0050 AC-3
test('a sale discount holds a percent or an amount, never both', async (t) => {
  const { getSaleDiscount } = posDiscounts;
  const { sale, saleDiscount, shown } = await openSale(t);
  await saleDiscount.set({ type: 'Percent', value: 10 });
  assert.deepEqual(getSaleDiscount(sale.value), { type: 'Percent', value: 10 });
  await saleDiscount.set({ type: 'Amount', value: fyo.pesa(5) });
  assert.equal(getSaleDiscount(sale.value).value.float, 5);
  assert.equal(sale.value.sale_discount_percent, 0);
  await saleDiscount.set({ type: 'Percent', value: 15 });
  assert.equal(sale.value.sale_discount_amount.float, 0);
  await saleDiscount.set(null);
  assert.equal(getSaleDiscount(sale.value), null);
  await settle();
  assert.deepEqual(shown, []);
});

// covers: spec 0050 AC-14, AC-15
test('a discount the server takes off says why, once', async (t) => {
  const { sale, saleDiscount, shown } = await openSale(t);
  await saleDiscount.set({ type: 'Percent', value: 10 });
  await settle();
  await drop(sale.value, { is_pricing_rule_applied: 1 });
  await settle();
  await saleDiscount.set({ type: 'Amount', value: fyo.pesa(50) });
  await settle();
  await drop(sale.value, { is_pricing_rule_applied: 0 });
  await settle();
  assert.deepEqual(shown, [
    'A pricing rule or coupon now applies, so the sale discount was removed.',
    'The sale discount was more than the sale, so it was removed.',
  ]);
});

// covers: spec 0050 AC-15
test('an emptied cart loses its discount at once, with no message', async (t) => {
  const { sale, saleDiscount, shown } = await openSale(t);
  await saleDiscount.set({ type: 'Percent', value: 10 });
  await settle();
  await sale.value.remove('items', 0);
  await settle();
  assert.equal(sale.value.items.length, 0);
  assert.equal(sale.value.sale_discount_type, null);
  assert.deepEqual(shown, []);
});

// covers: spec 0050 AC-22
test('a new currency takes off an amount and keeps a percent', async (t) => {
  const { sale, saleDiscount, shown } = await openSale(t, { currency: null });
  await saleDiscount.set({ type: 'Amount', value: fyo.pesa(5) });
  // The first currency is no change.
  sale.value.currency = 'TZS';
  await settle();
  assert.equal(sale.value.sale_discount_type, 'Amount');
  sale.value.currency = 'USD';
  await settle();
  assert.equal(sale.value.sale_discount_type, null);

  await saleDiscount.set({ type: 'Percent', value: 10 });
  sale.value.currency = 'TZS';
  await settle();
  assert.equal(sale.value.sale_discount_type, 'Percent');

  // The currency is the reason even when the same preview dropped it.
  await saleDiscount.set({ type: 'Amount', value: fyo.pesa(5) });
  await settle();
  await drop(sale.value, { currency: 'USD' });
  await settle();
  const message = 'The currency changed, so the sale discount was removed.';
  assert.deepEqual(shown, [message, message]);
});

test('another sale brings its own discount, with no message', async (t) => {
  const { sale, saleDiscount, shown } = await openSale(t);
  await saleDiscount.set({ type: 'Percent', value: 10 });
  sale.value = makeSale({ currency: 'USD' });
  await settle();
  sale.value = makeSale({ ...tenPercent, currency: 'TZS' });
  await settle();
  assert.deepEqual(shown, []);
  // A held sale's own discount is watched too.
  await drop(sale.value, { is_pricing_rule_applied: 1 });
  await settle();
  assert.equal(shown.length, 1);
});

test('a sale loaded again as saved gives no message', async (t) => {
  const { sale, saleDiscount, shown } = await openSale(t);
  await saleDiscount.set({ type: 'Percent', value: 10 });
  await settle();
  await saleDiscount.reload(async () => {
    await drop(sale.value);
    await settle();
  });
  await settle();
  assert.deepEqual(shown, []);
});

// covers: spec 0050 AC-24
test('only the sale open in the POS lets its previews take the discount off', async (t) => {
  const { sale, saleDiscount } = await openSale(t);
  const first = sale.value;
  const lastPreview = async (doc, kwargs) => {
    previews.length = 0;
    await doc.preview(kwargs);
    return previews[0].kwargs;
  };
  assert.deepEqual(await lastPreview(first), { drop_sale_discount: true });
  assert.deepEqual(await lastPreview(first, { check_coupons: true }), {
    check_coupons: true,
    drop_sale_discount: true,
  });

  sale.value = makeSale();
  assert.equal(first.isOpenInPOS, false);
  assert.equal(sale.value.isOpenInPOS, true);
  saleDiscount.setOpen(false);
  assert.equal((await lastPreview(sale.value))?.drop_sale_discount, undefined);
  assert.equal('isOpenInPOS' in sale.value.getMethodDocument(), false);
  saleDiscount.setOpen(true);
  assert.equal(sale.value.isOpenInPOS, true);
});

// covers: spec 0050 AC-15, AC-24
test('a sale edited while the POS is left keeps its discount', async (t) => {
  const { sale, saleDiscount, shown } = await openSale(t);
  await saleDiscount.set({ type: 'Amount', value: fyo.pesa(5) });
  await settle();
  saleDiscount.setOpen(false);
  sale.value.currency = 'USD';
  await settle();
  assert.equal(sale.value.sale_discount_type, 'Amount');

  // What the form saved is what the POS goes on from.
  saleDiscount.setOpen(true);
  await settle();
  assert.equal(sale.value.sale_discount_type, 'Amount');
  assert.deepEqual(shown, []);
  sale.value.currency = 'TZS';
  await settle();
  assert.equal(sale.value.sale_discount_type, null);
  assert.equal(shown.length, 1);

  // A cart emptied meanwhile still loses its discount before the next customer.
  await saleDiscount.set({ type: 'Percent', value: 10 });
  saleDiscount.setOpen(false);
  sale.value.items = [];
  await settle();
  assert.equal(sale.value.sale_discount_type, 'Percent');
  saleDiscount.setOpen(true);
  await settle();
  assert.equal(sale.value.sale_discount_type, null);
  assert.equal(shown.length, 1);
});

/** What holds a discount off 100, in a sale in USD. */
function getLimits({ base = 100, maximum = 0, left = null, given = 0 } = {}) {
  return {
    base: fyo.pesa(base),
    maximum,
    left: left === null ? null : fyo.pesa(left),
    given: fyo.pesa(given),
  };
}

/** The field's message for a typed value. */
function refuse(type, value, limits, currency = 'USD') {
  return posDiscounts.getDiscountError(
    { type, value: type === 'Amount' ? fyo.pesa(value) : value },
    getLimits(limits),
    makeSale({ currency })
  );
}

// covers: spec 0050 AC-19
test('a discount the server would refuse gets a message at the field', () => {
  assert.equal(refuse('Percent', 100), '');
  assert.equal(refuse('Amount', 100), '');
  assert.equal(
    refuse('Percent', 100.5),
    'Discount percent cannot be greater than 100.'
  );
  assert.match(
    refuse('Amount', 100.01),
    /^The discount cannot be more than .*100\.00\.$/
  );
  assert.equal(refuse('Percent', -1), 'Value cannot be negative.');
  assert.equal(refuse('Amount', -1), 'Value cannot be negative.');
  // Lowering a discount is no way past the basic checks.
  assert.equal(
    refuse('Amount', -1, { given: 50 }),
    'Value cannot be negative.'
  );
});

// covers: spec 0050 AC-19
test('a maximum percent hides quick picks above it and refuses more at the field', () => {
  const picks = (limits) =>
    posDiscounts.getQuickPercents(getLimits(limits), makeSale());
  assert.deepEqual(picks(), [5, 10, 15, 20]);
  assert.deepEqual(picks({ maximum: 12.5 }), [5, 10]);
  assert.deepEqual(picks({ maximum: 3 }), []);

  const limits = { base: 333.33, maximum: 12.5 };
  assert.equal(refuse('Percent', 12.5, limits), '');
  assert.equal(refuse('Percent', 13, limits), 'The maximum discount is 12.5%.');
  assert.match(refuse('Percent', 101, limits), /greater than 100/);
  // 41.66625, rounded as the server rounds it.
  assert.equal(refuse('Amount', 41.67, limits), '');
  assert.match(
    refuse('Amount', 41.68, limits),
    /^The maximum discount is 12\.5%\. The discount cannot be more than .*41\.67\.$/
  );
  assert.equal(refuse('Amount', 42, limits, 'JPY'), '');
  // 10.05% of 1 is 0.1005, which rounds below itself.
  assert.equal(refuse('Percent', 10.05, { base: 1, maximum: 10.05 }), '');
});

// covers: spec 0050 AC-28, AC-30
test('the lower of the two limits holds a discount, and is the one named', () => {
  const picks = (limits) =>
    posDiscounts.getQuickPercents(getLimits(limits), makeSale());
  assert.deepEqual(picks({ left: 10 }), [5, 10]);
  assert.deepEqual(picks({ left: 9.99 }), [5]);
  assert.deepEqual(picks({ left: 0 }), []);
  assert.deepEqual(picks({ left: 15, maximum: 10 }), [5, 10]);

  const amountIsLower = { left: 8, maximum: 10 };
  assert.equal(refuse('Percent', 8, amountIsLower), '');
  assert.equal(refuse('Amount', 8, amountIsLower), '');
  for (const [type, value] of [
    ['Percent', 9],
    ['Percent', 50],
    ['Amount', 8.01],
  ]) {
    assert.match(
      refuse(type, value, amountIsLower),
      /^The discount cannot be more than .*8\.00\.$/
    );
  }

  const percentIsLower = { left: 30, maximum: 10 };
  assert.equal(
    refuse('Percent', 50, percentIsLower),
    'The maximum discount is 10%.'
  );
  assert.match(
    refuse('Amount', 50, percentIsLower),
    /^The maximum discount is 10%\. .*10\.00\.$/
  );
});

// covers: spec 0050 AC-30
test('a value that takes off less than now is applied above either limit', () => {
  for (const limits of [
    { maximum: 10, given: 50 },
    { left: 10, given: 50 },
  ]) {
    assert.equal(refuse('Percent', 40, limits), '');
    assert.equal(refuse('Amount', 49.99, limits), '');
    assert.notEqual(refuse('Percent', 50, limits), '');
    assert.notEqual(refuse('Amount', 60, limits), '');
  }
});

/** A sale of 100 with cashier discounts of 30 on its Pen and 20 on its Ink. */
function makeLimitedSale(values = {}) {
  return makeSale({
    currency: 'USD',
    items: [
      { item: 'Pen', quantity: 1, cashier_discount: fyo.pesa(30) },
      { item: 'Ink', quantity: 1, cashier_discount: fyo.pesa(20) },
    ],
    has_cashier_discount_limit: true,
    cashier_discount_limit: fyo.pesa(60),
    cashier_discount_total: fyo.pesa(50),
    ...values,
  });
}

// covers: spec 0050 AC-29, AC-30
test('a discount may take what the others leave of the maximum amount', () => {
  const { getDiscountLeft } = posDiscounts;
  const sale = makeLimitedSale();
  const left = (sale, row) => getDiscountLeft(sale, row)?.float ?? null;
  assert.equal(left(sale, sale.items[0]), 40);
  assert.equal(left(sale, sale.items[1]), 30);
  assert.equal(left(sale), 60);

  // Never below nothing, and a limit that rounds to 0 is still one.
  const over = makeLimitedSale({ cashier_discount_limit: fyo.pesa(10) });
  assert.equal(left(over, over.items[0]), 0);
  assert.equal(
    left(makeLimitedSale({ cashier_discount_limit: fyo.pesa(0) })),
    0
  );
  const free = makeLimitedSale({ has_cashier_discount_limit: false });
  assert.equal(left(free, free.items[0]), null);
  assert.equal(left(free), null);
});

// covers: spec 0050 AC-19, AC-30
test('the sheet says the most it can take off, else the maximum percent', () => {
  const { getDiscountNote } = posDiscounts;
  const sale = makeLimitedSale();
  const note = (limits) => getDiscountNote(getLimits(limits), sale);
  assert.equal(note(), '');
  assert.equal(note({ maximum: 10 }), 'The maximum discount is 10%.');
  assert.match(note({ left: 40 }), /^You can take off up to .*40\.00\.$/);
  assert.match(note({ left: 40, maximum: 10 }), /up to .*10\.00\.$/);
  assert.match(note({ left: 400 }), /up to .*100\.00\.$/);
  assert.equal(
    note({ left: 0 }),
    'The other discounts on this sale already reach the maximum.'
  );
  const nothing = makeLimitedSale({ cashier_discount_limit: fyo.pesa(0) });
  assert.match(
    getDiscountNote(getLimits({ left: 0 }), nothing),
    /up to .*0\.00\.$/
  );
});

// covers: spec 0050 AC-29
test("the discount button and sheet show money in the sale's own currency", (t) => {
  const { formatSaleMoney } = posDiscounts;
  fyo.currencySymbols = { USD: '$', TZS: 'TSh' };
  t.after(() => (fyo.currencySymbols = {}));
  const inCurrency = (currency) =>
    formatSaleMoney(fyo.pesa(5), makeSale({ currency }));
  assert.equal(inCurrency('USD'), '$ 5.00');
  assert.equal(inCurrency('TZS'), 'TSh 5.00');
  assert.equal(
    posDiscounts.getDiscountLabel(
      { type: 'Amount', value: fyo.pesa(5) },
      makeSale({ currency: 'TZS' })
    ),
    'TSh 5.00 off'
  );
});

// covers: spec 0050 AC-31
test("a cashier's discount on a line that a rule takes over can only be removed", () => {
  const { canDiscountRow, isRowDiscountOffered, isRowDiscountOnlyRemovable } =
    posDiscounts;
  fyo.singles.AccountingSettings = { enable_discounting: true };
  const ruled = { pricing_rule: 'R', cashier_discount: fyo.pesa(5) };
  const gates = (row, permissions = cashier) => [
    canDiscountRow(row, permissions),
    isRowDiscountOnlyRemovable(row, permissions),
    isRowDiscountOffered(row, permissions),
  ];
  assert.deepEqual(gates(makeRow(ruled)), [false, true, true]);
  assert.deepEqual(gates(makeRow()), [true, false, true]);

  const none = [false, false, false];
  // The rule's own discount is not the cashier's.
  const byRule = { pricing_rule: 'R', item_discount_percent: 10 };
  assert.deepEqual(gates(makeRow(byRule)), none);
  assert.deepEqual(gates(makeRow({ ...ruled, is_free_item: true })), none);
  assert.deepEqual(gates(makeRow(ruled, tenPercent)), none);
  assert.deepEqual(gates(makeRow(ruled, { return_against: 'S-1' })), none);
  assert.deepEqual(
    gates(makeRow(ruled), { ...cashier, canEditDiscount: false }),
    none
  );
  const submitted = makeRow(ruled);
  submitted.parentdoc.docstatus = 1;
  assert.deepEqual(gates(submitted), none);
});

// covers: spec 0050 AC-31
test('a submitted sale has no warning, whatever the limits are now', () => {
  const { getDiscountLimitMessage } = posDiscounts;
  const sale = makeSale({ discount_limit_message: 'Too much.' });
  assert.equal(getDiscountLimitMessage(sale), 'Too much.');
  sale.docstatus = 1;
  assert.equal(getDiscountLimitMessage(sale), '');
  assert.equal(getDiscountLimitMessage(makeSale()), '');
});

// covers: spec 0050 AC-32
test('a held sale is read again when it opens, also with unsaved edits', async () => {
  const pos = {
    ...POS.methods,
    saleDiscount: { reload: (load) => load() },
    toggleModal: () => {},
  };
  const open = async () => {
    await pos.selectedInvoiceName({ name: 'SINV-1003', docstatus: 0 });
    return posDiscounts.getDiscountLimitMessage(pos.sinvDoc);
  };
  heldSales['SINV-1003'] = { party: 'Asha', points: 0 };
  assert.equal(await open(), '');

  heldSales['SINV-1003'].discount_limit_message = 'Too much.';
  assert.equal(await open(), 'Too much.');

  await pos.sinvDoc.set('remarks', 'Edited');
  clearTimeout(pos.sinvDoc._previewTimer);
  heldSales['SINV-1003'].discount_limit_message = 'Still too much.';
  assert.equal(await open(), 'Still too much.');
});
