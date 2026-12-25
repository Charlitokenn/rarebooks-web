import { Fyo } from 'fyo';
import {
  Action,
  BadgeData,
  ListViewSettings,
  RenderData,
} from 'fyo/model/types';
import { t } from 'fyo/utils/translation';
import type { Money } from 'pesa';
import { FrappeDoc } from 'src/frappe/document';
import { call } from 'src/web/api';
import { OnlineOrderItem } from './OnlineOrderItem';

const FULFILMENT = 'frappe_books.store.fulfilment';

/** What can be done with an order, in the server's words (spec 0045 AC-4). */
export type OrderAction =
  | 'mark_paid'
  | 'mark_unpaid'
  | 'keep_longer'
  | 'fulfil'
  | 'change_customer'
  | 'cancel';

/** The actions that ask something first. */
export type OrderDialog = Exclude<OrderAction, 'keep_longer'>;

export interface OrderShortage {
  item: string;
  needed: string;
  here: string;
  location: string;
  elsewhere: string | null;
}

/** The server's `order_details`: what the screen shows beside the fields, and which actions apply now. */
export interface OrderDetails {
  status: string;
  is_paid: number;
  hold_ended: boolean;
  actions: OrderAction[];
  shortages: OrderShortage[];
  locations: string[];
  ship_from: string | null;
  payment_method: string | null;
  sales_invoice: { name: string; status: string } | null;
  whatsapp_url: string;
  phone: string;
  page_url: string;
  history: { when: string; user: string; text: string }[];
}

export interface CancelledOrders {
  cancelled: string[];
  skipped: { name: string; reason: string }[];
}

/**
 * Books Online Order, served by Frappe. Buyers make them at checkout, and staff
 * work them only through the server's own actions, so the form is read only for
 * everyone (spec 0045).
 */
export class OnlineOrder extends FrappeDoc {
  static override doctype = 'Books Online Order';
  static override presentation = {
    label: 'Online Order',
    nameField: { label: 'Order No', hidden: true },
    create: false,
    // The server's own; staff share the buyer's page with Copy order link.
    omitFields: ['token', 'request_key'],
  };

  static override rowModels = { items: OnlineOrderItem };

  status?: string;
  is_paid?: boolean;
  hold_until?: Date;
  pay_on_delivery?: boolean;
  fulfilment?: string;
  party?: string;
  grand_total?: Money;

  /** Null until they are read, and after an action that got no answer, so no button is offered meanwhile. */
  details: OrderDetails | null = null;
  /** Whether the last try to read the details failed. */
  detailsFailed = false;
  isActing = false;
  openDialog: OrderDialog | null = null;

  override get canWrite(): boolean {
    return false;
  }

  override get canMakeNew(): boolean {
    return false;
  }

  /** The server refuses to delete a fulfilled order (spec 0044 AC-21). */
  override get canDelete(): boolean {
    return this.status !== 'Fulfilled' && super.canDelete;
  }

  override get statusBadge(): BadgeData {
    return getOnlineOrderBadge(this);
  }

  applies(action: OrderAction): boolean {
    return !!this.details?.actions.includes(action);
  }

  /** Fulfil for a paid or pay on delivery order, else Mark as paid: the server puts it first (AC-4). */
  isMainAction(action: OrderAction): boolean {
    return this.details?.actions[0] === action;
  }

  async loadDetails(): Promise<void> {
    try {
      this.details = await call<OrderDetails>(`${FULFILMENT}.order_details`, {
        name: this.name,
      });
      this.detailsFailed = false;
    } catch {
      this.details = null;
      this.detailsFailed = true;
    }
  }

  /** What is short when the order ships from `location` instead of its own (AC-12). */
  async getShortages(location: string): Promise<OrderShortage[]> {
    const { shortages } = await call<OrderDetails>(
      `${FULFILMENT}.order_details`,
      { name: this.name, location }
    );
    return shortages;
  }

