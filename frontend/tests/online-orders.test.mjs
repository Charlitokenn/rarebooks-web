import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  List,
  ListFilters,
  fyo,
  getActionsForDoc,
  getFilterFields,
  getModel,
  getSchema,
  getSearchFilters,
  getSidebarConfig,
  stubFrappe,
} from './helpers/frappe.mjs';
import { loadFrappeModels } from './helpers/models.mjs';

await loadFrappeModels();

const OnlineOrder = getModel('OnlineOrder');
const orderOf = (values) =>
  new OnlineOrder(getSchema('OnlineOrder'), { name: 'WEB-1', ...values }, fyo);
const past = new Date(Date.now() - 60_000);
const later = new Date(Date.now() + 60_000);

// covers: AC-3
test('one pill says where an order stands', () => {
  const open = { status: 'Open', is_paid: 0, hold_until: later };
  const cases = [
    [open, 'Waiting for payment', 'amber'],
    [
      { ...open, pay_on_delivery: 1, fulfilment: 'Delivery' },
      'Pay on delivery',
      'blue',
    ],
    [
      { ...open, pay_on_delivery: 1, fulfilment: 'Pickup' },
      'Pay on pickup',
      'blue',
    ],
    [{ ...open, hold_until: past, pay_on_delivery: 1 }, 'Hold ended', 'gray'],
    [{ status: 'Open', is_paid: 1, hold_until: null }, 'Paid', 'green'],
    [{ status: 'Fulfilled', is_paid: 0 }, 'Fulfilled', 'green'],
    [{ status: 'Expired', hold_until: past }, 'Expired', 'gray'],
    [{ status: 'Cancelled', is_paid: 0 }, 'Cancelled', 'red'],
    [{ status: 'Cancelled', is_paid: 1 }, 'Cancelled, was paid', 'red'],
  ];
  const { badge } = OnlineOrder.getListViewSettings(fyo).columns[1];
  for (const [values, label, theme] of cases) {
    assert.deepEqual(badge(values), { label, theme });
    assert.deepEqual(orderOf(values).statusBadge, { label, theme });
  }
});

// covers: AC-1
test('the list opens on open orders and a search can look past that', () => {
  const { columns, openFilters } = OnlineOrder.getListViewSettings(fyo);
  assert.deepEqual(
    columns.map((column) => column.fieldname ?? column),
    ['name', 'status', 'buyer_name', 'grand_total', 'fulfilment', 'date']
  );
  assert.deepEqual(openFilters, [['status', '=', 'Open']]);
  const fields = getFilterFields(getSchema('OnlineOrder').fields, columns);
  assert.ok(fields.some(({ fieldname }) => fieldname === 'status'));

  const filters = new ListFilters('OnlineOrder');
  assert.equal(filters.filterSet.rows.length, 1);
  assert.equal(new ListFilters('SalesInvoice').filterSet.rows.length, 0);

  assert.deepEqual(getSearchFilters(' 0713 ', ['name', 'phone']), [
    ['name', 'like', '%0713%'],
    ['phone', 'like', '%0713%'],
  ]);
  assert.deepEqual(getSearchFilters('  ', ['name']), []);
});

// covers: AC-1, AC-20
test('the sidebar shows Online Orders once the store was opened', () => {
  const sales = () =>
    getSidebarConfig()
      .find(({ name }) => name === 'sales')
      .items.map(({ name }) => name);
  assert.equal(sales()[sales().indexOf('sales-quotes') + 1], 'online-orders');

  window.frappe.boot.books.store_opened = false;
  try {
    assert.ok(!sales().includes('online-orders'));
  } finally {
    window.frappe.boot.books.store_opened = true;
  }
});

// covers: AC-2
test('nobody edits, copies or makes an order, and its secrets are not in the form', () => {
  const order = orderOf({ status: 'Open' });
  order._notInserted = false;
  assert.equal(order.canWrite, false);
  assert.equal(order.canMakeNew, false);
  const fieldnames = getSchema('OnlineOrder').fields.map((f) => f.fieldname);
  assert.ok(!fieldnames.includes('token'));
  assert.ok(!fieldnames.includes('request_key'));
  const labels = getActionsForDoc(order).map(({ label }) => label);
  assert.ok(!labels.includes('Duplicate'));
  assert.ok(!labels.some((label) => label.startsWith('New')));
});

const details = (values = {}) => ({
  status: 'Open',
  is_paid: 0,
  hold_ended: false,
  actions: ['mark_paid', 'fulfil', 'keep_longer', 'change_customer', 'cancel'],
  shortages: [],
  locations: [],
  ship_from: null,
  payment_method: null,
  sales_invoice: null,
  whatsapp_url: '',
  phone: '',
  page_url: '',
  history: [],
  ...values,
});

// covers: AC-4
test('only the actions the server names show, its first one as the main button', () => {
  const order = orderOf({ status: 'Open' });
  order._notInserted = false;
  const own = () =>
    getActionsForDoc(order).filter(({ type }) => type === 'primary');
  assert.deepEqual(own(), []);

  order.details = details();
  assert.deepEqual(
    own().map(({ label }) => label),
    ['Mark as paid', 'Fulfil', 'Keep longer', 'Change customer', 'Cancel order']
  );
  const main = () =>
    own()
      .filter(({ nextStep }) => nextStep)
      .map(({ label }) => label);
  assert.deepEqual(main(), ['Mark as paid']);

  order.details = details({ actions: ['fulfil', 'mark_unpaid', 'cancel'] });
  assert.deepEqual(main(), ['Fulfil']);

  order.details = details({ actions: [] });
  assert.deepEqual(own(), []);
});

// covers: AC-15
test('an action with no answer reads the order again and leaves no old button', async () => {
  const order = orderOf({ status: 'Open' });
  order._notInserted = false;
  order.refresh = async () => {};
  order.details = details();
  const requests = stubFrappe(() => {
    throw new TypeError('Failed to fetch');
  });
  await assert.rejects(order.act('fulfil', { money: 'paid' }));
  assert.deepEqual(
    requests.map(({ path }) => path.split('.').at(-1)),
    ['fulfil', 'order_details']
  );
  assert.equal(order.details, null);
  assert.equal(order.detailsFailed, true);
  assert.equal(order.isActing, false);
});

// covers: AC-16
test('no more than 100 orders can be picked', () => {
  const emitted = [];
  const list = {
    maxSelected: 100,
    selectedItems: [],
    $emit: (...args) => emitted.push(args),
  };
  const names = Array.from({ length: 101 }, (_, index) => `WEB-${index}`);
  List.methods.updateSelection.call(list, names.slice(0, 100));
  assert.equal(list.selectedItems.length, 100);
  assert.ok(!emitted.some(([event]) => event === 'too-many-selected'));

  List.methods.updateSelection.call(list, names);
  assert.deepEqual(list.selectedItems, names.slice(0, 100));
  assert.ok(emitted.some(([event]) => event === 'too-many-selected'));
});
