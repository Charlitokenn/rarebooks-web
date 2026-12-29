import assert from 'node:assert/strict';
import test, { afterEach } from 'node:test';
import { getTabGroups } from '../src/mobile/tabGroups.ts';
import { fyo, getSidebarConfig } from './helpers/frappe.mjs';

const { permissions } = fyo.store;
const { InventorySettings } = fyo.singles;
afterEach(() => {
  fyo.store.permissions = permissions;
  fyo.singles.InventorySettings = InventorySettings;
});

/** The real sidebar of a user with these rights. */
function sidebarFor({
  pos,
  canOpenShift = true,
  canRead = ['Sales', 'Purchase'],
}) {
  fyo.singles.InventorySettings = { enable_point_of_sale: pos };
  fyo.store.permissions = {
    doctypes: {
      SalesInvoice: 'Books Sales Invoice',
      PurchaseInvoice: 'Books Purchase Invoice',
      POSOpeningShift: 'Books Pos Opening Shift',
    },
    user: {
      can_read: canRead.map((kind) => `Books ${kind} Invoice`),
      can_create: canOpenShift ? ['Books Pos Opening Shift'] : [],
    },
  };
  window.frappe.boot.allowed_reports = { 'Books General Ledger': {} };
  const groups = getSidebarConfig();
  delete window.frappe.boot.allowed_reports;
  return groups;
}

const tabsFor = (user) => getTabGroups(sidebarFor(user));

const names = (tabs) => tabs.map(({ name }) => name);

// covers: AC-1
test('POS takes the place of Purchases for a user the sidebar offers it to', () => {
  const tabs = tabsFor({ pos: true });
  assert.deepEqual(names(tabs), ['dashboard', 'sales', 'pos', 'reports']);

  const { label, icon, route } = tabs[2];
  assert.deepEqual(
    { label, icon, route },
    { label: 'POS', icon: 'lucide-store', route: '/pos' }
  );
});

// covers: AC-2, AC-3
test('Purchases keeps its tab with POS off, or without the right to open a shift', () => {
  const expected = ['dashboard', 'sales', 'purchases', 'reports'];
  assert.deepEqual(names(tabsFor({ pos: false })), expected);
  assert.deepEqual(
    names(tabsFor({ pos: true, canOpenShift: false })),
    expected
  );
});

// covers: AC-4
test('a place with no group is left out and the others keep their order', () => {
  assert.deepEqual(names(tabsFor({ pos: false, canRead: ['Sales'] })), [
    'dashboard',
    'sales',
    'reports',
  ]);
  assert.deepEqual(names(tabsFor({ pos: true, canRead: [] })), [
    'dashboard',
    'pos',
    'reports',
  ]);
});

// covers: AC-6
test('picking the tabs leaves the sidebar with both groups in its own order', () => {
  const groups = sidebarFor({ pos: true });
  getTabGroups(groups);
  assert.deepEqual(names(groups), [
    'dashboard',
    'sales',
    'purchases',
    'reports',
    'pos',
  ]);
});
