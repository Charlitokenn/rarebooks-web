import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  getBestSellers,
  getCashBalances,
  getDashboardData,
  getInvoiceListFilters,
  getInvoiceSummary,
} from './helpers/accounting.mjs';
import { stubServer } from './helpers/server.mjs';

test('dashboard figures come from the server for the chosen period', async () => {
  const calls = stubServer(() => ({ months: [], has_data: false }));

  await getDashboardData('get_cashflow', 'This month');
  await getInvoiceSummary('Books Sales Invoice', 'YTD');

  assert.deepEqual(calls, [
    {
      method: 'frappe_books.reports.dashboard.get_cashflow',
      args: { period: 'This month' },
    },
    {
      method: 'frappe_books.reports.dashboard.get_invoice_summary',
      args: { doctype: 'Books Sales Invoice', period: 'YTD' },
    },
  ]);
});

// covers: spec 0029 AC-14
test('the dashboard sends its location pick, and none for all locations', async () => {
  const calls = stubServer(() => ({ items: [], total: 0 }));

  await getDashboardData('get_profit_and_loss', 'This Year', 'Shop A');
  await getInvoiceSummary('Books Sales Invoice', 'YTD', '__none__');
  await getBestSellers('This Month', '');

  assert.deepEqual(calls, [
    {
      method: 'frappe_books.reports.dashboard.get_profit_and_loss',
      args: { period: 'This Year', location: 'Shop A' },
    },
    {
      method: 'frappe_books.reports.dashboard.get_invoice_summary',
      args: {
        doctype: 'Books Sales Invoice',
        period: 'YTD',
        location: '__none__',
      },
    },
    {
      method: 'frappe_books.reports.dashboard.get_best_sellers',
      args: { period: 'This Month' },
    },
  ]);
});

test('cash balances take no period, as they are as of today', async () => {
  const calls = stubServer(() => ({ accounts: [], total: 0, as_of: '' }));

  await getCashBalances();

  assert.deepEqual(calls, [
    { method: 'frappe_books.reports.dashboard.get_cash_balances', args: {} },
  ]);
});

// covers: AC-7
test('best sellers ask the server for the chosen period and pass its answer through', async () => {
  const answer = { items: [{ item: 'Folio Atlas', amount: 500 }], total: 900 };
  const calls = stubServer(() => answer);

  const result = await getBestSellers('This Quarter');

  assert.deepEqual(calls, [
    {
      method: 'frappe_books.reports.dashboard.get_best_sellers',
      args: { period: 'This Quarter' },
    },
  ]);
  assert.deepEqual(result, answer);
});

test('paid and unpaid lists show the submitted invoices of the period', () => {
  const summary = { from_date: '2031-09-01', before_date: '2031-10-01' };
  const filters = (operator) => [
    ['docstatus', '=', 1],
    ['outstanding_amount', operator, 0],
    ['date', '>=', '2031-09-01'],
    ['date', '<', '2031-10-01'],
  ];

  assert.deepEqual(getInvoiceListFilters(summary, true), filters('='));
  assert.deepEqual(getInvoiceListFilters(summary, false), filters('!='));
});
