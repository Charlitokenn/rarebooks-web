import { Fyo } from 'fyo';
import {
  Action,
  HiddenMap,
  ListViewSettings,
  ReadOnlyMap,
  RequiredMap,
} from 'fyo/model/types';
import { getDocStatusListColumn, getInvoiceActions } from 'models/helpers';
import type { Money } from 'pesa';
import { getInsufficientItems } from 'models/inventory/insufficientStock';
import { ModelNameEnum } from 'models/types';
import { locationTrackingOn } from 'src/utils/locations';
import type { SubmitWarning } from 'src/frappe/document';
import { AppliedCouponCode } from './AppliedCouponCode';
import { INVOICE_FIELDS, Invoice } from './Invoice';
import { SalesInvoiceItem } from './InvoiceItem';
import { PricingRuleDetail } from './PricingRuleDetail';
import { SalesInvoicePayment } from './SalesInvoicePayment';
import { TaxSummary } from './TaxSummary';

export class SalesInvoice extends Invoice {
  static override doctype = 'Books Sales Invoice';
  static override presentation = {
    label: 'Sales Invoice',
    nameField: { label: 'Invoice No', hidden: true },
    fields: INVOICE_FIELDS,
    fileFields: [
      'name',
      'number_series',
      'party',
      'account',
      'date',
      'location',
      'price_list',
      'items',
      'net_total',
      'total_discount',
      'taxes',
      'loyalty_points_amount',
      'base_grand_total',
      'grand_total',
      'currency',
      'exchange_rate',
      'discount_after_tax',
      'make_auto_payment',
      'make_auto_stock_transfer',
      'outstanding_amount',
      'stock_not_transferred',
      'terms',
      'attachment',
      'back_reference',
      'return_against',
      'status',
      'coupons',
      'quote',
      'loyalty_program',
      'available_loyalty_points',
      'redeem_loyalty_points',
      'loyalty_points',
      'payments',
      'pricing_rule_detail',
    ],
  };
  static override rowModels = {
    items: SalesInvoiceItem,
    taxes: TaxSummary,
    coupons: AppliedCouponCode,
    payments: SalesInvoicePayment,
    pricing_rule_detail: PricingRuleDetail,
  };

  coupons?: AppliedCouponCode[];
  /** The customer's program and its points, as the server's preview fills them. */
  loyalty_program?: string;
  available_loyalty_points?: number;
  /** The discount a POS cashier gave on the whole sale; the server splits it over the rows (spec 0050). */
  sale_discount_type?: 'Percent' | 'Amount' | null;
  sale_discount_percent?: number;
  sale_discount_amount?: Money;
  /** What cashiers took off the open sale and the most they may, by the server; the limit counts only while one is set. */
  cashier_discount_total?: Money;
  cashier_discount_limit?: Money;
  has_cashier_discount_limit?: boolean;
  /** Why the server would refuse the open sale's discounts, else empty (spec 0050 AC-31). */
  discount_limit_message?: string | null;
  is_pricing_rule_applied?: boolean;

  /** Never saved: the POS has the sale open, so its previews may take the sale discount off. */
  isOpenInPOS = false;

  override hidden: HiddenMap = {
    ...this.hidden,
    ...this.postingHidden,
    coupons: () => !this.fyo.singles.AccountingSettings?.enable_coupon_code,
    pricing_rule_detail: () =>
      !this.fyo.singles.AccountingSettings?.enable_pricing_rule,
  };

  override readOnly: ReadOnlyMap = { ...this.postingReadOnly };

  override required: RequiredMap = {
    ...this.required,
    ...this.postingRequired,
  };

  override async preview(kwargs?: Record<string, unknown>) {
    await super.preview(
      this.isOpenInPOS ? { ...kwargs, drop_sale_discount: true } : kwargs
    );
  }

  /** The server ships no short stock, so a Yes submits without the shipment. */
  override async getSubmitWarning(): Promise<SubmitWarning | undefined> {
    if (!this.make_auto_stock_transfer) {
      return undefined;
    }

    const insufficient = await getInsufficientItems(this);
    if (!insufficient.length) {
      return undefined;
    }

    const list = insufficient
      .map(({ item, quantity }) => `${item} (${quantity})`)
      .join(', ');
    return {
      title: this.fyo.t`Insufficient quantity`,
      detail: [
        this.fyo
          .t`The following items have insufficient quantity for Shipment: ${list}`,
        this.fyo.t`Continue submitting Sales Invoice?`,
      ],
      accept: () => this.set('make_auto_stock_transfer', false),
    };
  }

  static getListViewSettings(): ListViewSettings {
    return {
      columns: [
        'name',
        getDocStatusListColumn(),
        'party',
        'date',
        ...(locationTrackingOn() ? ['location'] : []),
        'base_grand_total',
        'outstanding_amount',
      ],
    };
  }

  static getActions(fyo: Fyo): Action[] {
    return getInvoiceActions(fyo, ModelNameEnum.SalesInvoice);
  }
}
