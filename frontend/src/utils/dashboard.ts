import type { Filter } from 'src/frappe/api';
import { call } from 'src/web/api';
import type { PeriodKey } from './types';

export interface MonthlyCashflow {
  yearmonth: string;
  inflow: number;
  outflow: number;
}

export interface MonthlyBalance {
  yearmonth: string;
  balance: number;
}

export interface InvoiceSummary {
  total: number;
  paid: number;
  unpaid: number;
  paid_count: number;
  unpaid_count: number;
  from_date: string;
  before_date: string;
}

export interface AccountBalance {
  account: string;
  balance: number;
}

export interface CashBalances {
  accounts: AccountBalance[];
  total: number;
  as_of: string;
}

export interface BestSeller {
  item: string;
  amount: number;
}

export interface BestSellers {
  items: BestSeller[];
  total: number;
}

/**
 * The location picked on the dashboard, sent only when one is picked: an
 * empty pick is "All locations" (spec 0029 AC-14).
 */
function locationArgs(location?: string): { location?: string } {
  return location ? { location } : {};
}

/** Dashboard figures are computed on the server for a period that ends today. */
export function getDashboardData<T>(
  method: 'get_cashflow' | 'get_profit_and_loss' | 'get_top_expenses',
  period: PeriodKey,
  location?: string
): Promise<T> {
  return call<T>(`frappe_books.reports.dashboard.${method}`, {
    period,
    ...locationArgs(location),
  });
}

export function getInvoiceSummary(
  doctype: string,
  period: PeriodKey,
  location?: string
): Promise<InvoiceSummary> {
  return call<InvoiceSummary>(
    'frappe_books.reports.dashboard.get_invoice_summary',
    { doctype, period, ...locationArgs(location) }
  );
}

/** The period's five best selling items, and the total sales of every item. */
export function getBestSellers(
  period: PeriodKey,
  location?: string
): Promise<BestSellers> {
  return call<BestSellers>('frappe_books.reports.dashboard.get_best_sellers', {
    period,
    ...locationArgs(location),
  });
}

/** Balances are as of the server's today, so they take no period. */
export function getCashBalances(): Promise<CashBalances> {
  return call<CashBalances>('frappe_books.reports.dashboard.get_cash_balances');
}

/** List filters for the submitted invoices the dashboard counts as paid or unpaid. */
export function getInvoiceListFilters(
  summary: InvoiceSummary,
  paid: boolean
): Filter[] {
  return [
    ['docstatus', '=', 1],
    ['outstanding_amount', paid ? '=' : '!=', 0],
    ['date', '>=', summary.from_date],
    ['date', '<', summary.before_date],
  ];
}
