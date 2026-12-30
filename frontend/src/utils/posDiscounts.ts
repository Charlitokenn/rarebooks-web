import { t } from 'fyo';
import type { SalesInvoiceItem } from 'models/invoices/InvoiceItem';
import type { SalesInvoice } from 'models/invoices/SalesInvoice';
import type { Money } from 'pesa';
import type { Discount } from 'src/components/POS/types';
import { DEFAULT_CURRENCY } from 'fyo/utils/consts';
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
    !sale?.isReturn &&
    // Discounts of a sale and its lines never add up (spec 0050 AC-13).
    !(sale as SalesInvoice | undefined)?.sale_discount_type
  );
}

/**
 * Whether the cashier can only take the row's discount off: a pricing rule
 * started to apply to a row that still holds one of theirs (spec 0050 AC-31).
 */
export function isRowDiscountOnlyRemovable(
  row: SalesInvoiceItem,
  permissions: POSPermissions
): boolean {
  const sale = row.parentdoc as SalesInvoice | undefined;
  return (
    areDiscountsAllowed(permissions) &&
    !!row.pricing_rule &&
    !row.is_free_item &&
    !!row.cashier_discount?.isPositive() &&
    !sale?.isSubmitted &&
    !sale?.isReturn &&
    !sale?.sale_discount_type
  );
}

/** Whether the cart row shows its discount button. */
export function isRowDiscountOffered(
  row: SalesInvoiceItem,
  permissions: POSPermissions
): boolean {
  return (
    canDiscountRow(row, permissions) ||
    isRowDiscountOnlyRemovable(row, permissions)
  );
}

