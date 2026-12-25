import { t } from 'fyo';
import type {
  OnlineOrder,
  OrderAction,
  OrderShortage,
} from 'models/baseModels/OnlineOrder/OnlineOrder';
import { DateTime } from 'luxon';
import { getSystemToday } from 'src/frappe/docValues';
import { fyo } from 'src/initFyo';
import { getErrorMessage } from 'src/utils';
import { showDialog, showToast } from './interactive';

/** The reasons staff pick from, as `fulfilment.CANCEL_REASONS` on the server. */
export function getCancelReasons(): { value: string; label: string }[] {
  return [
    { value: 'Buyer asked', label: t`Buyer asked` },
    { value: 'Out of stock', label: t`Out of stock` },
    { value: 'Not paid', label: t`Not paid` },
    { value: 'Fake order', label: t`Fake order` },
    { value: 'Other', label: t`Other` },
  ];
}

export function getShortageText(shortage: OrderShortage): string {
  const { item, here, needed, location, elsewhere } = shortage;
  const text = t`${item}: ${here} of ${needed} at ${location}.`;
  return elsewhere ? `${text} ${t`${elsewhere} has enough.`}` : text;
}

/** How the buyer paid, as staff type it (AC-5). */
export interface OrderPayment {
  payment_method: string | null;
  paid_on: Date | null;
  reference: string;
  clearance_date: Date | null;
}

export function getEmptyPayment(method: string | null): OrderPayment {
  return {
    payment_method: method,
    paid_on: getSystemToday(),
    reference: '',
    clearance_date: null,
  };
}

/** What the server's `mark_paid` takes, or a text saying what is missing. The server checks the rest. */
export function getPaymentValues(
  payment: OrderPayment
): Record<string, string | null> | string {
  if (!payment.payment_method) {
    return t`Pick a payment method.`;
  }

  if (!payment.paid_on) {
    return t`Pick the date the buyer paid.`;
  }

  return {
    payment_method: payment.payment_method,
    paid_on: toDateText(payment.paid_on),
    reference: payment.reference?.trim() || null,
    clearance_date: toDateText(payment.clearance_date),
  };
}

function toDateText<Value extends Date | null>(date: Value) {
  return (date &&
    DateTime.fromJSDate(date).toFormat('yyyy-MM-dd')) as Value extends Date
    ? string
    : string | null;
}

/** Why orders are cancelled, as staff type it (AC-13). */
export interface OrderCancel {
  reason: string;
  note: string;
}

export function getEmptyCancel(): OrderCancel {
  return { reason: '', note: '' };
}

/** What is missing before a cancel can be sent, or an empty text. */
export function getCancelProblem({ reason, note }: OrderCancel): string {
  if (!reason) {
    return t`Pick a reason.`;
  }

  return reason === 'Other' && !note?.trim()
    ? t`Write a note that says why.`
    : '';
}

/** Opens the action's dialog, or runs the one that asks nothing. */
export async function runOrderAction(order: OnlineOrder, action: OrderAction) {
  if (order.isActing) {
    return;
  }

  if (action !== 'keep_longer') {
    order.openDialog = action;
    return;
  }

  const failure = await tryOrderAction(order, action);
  if (failure) {
    await showOrderFailure(failure);
  }
}

export interface OrderFailure {
  message: string;
  /** The order is no longer as the screen showed it, so its dialog must close (AC-15). */
  hasChanged: boolean;
}

/**
 * Runs the action and says it worked, or returns why not. The order was read
 * again by then, also when no answer came back.
 */
export async function tryOrderAction(
  order: OnlineOrder,
  action: OrderAction,
  values?: Record<string, unknown>
): Promise<OrderFailure | undefined> {
  const before = getState(order);
  try {
    await order.act(action, values);
  } catch (error) {
    return {
      message: getFailureText(error),
      hasChanged: !order.details || getState(order) !== before,
    };
  }

  showToast({ type: 'success', message: getDoneText(order, action) });
}

export async function showOrderFailure({ message }: OrderFailure) {
  await showDialog({
    title: t`Online Order`,
    type: 'warning',
    detail: message,
  });
}

function getState(order: OnlineOrder): string {
  return [order.status, !!order.is_paid].join();
}

/** Only Frappe's own answers name a type; a gateway's page or a lost connection has none. */
export function hasServerAnswer(error: unknown): boolean {
  return !!(error as { excType?: string }).excType;
}

export function getFailureText(error: unknown): string {
  if (!hasServerAnswer(error)) {
    return t`No answer came back, so it may have worked. Check it before you try again.`;
  }

  return getErrorMessage(error as Error);
}

function getDoneText(order: OnlineOrder, action: OrderAction): string {
  switch (action) {
    case 'mark_paid':
      return t`Marked as paid`;
    case 'mark_unpaid':
      return t`Marked as not paid`;
    case 'keep_longer':
      return t`Kept until ${fyo.format(order.hold_until, 'Datetime')}`;
    case 'fulfil':
      return t`Fulfilled`;
    case 'change_customer':
      return t`Customer changed to ${order.party ?? ''}`;
    case 'cancel':
      return t`Cancelled`;
  }
}
