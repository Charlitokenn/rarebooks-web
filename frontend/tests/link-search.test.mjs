import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  AutoComplete,
  FrappeDoc,
  Link,
  MultiLabelLink,
  fyo,
  loadFrappeDocTypes,
  registerFrappeModels,
  toast,
} from './helpers/ui.mjs';

const metas = [
  {
    name: 'Books Account',
    permissions: [],
    fields: [{ fieldname: 'root_type', fieldtype: 'Select', label: 'Root' }],
  },
  {
    name: 'Books Party',
    permissions: [],
    fields: [
      { fieldname: 'phone', fieldtype: 'Data', label: 'Phone' },
      { fieldname: 'email', fieldtype: 'Data', label: 'Email' },
    ],
  },
  {
    name: 'Books Spend',
    permissions: [],
    fields: [
      {
        fieldname: 'paid_from',
        fieldtype: 'Link',
        options: 'Books Account',
        label: 'Paid From',
      },
      {
        fieldname: 'party',
        fieldtype: 'Link',
        options: 'Books Party',
        label: 'Party',
      },
    ],
  },
];
const requests = [];
let records = [];

globalThis.window = {
  location: { hostname: 'books.localhost' },
  frappe: { boot: { user: { roles: [] }, books: {} } },
};
globalThis.fetch = async (url, { body } = {}) => {
  const path = decodeURIComponent(url);
  if (path.endsWith('get_books_meta')) {
    return Response.json({ message: { metas, placements: {} } });
  }

  requests.push({ path, args: body && JSON.parse(body) });
  return Response.json({ message: records, data: records });
};

class Account extends FrappeDoc {
  static doctype = 'Books Account';
  static presentation = { label: 'Account' };
}
class Party extends FrappeDoc {
  static doctype = 'Books Party';
  static presentation = { label: 'Party' };
}
const SPEND_QUERY = 'frappe_books.accounting.accounts.search_spend_accounts';
class Spend extends FrappeDoc {
  static doctype = 'Books Spend';
  static presentation = { label: 'Spend' };
  static linkQueries = { paid_from: SPEND_QUERY };
}
registerFrappeModels({ Account, Party, Spend });
await loadFrappeDocTypes();

function makeControl(component, props) {
  const control = { ...props };
  const methods = { ...Link.methods, ...component.methods };
  for (const [name, method] of Object.entries(methods)) {
    control[name] = method.bind(control);
  }
  return control;
}

test('link options grouped by a record field come from one search', async () => {
  requests.length = 0;
  records = [{ name: 'Sales', root_type: 'Income' }];
  const link = makeControl(Link, {
    df: { target: 'Account', groupBy: 'root_type' },
  });

  const options = await link.getOptions('', null);

  assert.deepEqual(options, [
    { label: 'Sales', value: 'Sales', group: 'Income' },
  ]);
  assert.equal(requests.length, 1);
  assert.deepEqual(JSON.parse(requests[0].args.filter_fields), ['root_type']);
});

test("a multi-label link shows its records' other fields from one search", async () => {
  requests.length = 0;
  records = [{ name: 'Asha', phone: '98200', email: 'asha@example.com' }];
  const link = makeControl(MultiLabelLink, {
    df: { target: 'Party' },
    secondaryLink: 'phone',
    thirdLink: 'email',
  });

  const options = await link.getOptions('as', null);

  assert.deepEqual(options, [
    {
      label: 'Asha',
      value: 'Asha',
      value2: '98200',
      value3: 'asha@example.com',
    },
  ]);
  assert.equal(requests.length, 1);
  assert.deepEqual(JSON.parse(requests[0].args.filter_fields), [
    'phone',
    'email',
  ]);
});

test("a link without model filters searches by its DocField's link_filters", async (t) => {
  t.after(() => delete fyo.singles.SystemSettings);
  const linkFilters = { account_type: ['in', ['Cash', 'Bank']] };
  const link = makeControl(Link, {
    df: { target: 'Account', schemaName: 'Defaults', linkFilters },
  });

  assert.deepEqual(await link.getFilters(), linkFilters);
  fyo.singles.SystemSettings = { remove_filter: true };
  assert.equal(await link.getFilters(), null);
});

test("a link with a model link query sends it as the search's query", async () => {
  requests.length = 0;
  records = [{ name: 'Petty Cash' }];
  const link = makeControl(Link, {
    df: { target: 'Account', schemaName: 'Spend', fieldname: 'paid_from' },
  });

  const options = await link.getOptions('pet', null);

  assert.deepEqual(options, [{ label: 'Petty Cash', value: 'Petty Cash' }]);
  assert.equal(requests.length, 1);
  assert.equal(requests[0].args.query, SPEND_QUERY);
  assert.equal(requests[0].args.doctype, 'Books Account');
});

test('a link the model gives no query searches without one', async () => {
  requests.length = 0;
  records = [];
  const party = makeControl(Link, {
    df: { target: 'Party', schemaName: 'Spend', fieldname: 'party' },
  });
  const unmodelled = makeControl(Link, {
    df: { target: 'Account', schemaName: 'Defaults', fieldname: 'paid_from' },
  });

  await party.getOptions('', null);
  await unmodelled.getOptions('', null);

  assert.equal(requests.length, 2);
  assert.equal('query' in requests[0].args, false);
  assert.equal('query' in requests[1].args, false);
});

test('a link search the network dropped empties the options and says so, without throwing', async (t) => {
  const { fetch } = globalThis;
  const { error: showError } = toast;
  t.mock.method(console, 'error', () => undefined);
  const messages = [];
  toast.error = (message) => messages.push(message);
  globalThis.fetch = async () => {
    throw new TypeError('Failed to fetch');
  };
  try {
    const link = makeControl(Link, {
      df: { target: 'Party' },
      filtersDisabled: true,
      suggestionRequest: 0,
      suggestions: [{ label: 'Old', value: 'Old' }],
    });
    // The control's callers never await this, so a throw would go unhandled.
    await AutoComplete.methods.updateSuggestions.call(link, 'as');

    assert.deepEqual(link.suggestions, []);
    assert.equal(link.isLoading, false);
    assert.deepEqual(messages, ['No connection']);
  } finally {
    globalThis.fetch = fetch;
    toast.error = showError;
  }
});
