import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  address,
  language,
  router,
  stubFrappe,
  toast,
} from './helpers/frappe.mjs';

const TEMPORARY = 'https://rb-3fa9c2d1.frappe.cloud';
const PRIMARY = 'https://acme.rarebooks.cc';
const START_MOVE = '/api/method/frappe_books.subscription.address.start_move';

test('a site that is not hosted is never on a temporary address and shows no line', () => {
  // covers: spec 0038 AC-11, AC-14
  assert.equal(address.isOnTemporaryAddress(null, TEMPORARY), false);
  assert.equal(address.getTemporaryAddressMessage(null, TEMPORARY), null);
});

test('any origin other than the primary address is temporary', () => {
  // covers: spec 0038 AC-12, AC-14
  const before = { primary_host: null, planned_host: 'acme.rarebooks.cc' };
  const after = { primary_host: PRIMARY, planned_host: 'acme.rarebooks.cc' };
  assert.equal(address.isOnTemporaryAddress(before, TEMPORARY), true);
  assert.equal(address.isOnTemporaryAddress(after, TEMPORARY), true);
  assert.equal(address.isOnTemporaryAddress(after, PRIMARY), false);
});

test('the line names the planned address, or the permanent one without it', () => {
  // covers: spec 0038 AC-13
  assert.equal(
    address.getTemporaryAddressMessage(
      { primary_host: null, planned_host: 'acme.rarebooks.cc' },
      TEMPORARY
    ),
    "You're on a temporary address. We'll move you to acme.rarebooks.cc automatically, usually within the hour."
  );
  assert.equal(
    address.getTemporaryAddressMessage(
      { primary_host: null, planned_host: null },
      TEMPORARY
    ),
    "You're on a temporary address. We'll move you to your permanent address automatically."
  );
  assert.equal(
    address.getTemporaryAddressMessage(
      { primary_host: PRIMARY, planned_host: 'acme.rarebooks.cc' },
      TEMPORARY
    ),
    null,
    'no line once the primary address exists; the app moves instead'
  );
});

test('with nothing unsaved the app moves at once, signed in, to the same path', async () => {
  // covers: spec 0038 AC-12
  const toasts = [];
  toast.info = (message) => toasts.push(message);
  const assigned = [];
  window.location.origin = TEMPORARY;
  window.location.assign = (url) => assigned.push(url);
  window.frappe.boot.books.address = {
    primary_host: PRIMARY,
    planned_host: 'acme.rarebooks.cc',
  };
  const moveUrl = `${PRIMARY}/api/method/frappe_books.subscription.address.take_move?token=abc`;
  const requests = stubFrappe(({ path }) =>
    path === START_MOVE ? { message: { url: moveUrl } } : {}
  );
  const forget = language.registerUnsavedWork(() => true);
  // The router is a stub in node tests: the move needs its hook, the current route and its base.
  const afterEach = [];
  router.afterEach = (hook) => afterEach.push(hook);
  router.currentRoute = { value: { fullPath: '/sales-invoice?tab=items' } };
  router.resolve = (path) => ({ href: `/books${path}` });

  try {
    address.watchForPrimaryAddress();
    await new Promise((resolve) => setTimeout(resolve, 50));
    assert.deepEqual(assigned, [], 'never while a form has unsaved edits');

    forget();
    afterEach.forEach((hook) => hook());
    await new Promise((resolve) => setTimeout(resolve, 2_300));
    assert.deepEqual(toasts, ['Moving you to acme.rarebooks.cc']);
    const start = requests.find(({ path }) => path === START_MOVE);
    assert.ok(start, 'start_move was asked for a move URL');
    assert.equal(start.body.path, '/books/sales-invoice?tab=items');
    assert.deepEqual(assigned, [moveUrl]);
  } finally {
    forget();
    delete window.frappe.boot.books.address;
  }
});
