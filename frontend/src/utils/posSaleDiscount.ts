import { t } from 'fyo';
import type { SalesInvoice } from 'models/invoices/SalesInvoice';
import type { Discount } from 'src/components/POS/types';
import { fyo } from 'src/initFyo';
import { watch, type InjectionKey } from 'vue';
import { showToast } from './interactive';
import { getSaleDiscount } from './posDiscounts';

export interface POSSaleDiscount {
  /** Gives the open sale a discount in place of the one it has, or takes it off. */
  set(discount: Discount | null): Promise<void>;
  /** Marks the open sale as the POS's, whose previews may take its discount off (spec 0050 AC-24). */
  setOpen(isOpen: boolean): void;
  /** Reads the open sale again without a message, after it was loaded again. */
  reload(load: () => Promise<unknown>): Promise<void>;
}

export const posSaleDiscountKey = Symbol(
  'posSaleDiscount'
) as InjectionKey<POSSaleDiscount>;

/**
 * The discount on the whole POS sale `getSale` returns. Previews are quiet, so
 * this says when and why one came off that the cashier did not remove
 * (spec 0050 AC-14, AC-15, AC-22).
 */
export function usePOSSaleDiscount(
  getSale: () => SalesInvoice
): POSSaleDiscount {
  let isOpen = true;
  let isReloading = false;
  /** What the cashier last gave the open sale, or the held sale came with. */
  let given = getSaleDiscount(getSale());
  let currency = getSale().currency;

  // Sync, so the first preview of a sale that opens already has its mark.
  watch(
    getSale,
    (sale, previous) => {
      if (previous) {
        previous.isOpenInPOS = false;
      }
      sale.isOpenInPOS = isOpen;
      readSale();
    },
    { immediate: true, flush: 'sync' }
  );

  // One watcher, as a preview can change the currency and drop the discount at once.
  watch(
    () => {
      const sale = getSale();
      return [
        sale,
        sale.currency,
        sale.sale_discount_type,
        sale.items?.length ?? 0,
      ] as const;
    },
    ([sale, , type, itemCount]) => {
      const previousCurrency = currency;
      currency = sale.currency || currency;
      if (!isOpen || isReloading || !sale.fieldMap || sale.isSubmitted) {
        return;
      }

      // An empty cart's discount must not wait for a preview to reach the next customer (AC-15).
      if (!itemCount) {
        if (type) {
          void set(null);
        }
        given = null;
        return;
      }

      if (!given) {
        return;
      }

      const hasNewCurrency =
        !!previousCurrency && currency !== previousCurrency;
      if (hasNewCurrency && given.type === 'Amount') {
        void set(null);
        showRemoved(t`The currency changed, so the sale discount was removed.`);
        return;
      }

      if (!type) {
        given = null;
        showRemoved(
          sale.is_pricing_rule_applied
            ? t`A pricing rule or coupon now applies, so the sale discount was removed.`
            : t`The sale discount was more than the sale, so it was removed.`
        );
      }
    }
  );

  /** Takes the open sale as it is now, so nothing that changed before counts. */
  function readSale() {
    const sale = getSale();
    given = getSaleDiscount(sale);
    currency = sale.currency;
  }

  async function set(discount: Discount | null) {
    const sale = getSale();
    // Removed first, given last, so a sale halfway there looks like neither.
    if (!discount) {
      given = null;
    }
    await setSaleDiscount(sale, discount);
    if (discount && sale === getSale()) {
      given = discount;
    }
  }

  return {
    set,
    setOpen(value: boolean) {
      const isReopened = value && !isOpen;
      const sale = getSale();
      isOpen = value;
      sale.isOpenInPOS = value;
      if (!isReopened) {
        return;
      }

      // The Sales Invoice form may have changed the sale; what it kept stays (AC-24).
      readSale();
      if (given && !sale.items?.length && !sale.isSubmitted) {
        void set(null);
      }
    },
    async reload(load: () => Promise<unknown>) {
      isReloading = true;
      try {
        await load();
      } finally {
        readSale();
        isReloading = false;
      }
    },
  };
}

/** The value goes in before its type and the unused one out after, so the sale never shows a type without one. */
async function setSaleDiscount(sale: SalesInvoice, discount: Discount | null) {
  if (discount?.type === 'Amount') {
    await sale.set('sale_discount_amount', discount.value);
    await sale.set('sale_discount_type', 'Amount');
    await sale.set('sale_discount_percent', 0);
    return;
  }

  if (discount) {
    await sale.set('sale_discount_percent', discount.value);
  }
  await sale.set('sale_discount_type', discount?.type ?? null);
  await sale.set('sale_discount_amount', fyo.pesa(0));
  if (!discount) {
    await sale.set('sale_discount_percent', 0);
  }
}

function showRemoved(message: string) {
  showToast({ id: 'pos-sale-discount-removed', type: 'warning', message });
}
