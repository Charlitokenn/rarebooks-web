import assert from 'node:assert/strict';
import { test } from 'node:test';
import { getBooksMeta } from './helpers/doctypes.mjs';
import {
  analytics,
  canOpen,
  frappeModels,
  fyo,
  getSchema,
  getSidebarConfig,
  loadFrappeDocTypes,
  loadSaved,
  newFrappeDoc,
  registerFrappeModels,
  stubFrappe,
} from './helpers/frappe.mjs';

// What the server's preview answers; a test sets it.
let previewed = (document) => document;
const previewCalls = [];
stubFrappe(({ path, body }) => {
  if (path.endsWith('get_books_meta')) {
    return { message: getBooksMeta(body.doctypes) };
  }
  if (path.endsWith('run_doc_method')) {
    previewCalls.push(body.method);
    return { docs: [previewed(body.document)] };
  }
  return { data: [] };
});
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

async function withRights(canRead, run) {
  const previous = fyo.store.permissions;
  fyo.store.permissions = {
    doctypes: {
      StoreSettings: 'Books Store Settings',
      AccountingSettings: 'Books Accounting Settings',
    },
    user: { can_read: canRead ? ['Books Store Settings'] : [] },
  };
  try {
    await run();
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
    [
      'General',
      'Look',
      'Delivery and pickup',
      'Payments',
      'Contact',
      'Policies',
      'Ad tracking',
    ]
  );
  assert.ok(
    !sections.get('General').includes('prefilled'),
    'prefilled stays hidden'
  );
  // covers: spec 0047 AC-14, spec 0048 AC-9
  assert.deepEqual(
    [...sections.values()]
      .flat()
      .filter((name) => /^(share|logo|banner)_/.test(name)),
    [],
    'the copies the server makes stay hidden'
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

// covers: AC-13, AC-23
test('the row editor offers every field of a payment option and a pickup point', async () => {
  const settings = newFrappeDoc('StoreSettings');
  for (const fieldname of ['payment_options', 'pickup_points']) {
    await settings.append(fieldname, {});
    const { schema } = settings[fieldname][0];
    const own = schema.fields.filter(({ meta }) => !meta);
    assert.deepEqual(
      [...(schema.quickEditFields ?? schema.tableFields)].sort(),
      own
        .map((field) => field.fieldname)
        .filter((f) => f !== 'name')
        .sort(),
      fieldname
    );
  }
});

// covers: AC-3, AC-17, AC-23
test('locations are asked for only while inventory is on', async () => {
  const settings = newFrappeDoc('StoreSettings');
  await settings.append('pickup_points', {});
  const [point] = settings.pickup_points;
  const { pickup_points: StorePickupPoint } =
    frappeModels.StoreSettings.rowModels;
  withInventory(false, () => {
    assert.equal(settings.hidden.delivery_location(), true);
    assert.equal(point.hidden.location(), true);
    // The table's column goes too, not only the row editor's field.
    assert.deepEqual(StorePickupPoint.hiddenTableFields(), ['location']);
  });
  withInventory(true, () => {
    assert.equal(settings.hidden.delivery_location(), false);
    assert.equal(point.hidden.location(), false);
    assert.deepEqual(StorePickupPoint.hiddenTableFields(), []);
  });
});

// covers: spec 0046 AC-2 (the same cases as `frappe_books/tests/test_store_ads.py`)
test('a pixel field takes an ID or the whole code with one ID in it', () => {
  const { validations } = newFrappeDoc('StoreSettings');
  const tiktok = 'CABCDEFGHIJ123456789';
  const meta = '123456789012345';
  for (const [fieldname, value, ok] of [
    ['tiktok_pixel_id', '', true],
    ['tiktok_pixel_id', ` ${tiktok}\n`, true],
    ['tiktok_pixel_id', `<script>ttq.load('${tiktok}');</script>`, true],
    ['tiktok_pixel_id', meta, false],
    ['tiktok_pixel_id', `ttq.load('${tiktok}'); ttq.load('X${tiktok}')`, false],
    ['meta_pixel_id', meta, true],
    [
      'meta_pixel_id',
      `fbq('init', '${meta}'); src="https://www.facebook.com/tr?id=${meta}&ev=PageView"`,
      true,
    ],
    ['meta_pixel_id', "fbq('init', 'YOUR_PIXEL_ID')", false],
    ['meta_pixel_id', tiktok, false],
  ]) {
    const check = () => validations[fieldname](value);
    if (ok) assert.doesNotThrow(check, value);
    else assert.throws(check, /We couldn't find a pixel ID in/, value);
  }
});

// covers: spec 0046 AC-3
test('a shop that sells in dollars is not asked for a dollar rate', () => {
  const settings = newFrappeDoc('StoreSettings');
  const system = fyo.singles.SystemSettings;
  try {
    for (const [currency, hidden] of [
      ['USD', true],
      ['TZS', false],
    ]) {
      fyo.singles.SystemSettings = { currency };
      assert.equal(settings.hidden.usd_rate(), hidden, currency);
    }
  } finally {
    fyo.singles.SystemSettings = system;
  }
});

// covers: AC-2
test('the Online Store sidebar entry shows only to those who can read the store settings', async () => {
  const hasEntry = () =>
    getSidebarConfig().some(({ route }) => route === '/online-store');
  await withRights(true, () => {
    assert.equal(canOpen('/online-store'), true);
    assert.equal(hasEntry(), true);
  });
  await withRights(false, () => {
    assert.equal(canOpen('/online-store'), false);
    assert.equal(hasEntry(), false);
  });
});

/** The WCAG contrast ratio of white text on `#rrggbb`. */
function contrastWithWhite(color) {
  const [red, green, blue] = [1, 3, 5].map((start) => {
    const value = parseInt(color.slice(start, start + 2), 16) / 255;
    return value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  });
  return 1.05 / (0.2126 * red + 0.7152 * green + 0.0722 * blue + 0.05);
}

// covers: AC-10
test('the brand colour offers only swatches dark enough for white text', () => {
  const field = getSchema('StoreSettings').fields.find(
    (f) => f.fieldname === 'brand_color'
  );
  const values = field.options.map(({ value }) => value);
  assert.ok(values.includes('#1f2937'), "the server's default is offered");
  for (const value of values) {
    assert.match(value, /^#[0-9a-f]{6}$/);
    const ratio = contrastWithWhite(value);
    assert.ok(ratio >= 4.5, `${value} is only ${ratio.toFixed(2)} to 1`);
  }
});

// covers: AC-11
test('opening the screen fills only empty fields from the server preview', async () => {
  previewed = (document) => ({
    ...document,
    store_name: document.store_name || 'Kilima Ltd',
    logo: document.logo || '/private/files/logo.png',
    privacy_policy: document.privacy_policy || 'We collect your name',
  });
  const settings = newFrappeDoc('StoreSettings');
  settings.store_name = 'Mine';
  await settings.afterOpen();

  assert.deepEqual(previewCalls.slice(-1), ['preview']);
  assert.equal(settings.store_name, 'Mine');
  assert.equal(settings.logo, '/private/files/logo.png');
  assert.equal(settings.privacy_policy, 'We collect your name');
  assert.equal(settings.dirty, true, 'the prefill is saved by the next save');
});

// covers: AC-11
test('a store already saved gets nothing filled on open', async () => {
  previewed = (document) => document;
  const settings = newFrappeDoc('StoreSettings');
  await settings.afterOpen();
  assert.equal(settings.store_name ?? null, null);
  assert.equal(settings.privacy_policy ?? null, null);
});

// covers: AC-11
test('typing while the prefill is on its way keeps the typed value and still fills the rest', async () => {
  const settings = newFrappeDoc('StoreSettings');
  previewed = (document) => {
    // The Manager types a name and a tagline before the answer arrives.
    settings.store_name = 'Typed name';
    settings.store_tagline = 'Typed line';
    return {
      ...document,
      store_name: 'Kilima Ltd',
      logo: '/private/files/logo.png',
      privacy_policy: 'We collect your name',
    };
  };
  await settings.afterOpen();
  assert.equal(settings.store_name, 'Typed name');
  assert.equal(settings.store_tagline, 'Typed line');
  assert.equal(settings.logo, '/private/files/logo.png');
  assert.equal(settings.privacy_policy, 'We collect your name');
});

// covers: AC-1, AC-11
test('someone who can only read the settings asks the server for no prefill', async () => {
  const settings = newFrappeDoc('StoreSettings');
  const calls = previewCalls.length;
  // The rights name what the user may read, and nothing they may write.
  await withRights(true, () => settings.afterOpen());
  assert.equal(previewCalls.length, calls);
  assert.equal(settings.store_name ?? null, null);
});

// covers: AC-14
test('every contact field can be emptied again', async () => {
  const settings = newFrappeDoc('StoreSettings');
  const values = {
    whatsapp_number: '255712345678',
    email: 'shop@example.com',
    instagram_url: 'https://instagram.com/kilima',
    tiktok_url: 'https://tiktok.com/@kilima',
    facebook_url: 'https://facebook.com/kilima',
  };
  for (const [fieldname, value] of Object.entries(values)) {
    await settings.set(fieldname, value);
    await settings.set(fieldname, '');
    assert.ok(!settings[fieldname], fieldname);
  }
});

// covers: AC-14
test('contact fields show a bad value at the field and take what the server tidies', async () => {
  const settings = newFrappeDoc('StoreSettings');
  const accepted = {
    whatsapp_number: ['255712345678', '+255 (712) 345-678'],
    email: ['shop@example.com'],
    instagram_url: [
      'https://instagram.com/kilima',
      'http://WWW.Instagram.com/kilima',
      'instagram.com/kilima',
    ],
    tiktok_url: ['https://www.tiktok.com/@kilima'],
    facebook_url: ['https://facebook.com/kilima?ref=bio'],
  };
  const refused = {
    whatsapp_number: ['0712 345 678', '2557123', '25571234567x'],
    email: [
      'not an email',
      'a@example.com, b@example.com',
      'Jo <jo@example.com>',
    ],
    instagram_url: [
      'https://instagram.com/',
      'https://instagram.com@evil.com/x',
      'https://m.instagram.com/x',
      'ftp://instagram.com/x',
    ],
    tiktok_url: ['https://instagram.com/kilima'],
    facebook_url: ['https://facebook.com.evil.com/x'],
  };
  for (const [fieldname, values] of Object.entries(accepted)) {
    for (const value of values) {
      await settings.set(fieldname, value);
    }
  }
  for (const [fieldname, values] of Object.entries(refused)) {
    for (const value of values) {
      await assert.rejects(
        settings.set(fieldname, value),
        { name: 'ValidationError' },
        `${fieldname}: ${value}`
      );
    }
  }
});

// covers: AC-16
test('the price list is asked for only while price lists are on', () => {
  const settings = newFrappeDoc('StoreSettings');
  const previous = fyo.singles.AccountingSettings;
  try {
    fyo.singles.AccountingSettings = { enable_price_list: false };
    assert.equal(settings.hidden.price_list(), true);
    fyo.singles.AccountingSettings = { enable_price_list: true };
    assert.equal(settings.hidden.price_list(), false);
  } finally {
    fyo.singles.AccountingSettings = previous;
  }
});

// covers: AC-12
test('the fee item is asked for only when delivery has a fee', async () => {
  const settings = newFrappeDoc('StoreSettings');
  const field = getSchema('StoreSettings').fields.find(
    (f) => f.fieldname === 'delivery_fee_item'
  );
  const state = async (offer, fee) => {
    await settings.set('offer_delivery', offer);
    await settings.set('delivery_fee', fyo.pesa(fee));
    const { hidden, required } = settings.getFieldState(field);
    return { hidden: !!hidden, required: !!required };
  };
  assert.deepEqual(await state(true, 5000), { hidden: false, required: true });
  assert.equal((await state(true, 0)).hidden, true);
  assert.equal((await state(false, 5000)).hidden, true);
});

// covers: AC-19
test('the store address is a read only link the screen offers to copy and open', () => {
  const field = getSchema('StoreSettings').fields.find(
    (f) => f.fieldname === 'store_url'
  );
  assert.equal(field.readOnly, true);
  assert.equal(field.url, true);
  assert.equal(field.placeholder, 'Your store address is not ready yet');
});

/** Saves a store loaded with `store_enabled` and changed by `values`; returns the events PostHog got. */
async function eventsOfSave(loaded, values, refuse = false) {
  const events = [];
  const posthog = {
    init() {},
    identify() {},
    group() {},
    register() {},
    capture: (...args) => events.push(args),
  };
  const boot = { key: 'phc_test', distinct_id: 'u', site_key: 's', roles: [] };
  const fetch = globalThis.fetch;
  analytics.resetAnalytics();
  analytics.setLoader(async () => posthog);
  await analytics.startAnalytics(boot, '16.1.0');
  try {
    const settings = newFrappeDoc('StoreSettings');
    await loadSaved(settings, { store_enabled: loaded, hold_hours: 48 });
    for (const [fieldname, value] of Object.entries(values)) {
      await settings.set(fieldname, value);
    }
    stubFrappe(({ body }) =>
      refuse
        ? {
            status: 417,
            body: { errors: [{ type: 'ValidationError', message: 'No' }] },
          }
        : { data: body }
    );
    if (refuse) {
      await assert.rejects(settings.sync());
    } else {
      await settings.sync();
    }
  } finally {
    globalThis.fetch = fetch;
    analytics.resetAnalytics();
  }
  return events;
}

// covers: AC-20
test('a save that turns the store on or off sends one event with no properties', async () => {
  assert.deepEqual(await eventsOfSave(0, { store_enabled: true }), [
    ['store_enabled', {}],
  ]);
  assert.deepEqual(await eventsOfSave(1, { store_enabled: false }), [
    ['store_disabled', {}],
  ]);
});

// covers: AC-20
test('a save that leaves the switch alone, or is refused, sends nothing', async () => {
  assert.deepEqual(await eventsOfSave(1, { store_name: 'Kilima' }), []);
  assert.deepEqual(await eventsOfSave(0, { store_enabled: true }, true), []);
});
