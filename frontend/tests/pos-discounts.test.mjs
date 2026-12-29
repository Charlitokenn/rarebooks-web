import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';
import { loadFrappeModels } from './helpers/frappeModels.mjs';
import {
  effectScope,
  frappeModels,
  fyo,
  getFrappeDoc,
  newFrappeDoc,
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

function toSavedSale(name, { party, loyalty_program, points }) {
  return {
    name,
    docstatus: 0,
    is_pos: 1,
    party,
    loyalty_program,
    available_loyalty_points: points,
    items: [{ name: `${name}-1`, item: 'Pen', quantity: 1 }],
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
  assert.equal(getDiscountLabel(getRowDiscount(row)), '10% off');
  await setRowDiscount(row, { type: 'Amount', value: fyo.pesa(5) });
  assert.match(getDiscountLabel(getRowDiscount(row)), /5\.00 off$/);
  assert.equal(row.item_discount_percent, 0);

  await setRowDiscount(row, null);
  assert.equal(getRowDiscount(row), null);
  assert.equal(row.set_item_discount_amount, false);
  clearTimeout(row.parentdoc._previewTimer);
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

// covers: spec 0050 AC-19
test('a discount the server would refuse gets a message at the field', () => {
  const { getDiscountError } = posDiscounts;
  const base = fyo.pesa(100);
  const percent = (value) => getDiscountError({ type: 'Percent', value }, base);
  const amount = (value) =>
    getDiscountError({ type: 'Amount', value: fyo.pesa(value) }, base);
  assert.deepEqual([percent(100), amount(100)], ['', '']);
  assert.equal(percent(100.5), 'Discount percent cannot be greater than 100.');
  assert.match(
    amount(100.01),
    /^The discount cannot be more than .*100\.00\.$/
  );
  assert.equal(percent(-1), 'Value cannot be negative.');
  assert.equal(amount(-1), 'Value cannot be negative.');
});

// covers: spec 0050 AC-19
test('a maximum hides quick picks above it and refuses more at the field', () => {
  const { getDiscountError, getQuickPercents } = posDiscounts;
  assert.deepEqual(getQuickPercents(), [5, 10, 15, 20]);
  assert.deepEqual(getQuickPercents(12.5), [5, 10]);
  assert.deepEqual(getQuickPercents(3), []);

  const refuse = (type, value, currency = 'USD') =>
    getDiscountError(
      { type, value: type === 'Amount' ? fyo.pesa(value) : value },
      fyo.pesa(333.33),
      { maximum: 12.5, currency }
    );
  assert.equal(refuse('Percent', 12.5), '');
  assert.equal(refuse('Percent', 13), 'The maximum discount is 12.5%.');
  assert.match(refuse('Percent', 101), /greater than 100/);
  // 41.66625, rounded as the server rounds it.
  assert.equal(refuse('Amount', 41.67), '');
  assert.match(
    refuse('Amount', 41.68),
    /^The maximum discount is 12\.5%\. The discount cannot be more than .*41\.67\.$/
  );
  assert.equal(refuse('Amount', 42, 'JPY'), '');
});
