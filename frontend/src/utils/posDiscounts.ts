import { t } from 'fyo';
import type { SalesInvoiceItem } from 'models/invoices/InvoiceItem';
import type { SalesInvoice } from 'models/invoices/SalesInvoice';
import type { Money } from 'pesa';
import type { Discount } from 'src/components/POS/types';
import { fyo } from 'src/initFyo';
import { setPOSRowValue } from './posCart';
import type { POSPermissions } from './posSetup';

/** The percents the discount sheet offers in one tap. */
const QUICK_PERCENTS = [5, 10, 15, 20];

/** Whether the POS offers coupons on the sale: the feature is on and its totals can still change. */
export function isCouponOffered(sale: SalesInvoice): boolean {
  return (
    !!fyo.singles.AccountingSettings?.enable_coupon_code && !sale.isSubmitted
  );
}

/** Whether the POS offers points on the sale: also a sale, not a return, whose customer has a program. */
export function isLoyaltyOffered(sale: SalesInvoice): boolean {
  return (
    !!fyo.singles.AccountingSettings?.enable_loyalty_program &&
    !sale.isSubmitted &&
    !sale.isReturn &&
    !!sale.loyalty_program
  );
}

/** Whether the POS offers another price list on the sale. */
export function isPriceListOffered(sale: SalesInvoice): boolean {
  return (
    !!fyo.singles.AccountingSettings?.enable_price_list && !sale.isSubmitted
  );
}

/** Whether the cashier can apply a coupon now; the server checks it again at save. */
export function canApplyCoupon(sale: SalesInvoice): boolean {
  return isCouponOffered(sale) && hasItemsAndCustomer(sale);
}

/** Whether the cashier can redeem points now: also needs points left. */
export function canRedeemLoyalty(sale: SalesInvoice): boolean {
  return (
    isLoyaltyOffered(sale) &&
    hasItemsAndCustomer(sale) &&
    (sale.available_loyalty_points ?? 0) > 0
  );
}

function hasItemsAndCustomer(sale: SalesInvoice): boolean {
  return !!sale.items?.length && !!sale.party;
}

/** Whether the cashier may give discounts: the feature and the POS profile both allow it. */
export function areDiscountsAllowed(permissions: POSPermissions): boolean {
  return (
    !!fyo.singles.AccountingSettings?.enable_discounting &&
    permissions.canEditDiscount
  );
}

/** Whether the cashier can discount the cart row; one that a pricing rule applies to keeps the rule's price. */
export function canDiscountRow(
  row: SalesInvoiceItem,
  permissions: POSPermissions
): boolean {
  const sale = row.parentdoc;
  return (
    areDiscountsAllowed(permissions) &&
    !row.is_free_item &&
    !row.pricing_rule &&
    !sale?.isSubmitted &&
    !sale?.isReturn
  );
}

/** The discount on the cart row itself, or none. */
export function getRowDiscount(row: SalesInvoiceItem): Discount | null {
  if (row.set_item_discount_amount) {
    const value = row.item_discount_amount;
    return value && !value.isZero() ? { type: 'Amount', value } : null;
  }

  const value = row.item_discount_percent;
  return value ? { type: 'Percent', value } : null;
}

/** Gives the cart row a discount in place of the one it has, or takes it off. */
export async function setRowDiscount(
  row: SalesInvoiceItem,
  discount: Discount | null
) {
  if (discount?.type === 'Amount') {
    await setPOSRowValue(row, 'item_discount_amount', discount.value);
    return;
  }

  await setPOSRowValue(row, 'item_discount_percent', discount?.value ?? 0);
}

/** What a row's percent or amount comes off: its amount, or its taxed total where discounts apply after tax. */
export function getUndiscountedAmount(row: SalesInvoiceItem): Money {
  const isAfterTax = !!row.parentdoc?.discount_after_tax;
  return (isAfterTax ? row.item_taxed_total : row.amount) ?? fyo.pesa(0);
}

/** A discount as the cart shows it, such as "10% off". */
export function getDiscountLabel(discount: Discount): string {
  if (discount.type === 'Percent') {
    return t`${discount.value}% off`;
  }

  return t`${fyo.format(discount.value, 'Currency')} off`;
}

/** The percents to offer in one tap. */
export function getQuickPercents(): number[] {
  return QUICK_PERCENTS;
}

/** Why a typed discount can't be given off `base`, or nothing; the server checks it again at save. */
export function getDiscountError(discount: Discount, base: Money): string {
  if (discount.type === 'Percent') {
    if (discount.value < 0) {
      return t`Value cannot be negative.`;
    }

    return discount.value > 100
      ? t`Discount percent cannot be greater than 100.`
      : '';
  }

  if (discount.value.isNegative()) {
    return t`Value cannot be negative.`;
  }

  return discount.value.gt(base)
    ? t`The discount cannot be more than ${fyo.format(base, 'Currency')}.`
    : '';
}