/** Whether only the sale discount keeps the cashier from discounting the row, which its sheet explains. */
export function isSaleDiscountInTheWay(
  row: SalesInvoiceItem,
  permissions: POSPermissions
): boolean {
  const sale = row.parentdoc as SalesInvoice | undefined;
  return (
    areDiscountsAllowed(permissions) &&
    !row.is_free_item &&
    !sale?.isSubmitted &&
    !!sale?.sale_discount_type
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

/** The discount on the whole sale, or none. */
export function getSaleDiscount(sale: SalesInvoice): Discount | null {
  if (sale.sale_discount_type === 'Amount') {
    const value = sale.sale_discount_amount;
    return value && !value.isZero() ? { type: 'Amount', value } : null;
  }

  const value = sale.sale_discount_percent;
  return sale.sale_discount_type === 'Percent' && value
    ? { type: 'Percent', value }
    : null;
}

/**
 * Whether the cart shows the sale discount: on a POS sale with items, while
 * discounts are allowed. A draft that has one shows it even when they aren't,
 * so the cashier can take it off (spec 0050 AC-4).
 */
export function isSaleDiscountOffered(
  sale: SalesInvoice,
  permissions: POSPermissions
): boolean {
  return (
    !!sale.is_pos &&
    !!sale.items?.length &&
    !sale.isSubmitted &&
    !sale.isReturn &&
    (areDiscountsAllowed(permissions) || !!getSaleDiscount(sale))
  );
}

/** Why the sale can't be given a discount now, or nothing (spec 0050 AC-13). */
export function getSaleDiscountBlock(sale: SalesInvoice): string {
  if (getSaleDiscount(sale)) {
    return '';
  }

  // First, since a rule fills the rows' discounts too.
  if (sale.is_pricing_rule_applied) {
    return t`A pricing rule or coupon already applies.`;
  }

  return (sale.items ?? []).some((row) => getRowDiscount(row))
    ? t`Remove the item discounts first.`
    : '';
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

/** A discount of the sale as the cart shows it, such as "10% off". */
export function getDiscountLabel(
  discount: Discount,
  sale: SalesInvoice
): string {
  if (discount.type === 'Percent') {
    return t`${discount.value}% off`;
  }

  return t`${formatSaleMoney(discount.value, sale)} off`;
}

/** What holds a discount: what it comes off, and the cashier's two limits (spec 0050 AC-28). */
export interface DiscountLimits {
  /** What the discount comes off. */
  base: Money;
  /** The maximum percent; 0 is none. */
  maximum: number;
  /** What the maximum amount leaves for it after the sale's other discounts, or null without one. */
  left: Money | null;
  /** What the discount takes off now. A value that takes off less is always applied (AC-30). */
  given: Money;
}

/** What the maximum amount leaves for the row's discount, or for the whole sale's, or null without one. */
export function getDiscountLeft(
  sale: SalesInvoice,
  row?: SalesInvoiceItem
): Money | null {
  if (!sale.has_cashier_discount_limit) {
    return null;
  }

  const limit = sale.cashier_discount_limit ?? fyo.pesa(0);
  if (!row) {
    return limit;
  }

  const total = sale.cashier_discount_total ?? fyo.pesa(0);
  const left = limit.sub(total.sub(row.cashier_discount ?? 0));
  return left.isNegative() ? fyo.pesa(0) : left;
}

/** The most the discount can take off, the lower limit deciding. */
export function getHighestDiscount(
  limits: DiscountLimits,
  sale: SalesInvoice
): Money {
  const byPercent = getHighestByPercent(limits, sale);
  return limits.left?.lt(byPercent) ? limits.left : byPercent;
}

function getHighestByPercent(
  { base, maximum }: DiscountLimits,
  sale: SalesInvoice
): Money {
  return maximum ? getPercentOf(base, maximum, sale) : base;
}

/** The percents to offer in one tap, up to both limits. */
export function getQuickPercents(
  { base, maximum, left }: DiscountLimits,
  sale: SalesInvoice
): number[] {
  return QUICK_PERCENTS.filter(
    (percent) =>
      (!maximum || percent <= maximum) &&
      (!left || getPercentOf(base, percent, sale).lte(left))
  );
}

/** What the sheet says about the limits before anything is refused. */
export function getDiscountNote(
  limits: DiscountLimits,
  sale: SalesInvoice
): string {
  const { maximum, left } = limits;
  if (!left) {
    return maximum ? t`The maximum discount is ${maximum}%.` : '';
  }

  // A limit too small for the sale's currency leaves nothing by itself.
  if (left.isZero() && !sale.cashier_discount_limit?.isZero()) {
    return t`The other discounts on this sale already reach the maximum.`;
  }

  return t`You can take off up to ${formatSaleMoney(getHighestDiscount(limits, sale), sale)}.`;
}

/** Why a typed discount can't be given on the sale. The server checks it again at save. */
export function getDiscountError(
  discount: Discount,
  limits: DiscountLimits,
  sale: SalesInvoice
): string {
  const { base, maximum, left, given } = limits;
  const isPercent = discount.type === 'Percent';
  const isNegative = isPercent
    ? discount.value < 0
    : discount.value.isNegative();
  if (isNegative) {
    return t`Value cannot be negative.`;
  }

  if (isPercent && discount.value > 100) {
    return t`Discount percent cannot be greater than 100.`;
  }

  const amount = isPercent
    ? getPercentOf(base, discount.value, sale)
    : discount.value;
  if (amount.lte(base) && amount.lt(given)) {
    return '';
  }

  // A percent is compared as one, so rounding never refuses exactly the maximum.
  const byPercent = getHighestByPercent(limits, sale);
  const isAbovePercent = isPercent
    ? !!maximum && discount.value > maximum
    : amount.gt(byPercent);
  if (!isAbovePercent && !left?.lt(amount)) {
    return '';
  }

  const highest = getHighestDiscount(limits, sale);
  const limit = t`The discount cannot be more than ${formatSaleMoney(highest, sale)}.`;
  if (!maximum || left?.lt(byPercent)) {
    return limit;
  }

  const percent = t`The maximum discount is ${maximum}%.`;
  return isPercent ? percent : `${percent} ${limit}`;
}

/** Why the open sale can't be held or paid with its discounts, or nothing; a submitted one always can (spec 0050 AC-31). */
export function getDiscountLimitMessage(sale: SalesInvoice): string {
  return (!sale.isSubmitted && sale.discount_limit_message) || '';
}

/** An amount of the sale in its own currency, which may not be the company's. */
export function formatSaleMoney(amount: Money, sale: SalesInvoice): string {
  return fyo.format(amount, sale.fieldMap.grand_total, sale);
}

function getPercentOf(base: Money, percent: number, sale: SalesInvoice): Money {
  return roundToCurrency(base.percent(percent), sale.documentCurrency);
}

/** The amount in the currency's smallest unit, as the server rounds money. */
function roundToCurrency(amount: Money, currency: string): Money {
  const { maximumFractionDigits } = new Intl.NumberFormat('en', {
    style: 'currency',
    currency: currency || DEFAULT_CURRENCY,
  }).resolvedOptions();
  return amount.clip(maximumFractionDigits ?? 2);
}
