import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  address,
  language,
  router,
  stubFrappe,
  toast,
} from './helpers/frappe.mjs';

const PRIMARY = 'https://acme.rarebooks.cc';
const START_MOVE = '/api/method/frappe_books.subscription.address.start_move';

const SITE = 'rb-3fa9c2d1.frappe.cloud';
const BEFORE = { primary_host: null, planned_host: 'acme.rarebooks.cc' };
const AFTER = { primary_host: PRIMARY, planned_host: 'acme.rarebooks.cc' };

test('a site that is not hosted is never on a temporary address and shows no line', () => {
  // covers: spec 0038 AC-11, AC-14
  assert.equal(address.isOnTemporaryAddress(null, SITE, SITE), false);
  assert.equal(address.getTemporaryAddressMessage(null, SITE, SITE), null);
});

test('only the own Frappe Cloud name of the site is the temporary address', () => {
  // covers: spec 0038 AC-8, AC-14
  assert.equal(address.isOnTemporaryAddress(BEFORE, SITE, SITE), true);
  assert.equal(address.isOnTemporaryAddress(AFTER, SITE, SITE), true);
  assert.equal(
    address.isOnTemporaryAddress(AFTER, 'acme.rarebooks.cc', SITE),
    false
  );
  assert.equal(
    address.isOnTemporaryAddress(BEFORE, `www.${SITE}`, SITE),
    false
  );
});

test('a stale cached boot on the primary address shows no line and no gate', () => {
  // covers: spec 0038 AC-13, AC-14 (Frappe caches each user's boot, so primary_host may still read null)
  assert.equal(
    address.isOnTemporaryAddress(BEFORE, 'acme.rarebooks.cc', SITE),
    false
  );
  assert.equal(
    address.getTemporaryAddressMessage(BEFORE, 'acme.rarebooks.cc', SITE),
    null
  );
});

test('the line names the planned address, or the permanent one without it', () => {
  // covers: spec 0038 AC-13
  assert.equal(
    address.getTemporaryAddressMessage(BEFORE, SITE, SITE),
    "You're on a temporary address. We'll move you to acme.rarebooks.cc automatically, usually within the hour."
  );
  assert.equal(
    address.getTemporaryAddressMessage(
      { primary_host: null, planned_host: null },
      SITE,
      SITE
    ),
    "You're on a temporary address. We'll move you to your permanent address automatically."
  );
  assert.equal(
    address.getTemporaryAddressMessage(AFTER, SITE, SITE),
    null,
    'no line once the primary address exists; the app moves instead'
  );
});

test('with nothing unsaved the app moves at once, signed in, to the same path', async () => {
  // covers: spec 0038 AC-12
  const toasts = [];
  toast.info = (message) => toasts.push(message);
  const assigned = [];
  window.location.origin = `https://${SITE}`;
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
