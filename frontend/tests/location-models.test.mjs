import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  canOpen,
  frappeModels,
  fyo,
  locations,
  getModel,
  newFrappeDoc,
} from './helpers/frappe.mjs';
import { loadFrappeModels } from './helpers/models.mjs';

await loadFrappeModels();

function withTracking(on, run) {
  const settings = fyo.singles.AccountingSettings;
  fyo.singles.AccountingSettings = { enable_location_tracking: on };
  try {
    run();
  } finally {
    fyo.singles.AccountingSettings = settings;
  }
}

// covers: AC-1, AC-3, AC-20
for (const schemaName of ['SalesInvoice', 'PurchaseInvoice', 'Payment']) {
  test(`a ${schemaName} shows and asks for its location only while tracking is on`, () => {
    const doc = newFrappeDoc(schemaName);
    withTracking(false, () => {
      assert.equal(doc.hidden.location(), true);
      assert.equal(doc.required.location(), false);
    });
    withTracking(true, () => {
      assert.equal(doc.hidden.location(), false);
      assert.equal(doc.required.location(), true);
    });
  });
}

// covers: AC-4, AC-5
test('a POS sale and a return show the location the server set, read only', () => {
  withTracking(true, () => {
    const invoice = newFrappeDoc('SalesInvoice');
    assert.equal(invoice.readOnly.location(), false);
    invoice.is_pos = true;
    assert.equal(invoice.readOnly.location(), true);
    assert.equal(invoice.required.location(), false);
    const credit = newFrappeDoc('PurchaseInvoice');
    credit.return_against = 'PINV-0001';
    assert.equal(credit.readOnly.location(), true);
  });
});

// covers: AC-9
test('a payment shows its invoices’ location read only, and a pick otherwise', () => {
  const payment = newFrappeDoc('Payment');
  assert.equal(payment.readOnly.location(), false);
  payment.location_from_invoices = true;
  assert.equal(payment.readOnly.location(), true);
});

// covers: AC-1, AC-7
test('journal rows have a Location column only while tracking is on', () => {
  const JournalEntryAccount = getModel('JournalEntryAccount');
  withTracking(false, () => {
    assert.deepEqual(JournalEntryAccount.hiddenTableFields(), ['location']);
  });
  withTracking(true, () => {
    assert.deepEqual(JournalEntryAccount.hiddenTableFields(), []);
  });
});

// covers: AC-13
test('the invoice and payment lists show a Location column while tracking is on', () => {
  for (const name of ['SalesInvoice', 'PurchaseInvoice', 'Payment']) {
    const model = frappeModels[name];
    withTracking(false, () => {
      assert.ok(!model.getListViewSettings(fyo).columns.includes('location'));
    });
    withTracking(true, () => {
      assert.ok(model.getListViewSettings(fyo).columns.includes('location'));
    });
  }
});

/** Runs `run` with tracking on or off and the user limited to some locations or not. */
function withLimit({ tracking, limited }, run) {
  const boot = window.frappe.boot;
  const previous = boot.books;
  boot.books = {
    ...previous,
    locations: { enabled: tracking, limited, default: null },
  };
  try {
    withTracking(tracking, run);
  } finally {
    boot.books = previous;
  }
}

// covers: AC-17, AC-20
test('a user limited to some locations has no Balance Sheet or Trial Balance to open', () => {
  const combined = ['/report/BalanceSheet', '/report/TrialBalance'];
  withLimit({ tracking: true, limited: true }, () => {
    assert.equal(locations.seesOnlySomeLocations(), true);
    for (const route of combined) assert.equal(canOpen(route), false, route);
    assert.equal(canOpen('/report/ProfitAndLoss'), true);
  });
  for (const state of [
    { tracking: true, limited: false },
    { tracking: false, limited: true },
  ]) {
    withLimit(state, () => {
      assert.equal(locations.seesOnlySomeLocations(), false);
      for (const route of combined) assert.equal(canOpen(route), true, route);
    });
  }
});
