import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';
import { loadFrappeModels } from './helpers/frappeModels.mjs';
import {
  frappeModels,
  fyo,
  getFrappeDoc,
  newFrappeDoc,
  posDiscounts,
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

await loadFrappeModels(frappeModels, ({ path }) => {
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

const cashier = { canChangeRate: true, canEditDiscount: true };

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