  /** Reads the fields and details again. The details come last, since the form follows them. */
  async readAgain(): Promise<void> {
    try {
      await this.refresh();
    } catch {
      this.details = null;
      this.detailsFailed = true;
      return;
    }

    await this.loadDetails();
  }

  /**
   * Runs a server action and shows the order as it left it. After an error, with
   * or without an answer, the order is read again first, so the screen offers
   * only what applies now (AC-15).
   */
  async act(action: OrderAction, values: Record<string, unknown> = {}) {
    const method = action === 'cancel' ? 'cancel_order' : action;
    this.isActing = true;
    try {
      await call<OrderDetails>(`${FULFILMENT}.${method}`, {
        name: this.name,
        ...values,
      });
      await this.readAgain();
    } catch (error) {
      this.details = null;
      await this.readAgain();
      throw error;
    } finally {
      this.isActing = false;
      await this.fyo.observer.triggerSafely(
        `sync:${this.schemaName}`,
        this.name
      );
    }
  }

  /** Cancels unpaid orders together, up to 100, and says why any was skipped (AC-16). */
  static async cancelMany(
    names: string[],
    reason: string,
    note: string | null
  ): Promise<CancelledOrders> {
    return await call<CancelledOrders>(`${FULFILMENT}.cancel_orders`, {
      names,
      reason,
      note,
    });
  }

  /** Whether the user may work orders; the server checks again (AC-21). */
  static canWork(fyo: Fyo): boolean {
    return fyo.can('SalesInvoice', 'submit');
  }

  static override getActions(fyo: Fyo): Action[] {
    const getAction = (
      name: OrderAction,
      label: string,
      theme?: Action['theme']
    ): Action => ({
      label,
      theme,
      type: 'primary',
      condition: (doc) => (doc as OnlineOrder).applies(name),
      nextStep: (doc) =>
        (doc as OnlineOrder).isMainAction(name) ? label : undefined,
      action: async (doc) => {
        const { runOrderAction } = await import('src/utils/onlineOrders');
        await runOrderAction(doc as OnlineOrder, name);
      },
    });
    return [
      getAction('mark_paid', fyo.t`Mark as paid`),
      getAction('fulfil', fyo.t`Fulfil`),
      getAction('mark_unpaid', fyo.t`Mark as not paid`),
      getAction('keep_longer', fyo.t`Keep longer`),
      getAction('change_customer', fyo.t`Change customer`),
      getAction('cancel', fyo.t`Cancel order`, 'red'),
    ];
  }

  static override getListViewSettings(fyo: Fyo): ListViewSettings {
    return {
      columns: [
        'name',
        {
          label: fyo.t`Status`,
          fieldname: 'status',
          fieldtype: 'Select',
          badge: getOnlineOrderBadge,
          track: '11rem',
        },
        'buyer_name',
        'grand_total',
        'fulfilment',
        'date',
      ],
      openFilters: [['status', '=', 'Open']],
      searchLabel: fyo.t`Search all orders`,
      emptyMessage: fyo.t`No online orders yet.`,
    };
  }
}

/** One pill for where the order stands (AC-3). A row's `hold_until` is already the moment itself, read in the site's zone. */
export function getOnlineOrderBadge(order: RenderData | FrappeDoc): BadgeData {
  if (order.status === 'Fulfilled') {
    return { label: t`Fulfilled`, theme: 'green' };
  }

  if (order.status === 'Cancelled') {
    return {
      label: order.is_paid ? t`Cancelled, was paid` : t`Cancelled`,
      theme: 'red',
    };
  }

  if (order.status === 'Expired') {
    return { label: t`Expired`, theme: 'gray' };
  }

  if (order.is_paid) {
    return { label: t`Paid`, theme: 'green' };
  }

  if (order.hold_until && (order.hold_until as Date) <= new Date()) {
    return { label: t`Hold ended`, theme: 'gray' };
  }

  if (order.pay_on_delivery) {
    return {
      label:
        order.fulfilment === 'Pickup' ? t`Pay on pickup` : t`Pay on delivery`,
      theme: 'blue',
    };
  }

  return { label: t`Waiting for payment`, theme: 'amber' };
}
