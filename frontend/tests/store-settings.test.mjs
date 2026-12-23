import assert from 'node:assert/strict';
import { test } from 'node:test';
import { getBooksMeta } from './helpers/doctypes.mjs';
import {
  canOpen,
  frappeModels,
  fyo,
  getSchema,
  getSidebarConfig,
  loadFrappeDocTypes,
  newFrappeDoc,
  registerFrappeModels,
  stubFrappe,
} from './helpers/frappe.mjs';

stubFrappe(({ path, body }) =>
  path.endsWith('get_books_meta')
    ? { message: getBooksMeta(body.doctypes) }
    : { data: [] }
);
registerFrappeModels({
  StoreSettings: frappeModels.StoreSettings,
  AccountingSettings: frappeModels.AccountingSettings,
});
await loadFrappeDocTypes();

function withInventory(on, run) {
  const settings = fyo.singles.AccountingSettings;
  fyo.singles.AccountingSettings = { enable_inventory: on };
  try {
    run();
  } finally {
    fyo.singles.AccountingSettings = settings;
  }
}

function withRights(canRead, run) {
  const previous = fyo.store.permissions;
  fyo.store.permissions = {
    doctypes: {
      StoreSettings: 'Books Store Settings',
      AccountingSettings: 'Books Accounting Settings',
    },
    user: { can_read: canRead ? ['Books Store Settings'] : [] },
  };
  try {
    run();
  } finally {
    fyo.store.permissions = previous;
  }
}

// covers: AC-2
test('the Online Store screen groups its fields into its sections', () => {
  const sections = new Map();
  for (const { fieldname, section, meta } of getSchema('StoreSettings')
    .fields) {
    if (meta) continue;
    if (!sections.has(section)) sections.set(section, []);
    sections.get(section).push(fieldname);
  }
  assert.deepEqual(
    [...sections.keys()],
    ['General', 'Delivery and pickup', 'Payments', 'Contact']
  );
  assert.ok(
    !sections.get('General').includes('prefilled'),
    'prefilled stays hidden'
  );
});

// covers: AC-2
test('payment options and pickup points open each row in the row editor', () => {
  const fields = getSchema('StoreSettings').fields;
  for (const fieldname of ['payment_options', 'pickup_points']) {
    const field = fields.find((f) => f.fieldname === fieldname);
    assert.equal(field.edit, true, fieldname);
  }
});

// covers: AC-3, AC-17, AC-23
test('locations are asked for only while inventory is on', async () => {
  const settings = newFrappeDoc('StoreSettings');
  await settings.append('pickup_points', {});
  const [point] = settings.pickup_points;
  withInventory(false, () => {
    assert.equal(settings.hidden.delivery_location(), true);
    assert.equal(point.hidden.location(), true);
  });
  withInventory(true, () => {
    assert.equal(settings.hidden.delivery_location(), false);
    assert.equal(point.hidden.location(), false);
  });
});

// covers: AC-2
test('the Online Store sidebar entry shows only to those who can read the store settings', () => {
  const hasEntry = () =>
    getSidebarConfig().some(({ route }) => route === '/online-store');
  withRights(true, () => {
    assert.equal(canOpen('/online-store'), true);
    assert.equal(hasEntry(), true);
  });
  withRights(false, () => {
    assert.equal(canOpen('/online-store'), false);
    assert.equal(hasEntry(), false);
  });
});
