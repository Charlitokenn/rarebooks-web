import assert from 'node:assert/strict';
import { test } from 'node:test';
import { getBooksMeta } from './helpers/doctypes.mjs';
import {
  ListView,
  fyo,
  getFilterFields,
  getModel,
  getSchema,
  stubFrappe,
} from './helpers/frappe.mjs';
import { loadFrappeModels } from './helpers/models.mjs';

await loadFrappeModels();

async function asRoles(roles, run) {
  const previous = window.frappe.boot.user.roles;
  window.frappe.boot.user.roles = roles;
  try {
    await loadFrappeModels();
    await run();
  } finally {
    window.frappe.boot.user.roles = previous;
    await loadFrappeModels();
  }
}

function itemList() {
  const Item = getModel('Item');
  const { columns } = Item.getListViewSettings(fyo);
  const fieldnames = columns.map((c) =>
    typeof c === 'object' ? c.fieldname : c
  );
  const filters = getFilterFields(getSchema('Item').fields, columns).map(
    ({ fieldname }) => fieldname
  );
  return { Item, columns, fieldnames, filters };
}

// covers: AC-8
test('a Books Manager sees the Published column and filter and may publish', () => {
  const { Item, columns, fieldnames, filters } = itemList();
  assert.ok(fieldnames.includes('show_in_store'));
  assert.ok(filters.includes('show_in_store'));
  assert.equal(Item.canPublish(), true);

  const column = columns.find((c) => c.fieldname === 'show_in_store');
  assert.equal(column.label, 'Published');
  assert.deepEqual(column.badge({ show_in_store: 1 }), {
    label: 'Published',
    theme: 'green',
  });
  assert.deepEqual(column.badge({ show_in_store: 0 }), {
    label: 'Not published',
    theme: 'gray',
  });
});

// covers: AC-6, AC-8
test('Books Users and Cashiers see no Published column, filter or actions', async () => {
  for (const role of ['Books User', 'Books Cashier']) {
    await asRoles([role], () => {
      const { Item, fieldnames, filters } = itemList();
      assert.ok(!fieldnames.includes('show_in_store'), role);
      assert.ok(!filters.includes('show_in_store'), role);
      assert.equal(Item.canPublish(), false, role);
    });
  }
});

// Real shops see no part of the store before buyers can check out (spec 0041).
test('without the store preview an item shows nothing about the store', () => {
  const hidden = (fieldname = 'show_in_store') => {
    const values = { show_in_store: 1 };
    const item = new (getModel('Item'))(getSchema('Item'), values, fyo);
    return item.getFieldState(item.fieldMap[fieldname]).hidden;
  };
  assert.equal(hidden(), false);
  assert.equal(hidden('store_description'), false);
  window.frappe.boot.books.store_preview = false;
  try {
    const { Item, fieldnames } = itemList();
    assert.ok(!fieldnames.includes('show_in_store'));
    assert.equal(Item.canPublish(), false);
    assert.equal(hidden(), true);
    assert.equal(hidden('store_description'), true);
  } finally {
    window.frappe.boot.books.store_preview = true;
  }
});

// covers: spec 0042 AC-4
test('the store description shows on published items, to Managers only', async () => {
  const state = (show_in_store) => {
    const item = new (getModel('Item'))(
      getSchema('Item'),
      { show_in_store },
      fyo
    );
    return item.getFieldState(item.fieldMap.store_description);
  };
  assert.equal(state(1).hidden, false);
  assert.equal(state(0).hidden, true);
  await asRoles(['Books User'], () => assert.equal(state(1).hidden, true));
});

// covers: AC-8
test('the actions send the selected items to set_published', async () => {
  const requests = stubFrappe(({ path, body }) =>
    path.endsWith('get_books_meta')
      ? { message: getBooksMeta(body.doctypes) }
      : {
          message: {
            changed: 1,
            skipped: [{ item: 'Nails', reason: 'Not found' }],
          },
        }
  );
  const result = await getModel('Item').setPublished(
    ['Hammer', 'Nails'],
    false
  );
  const request = requests.at(-1);
  assert.equal(
    request.path,
    '/api/method/frappe_books.store.items.set_published'
  );
  assert.deepEqual(request.body, {
    items: ['Hammer', 'Nails'],
    publish: false,
  });
  assert.deepEqual(result, {
    changed: 1,
    skipped: [{ item: 'Nails', reason: 'Not found' }],
  });
});

// covers: AC-8
test('a large selection is sent in batches and the answers are added up', async () => {
  const requests = stubFrappe(({ body }) => ({
    message: {
      changed: body.items.length - 1,
      skipped: [{ item: body.items[0], reason: 'Not found' }],
    },
  }));
  const names = Array.from({ length: 120 }, (_, index) => `Item ${index}`);
  const result = await getModel('Item').setPublished(names, true);
  assert.deepEqual(
    requests.map(({ body }) => body.items.length),
    [50, 50, 20]
  );
  assert.deepEqual(
    requests.flatMap(({ body }) => body.items),
    names
  );
  assert.equal(result.changed, 117);
  assert.deepEqual(
    result.skipped.map(({ item }) => item),
    ['Item 0', 'Item 50', 'Item 100']
  );
});

// covers: AC-8
test('a batch that fails keeps what the earlier batches did', async () => {
  const requests = stubFrappe(({ body }) => {
    if (body.items.includes('Item 50')) {
      throw new Error('Offline');
    }
    return {
      message: {
        changed: 49,
        skipped: [{ item: 'Item 0', reason: 'Not found' }],
      },
    };
  });
  const names = Array.from({ length: 120 }, (_, index) => `Item ${index}`);
  const { changed, skipped, error } = await getModel('Item').setPublished(
    names,
    true
  );
  assert.equal(changed, 49);
  assert.deepEqual(skipped, [{ item: 'Item 0', reason: 'Not found' }]);
  assert.ok(error instanceof Error);
  assert.equal(requests.length, 2, 'nothing is sent after the failed batch');
});

// covers: AC-8
test('nothing is sent with no item selected, or while a publish is still running', async () => {
  const requests = stubFrappe(() => ({ message: { changed: 0, skipped: [] } }));
  const { setPublished } = ListView.methods;
  await setPublished.call({ isPublishing: false, selectedItems: [] }, true);
  await setPublished.call(
    { isPublishing: true, selectedItems: ['Hammer'] },
    true
  );
  assert.equal(requests.length, 0);
});

// covers: AC-9
test("the item form never shows the server's public image copy", () => {
  const fieldnames = getSchema('Item').fields.map((f) => f.fieldname);
  assert.ok(fieldnames.includes('image'));
  assert.ok(!fieldnames.includes('store_image'));
});
