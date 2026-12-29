import { PaymentMethodType } from 'models/types';
import { Money } from 'pesa';

export type ItemQtyMap = {
  [item: string]: { availableQty: number; [batch: string]: number };
};

export type ItemGroupMap = Record<string, string>;

/** What a cashier types a discount as, by the server's `sale_discount_type` values. */
export type DiscountType = 'Percent' | 'Amount';

/** A discount a cashier gave: a percent, or an amount off the whole line or sale. */
export type Discount =
  { type: 'Percent'; value: number } | { type: 'Amount'; value: Money };

export type ItemVisibility =
  'Inventory Items' | 'Non-Inventory Items' | 'All Items';

export type POSLayout = 'Classic' | 'Modern';

export const modalNames = [
  'Keyboard',
  'Discount',
  'Payment',
  'ShiftClose',
  'LoyaltyProgram',
  'SavedInvoice',
  'CouponCode',
  'PriceList',
  'ItemEnquiry',
  'ReturnSalesInvoice',
  'BatchSelection',
] as const;

export type ModalName = (typeof modalNames)[number];

/** Cart item errors share one toast, so repeated taps do not stack them. */
export const POS_ITEM_TOAST_ID = 'pos-item-error';

export interface POSItem {
  id?: number;
  image?: string;
  name: string;
  itemCode?: string;
  barcode?: string;
  rate: Money;
  item?: string;
  batch?: string;
  availableQty: number;
  trackItem?: boolean;
  unit: string;
  hasBatch: boolean;
  hasSerialNumber: boolean;
  itemGroup?: string;
}

/** The icon for each kind of payment method. */
export const paymentMethodIcons: Record<PaymentMethodType, string> = {
  Cash: 'lucide-banknote',
  Bank: 'lucide-landmark',
  Transfer: 'lucide-arrow-right-left',
};

/** A payment method the cashier picks, by Books Payment Method fieldnames. */
export type PaymentMethodOption = {
  name: string;
  type?: PaymentMethodType;
  requires_clearance_date?: boolean;
};
