import assert from 'node:assert/strict';
import { test } from 'node:test';
import { getBooksMeta } from './helpers/doctypes.mjs';
import { stubFrappe } from './helpers/frappe.mjs';
import {
  cancelDocWithPrompt,
  deleteDocWithPrompt,
  dialog,
  errors,
  frappeModels,
  loadFrappeDocTypes,
  newFrappeDoc,
  registerFrappeModels,
} from './helpers/ui.mjs';

stubFrappe(({ body }) => ({ message: getBooksMeta(body.doctypes) }));
registerFrappeModels(frappeModels);
await loadFrappeDocTypes();

/** Records each `dialog.danger` call instead of rendering it. */
function captureDangerDialogs() {
  const calls = [];
  dialog.danger = (args) => {
    calls.push(args);
    return { close() {} };
  };
  return calls;
}

function makeDoc() {
  const doc = {
    name: 'SINV-1001',
    schemaName: 'SalesInvoice',
    schema: { label: 'Sales Invoice' },
    typeLabel: 'Sales Invoice',
    isTransactional: true,
    isSubmitted: false,
    deletions: 0,
    async delete() {
      doc.deletions += 1;
    },
  };
  return doc;
}

test('deleting a document asks with a destructive Delete confirmation', async () => {
  const calls = captureDangerDialogs();
  const doc = makeDoc();
  const deleted = deleteDocWithPrompt(doc);

  assert.equal(calls.length, 1);
  assert.equal(calls[0].title, 'Delete SINV-1001?');
  assert.equal(calls[0].confirmLabel, 'Delete');
  assert.equal(calls[0].cancelLabel, 'Keep Sales Invoice');
  await calls[0].onConfirm();
  assert.equal(await deleted, true);
  assert.equal(doc.deletions, 1);
});

test('dismissing the delete confirmation keeps the document', async () => {
  const calls = captureDangerDialogs();
  const doc = makeDoc();
  const deleted = deleteDocWithPrompt(doc);

  await calls[0].onCancel();
  assert.equal(await deleted, false);
  assert.equal(doc.deletions, 0);
});

test('deleting a cancelled entry says its ledger entries go too', () => {
  const calls = captureDangerDialogs();
  const message = (values) => {
    deleteDocWithPrompt({ ...makeDoc(), ...values });
    return calls.at(-1).message.children.join('');
  };

  assert.match(message({ isCancelled: true }), /ledger entries/);
  assert.match(
    message({
      schemaName: 'Shipment',
      isTransactional: false,
      isCancelled: true,
    }),
    /ledger entries/
  );
  assert.equal(message({ isCancelled: false }), 'This action is permanent.');
});

test('deleting a party names it the way its list does', () => {
  const calls = captureDangerDialogs();
  const keepLabel = (role) => {
    deleteDocWithPrompt(newFrappeDoc('Party', { name: 'Acme', role }));
    return calls.at(-1).cancelLabel;
  };

  assert.equal(keepLabel('Customer'), 'Keep Customer');
  assert.equal(keepLabel('Supplier'), 'Keep Supplier');
  assert.equal(keepLabel('Both'), 'Keep Party');
});

test('deleting an account group offers to keep the group', () => {
  const calls = captureDangerDialogs();
  const keepLabel = (is_group) => {
    const account = newFrappeDoc('Account', { name: 'Assets', is_group });
    clearTimeout(account._previewTimer);
    deleteDocWithPrompt(account);
    return calls.at(-1).cancelLabel;
  };

  assert.equal(keepLabel(1), 'Keep Group');
  assert.equal(keepLabel(0), 'Keep Account');
});

// The server refuses to delete or cancel a record others link to, as with a
// payment method a POS shift used. The reason shows in its own dialog; nothing
// may throw past it, or the refusal reaches PostHog as an unhandled rejection.
for (const [verb, prompt] of [
  ['delete', deleteDocWithPrompt],
  ['cancel', cancelDocWithPrompt],
]) {
  test(`a refused ${verb} explains itself once and ends as not done`, async () => {
    const asked = [];
    const shown = [];
    dialog.danger = (args) => asked.push(args);
    dialog.confirm = (args) =>
      (asked.length ? shown : asked).push(args) && { close() {} };
    const doc = {
      ...makeDoc(),
      name: 'Cash',
      schemaName: 'PaymentMethod',
      async [verb]() {
        throw new errors.LinkValidationError('Linked with a shift', false);
      },
    };

    const result = prompt(doc);
    const confirm = asked[0].onConfirm ?? asked[0].actions[0].onClick;
    const confirmed = confirm();
    while (!shown.length) {
      await new Promise((resolve) => setTimeout(resolve));
    }
    assert.equal(shown[0].title, 'Link validation error');
    await shown[0].actions[0].onClick();

    await confirmed;
    assert.equal(await result, false);
    assert.equal(shown.length, 1);
  });
}
