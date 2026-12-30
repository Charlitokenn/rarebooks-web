import assert from 'node:assert/strict';
import { test } from 'node:test';
import { POS, toast } from './helpers/frappe.mjs';

/** A POS whose shortcuts are set, with the price list dialog open. */
function getPOS() {
  const shortcuts = {};
  const group = (prefix) => ({
    set: (_context, [key], callback) =>
      (shortcuts[`${prefix}+${key}`] = callback),
  });
  const pos = {
    ...POS.methods,
    shortcuts: { shift: group('shift'), pmodShift: group('pmodShift') },
    sinvDoc: { party: 'Walk-in', items: [{ item: 'Pen' }], isSubmitted: false },
    openPriceListModal: true,
    calls: [],
    saveOrder: async () => pos.calls.push('save'),
    clearValues: async () => pos.calls.push('clear'),
  };
  pos.setShortcuts();
  return { pos, press: (key) => shortcuts[`pmodShift+${key}`]() };
}

test('saving with a dialog open leaves the dialog open and saves nothing', async () => {
  const { pos, press } = getPOS();

  await press('KeyS');

  assert.equal(pos.openPriceListModal, true);
  assert.deepEqual(pos.calls, []);
});

test('cancelling closes an open dialog, else clears the cart', async () => {
  const { pos, press } = getPOS();

  await press('Backspace');
  assert.equal(pos.openPriceListModal, false);
  assert.deepEqual(pos.calls, []);

  await press('Backspace');
  assert.deepEqual(pos.calls, ['clear']);
});

/** The messages of the error toasts shown while the test runs. */
function watchErrors(t) {
  const shown = [];
  const { error } = toast;
  toast.error = (message) => shown.push(message);
  t.after(() => (toast.error = error));
  return shown;
}

const tooMuch = {
  party: 'Asha',
  items: [{}],
  discount_limit_message: 'Too much.',
};

// covers: spec 0050 AC-31
test('a sale above a discount limit opens no payment, from a button or the shortcut', async (t) => {
  const shown = watchErrors(t);
  const { pos } = getPOS();
  const opened = [];
  pos.toggleModal = (name) => opened.push(name);
  pos.isPosShiftOpen = true;
  pos.sinvDoc = { ...tooMuch };

  await pos.handlePaymentAction();
  assert.deepEqual(opened, []);
  assert.deepEqual(shown, ['Too much.']);

  const isDisabled = () => POS.computed.disablePayButton.call(pos);
  assert.equal(isDisabled(), true);
  pos.sinvDoc.discount_limit_message = '';
  assert.equal(isDisabled(), false);
  await pos.handlePaymentAction();
  assert.deepEqual(opened, ['Payment']);
});

// covers: spec 0050 AC-31
test('a sale refused on Hold stays open', async (t) => {
  const shown = watchErrors(t);
  const { pos } = getPOS();
  pos.saveOrder = POS.methods.saveOrder;
  pos.validate = async () => {};
  pos.sinvDoc = {
    ...tooMuch,
    sync: async () => {
      throw new Error('Too much.');
    },
  };
  const left = [];
  pos.clearValues = () => left.push('clear');

  assert.equal(await pos.saveInvoiceAction(), false);
  assert.deepEqual(left, []);
  assert.match(String(shown), /Too much\./);
});
