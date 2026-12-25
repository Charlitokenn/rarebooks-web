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
  getSearchFields,
  getSearchFilters,
  getSidebarConfig,
  onlineOrders,
  stubFrappe,
  toast,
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
  assert.deepEqual(getSearchFields('OnlineOrder'), ['buyer_name', 'phone']);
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

// covers: AC-1, AC-21
test('the sidebar hides Online Orders from a user who may not read them', () => {
  const kept = fyo.store.permissions;
  const shows = (canRead) => {
    fyo.store.permissions = {
      doctypes: {
        OnlineOrder: 'Books Online Order',
        SalesQuote: 'Books Sales Quote',
      },
      user: { can_read: canRead },
    };
    return getSidebarConfig()
      .flatMap(({ items }) => items ?? [])
      .some(({ name }) => name === 'online-orders');
  };
  try {
    assert.equal(shows(['Books Sales Quote', 'Books Online Order']), true);
    assert.equal(shows(['Books Sales Quote']), false);
  } finally {
    fyo.store.permissions = kept;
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

// covers: AC-5
test('a payment is sent as the days staff picked, or says what is missing', () => {
  const { getEmptyPayment, getPaymentValues } = onlineOrders;
  assert.equal(
    getPaymentValues(getEmptyPayment(null)),
    'Pick a payment method.'
  );
  assert.equal(
    getPaymentValues({ ...getEmptyPayment('M-Pesa'), paid_on: null }),
    'Pick the date the buyer paid.'
  );
  // The browser's own calendar day, never moved by a time zone.
  assert.deepEqual(
    getPaymentValues({
      payment_method: 'M-Pesa',
      paid_on: new Date(2026, 11, 5),
      reference: '  QX12 ',
      clearance_date: new Date(2026, 11, 31, 23, 59),
    }),
    {
      payment_method: 'M-Pesa',
      paid_on: '2026-12-05',
      reference: 'QX12',
      clearance_date: '2026-12-31',
    }
  );
  const cash = getPaymentValues({
    ...getEmptyPayment('Cash'),
    reference: '   ',
  });
  assert.equal(cash.reference, null);
  assert.equal(cash.clearance_date, null);
});

// covers: AC-5
test("a payment starts on the site's today, not the browser's", (context) => {
  // 20:00 UTC is already the next day in the site's zone, Asia/Kolkata.
  context.mock.timers.enable({
    apis: ['Date'],
    now: new Date('2026-12-24T20:00:00Z'),
  });
  const { getEmptyPayment, getPaymentValues } = onlineOrders;
  const values = getPaymentValues(getEmptyPayment('Cash'));
  assert.equal(values.paid_on, '2026-12-25');
});

// covers: AC-13
test('a cancel needs a reason, and Other needs a note', () => {
  const { getCancelProblem, getEmptyCancel } = onlineOrders;
  assert.equal(getCancelProblem(getEmptyCancel()), 'Pick a reason.');
  assert.equal(getCancelProblem({ reason: 'Not paid', note: '' }), '');
  for (const note of ['', '  ']) {
    assert.equal(
      getCancelProblem({ reason: 'Other', note }),
      'Write a note that says why.'
    );
  }
  assert.equal(getCancelProblem({ reason: 'Other', note: 'Closed' }), '');
});

// covers: AC-12
test('a shortage names the place that has enough only when there is one', () => {
  const { getShortageText } = onlineOrders;
  const shortage = {
    item: 'Hammer',
    here: '0',
    needed: '2',
    location: 'Town',
    elsewhere: null,
  };
  assert.equal(getShortageText(shortage), 'Hammer: 0 of 2 at Town.');
  assert.equal(
    getShortageText({ ...shortage, elsewhere: 'Warehouse' }),
    'Hammer: 0 of 2 at Town. Warehouse has enough.'
  );
});

/** An open order on the screen, whose next read of the server's fields gives `fresh`. */
function shownOrder(fresh = {}) {
  const order = orderOf({ status: 'Open', is_paid: 0 });
  order._notInserted = false;
  order.details = details();
  order.refresh = async () => Object.assign(order, fresh);
  return order;
}

/** Answers `order_details`, and gives `answer` to the action itself. */
const answerActionWith = (answer) =>
  stubFrappe(({ path }) =>
    path.endsWith('order_details') ? { message: details() } : answer()
  );
const refusal = () => ({
  status: 417,
  body: {
    exc_type: 'ValidationError',
    _server_messages: JSON.stringify([
      JSON.stringify({ message: 'Pick a customer.' }),
    ]),
  },
});

// covers: AC-15
test('a refused action keeps its dialog only while the order is as shown', async () => {
  const { tryOrderAction } = onlineOrders;
  answerActionWith(refusal);
  assert.deepEqual(await tryOrderAction(shownOrder(), 'change_customer'), {
    message: 'Pick a customer.',
    hasChanged: false,
  });
  for (const fresh of [{ status: 'Cancelled' }, { is_paid: 1 }]) {
    const failure = await tryOrderAction(shownOrder(fresh), 'change_customer');
    assert.equal(failure.hasChanged, true, JSON.stringify(fresh));
  }
});

// covers: AC-15
test('an action nobody answered says it may have worked, and closes its dialog', async () => {
  const { tryOrderAction } = onlineOrders;
  const noAnswer =
    'No answer came back, so it may have worked. Check it before you try again.';
  stubFrappe(() => {
    throw new TypeError('Failed to fetch');
  });
  assert.deepEqual(await tryOrderAction(shownOrder(), 'fulfil'), {
    message: noAnswer,
    hasChanged: true,
  });
  // A gateway's own page is no answer from Books either.
  answerActionWith(() => ({ status: 504, body: {} }));
  const failure = await tryOrderAction(shownOrder(), 'fulfil');
  assert.equal(failure.message, noAnswer);
});

// covers: AC-8, AC-15
test('keep longer runs at once and says so, and never while another action runs', async (context) => {
  const { runOrderAction } = onlineOrders;
  const said = [];
  context.mock.method(toast, 'success', (message) => said.push(message));
  const requests = answerActionWith(() => ({ message: details() }));

  const busy = shownOrder();
  busy.isActing = true;
  await runOrderAction(busy, 'keep_longer');
  await runOrderAction(busy, 'fulfil');
  assert.equal(busy.openDialog, null);
  assert.deepEqual(requests, []);

  const order = shownOrder({ hold_until: later });
  await runOrderAction(order, 'fulfil');
  assert.equal(order.openDialog, 'fulfil');
  assert.deepEqual(requests, []);

  await runOrderAction(order, 'keep_longer');
  assert.deepEqual(
    requests.map(({ path }) => path.split('.').at(-1)),
    ['keep_longer', 'order_details']
  );
  assert.equal(said.length, 1);
  assert.match(said[0], /^Kept until \S/);
});
