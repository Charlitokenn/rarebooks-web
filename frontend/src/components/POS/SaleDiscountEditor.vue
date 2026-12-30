<template>
  <DiscountEditor
    ref="editor"
    :discount="discount"
    :base="base"
    :left="getDiscountLeft(sale)"
    :taken="sale.cashier_discount_total"
    :amount-label="t`Amount off the whole sale`"
    :lines="lines"
    :only-remove="!areDiscountsAllowed(permissions)"
    @change="change"
  />
</template>

<script setup lang="ts">
import { t } from 'fyo';
import type { SalesInvoice } from 'models/invoices/SalesInvoice';
import { fyo } from 'src/initFyo';
import { showToast } from 'src/utils/interactive';
import {
  areDiscountsAllowed,
  getDiscountLeft,
  getSaleDiscount,
  getUndiscountedAmount,
} from 'src/utils/posDiscounts';
import {
  posSaleDiscountKey,
  type POSSaleDiscount,
} from 'src/utils/posSaleDiscount';
import type { POSPermissions } from 'src/utils/posSetup';
import { computed, inject, ref, type Ref } from 'vue';
import DiscountEditor from './DiscountEditor.vue';
import { type Discount, POS_ITEM_TOAST_ID } from './types';

/** The discount of the whole sale, with the server's totals under it. */
const sale = inject('sinvDoc') as Ref<SalesInvoice>;
const permissions = inject('posPermissions') as Ref<POSPermissions>;
const saleDiscount = inject(posSaleDiscountKey) as POSSaleDiscount;

const editor = ref<InstanceType<typeof DiscountEditor>>();
const discount = computed(() => getSaleDiscount(sale.value));
const base = computed(() =>
  (sale.value.items ?? []).reduce(
    (total, row) => total.add(getUndiscountedAmount(row)),
    fyo.pesa(0)
  )
);
const lines = computed(() => {
  // Includes tax, and is less any redeemed points.
  const total = {
    label: t`Grand Total`,
    value: sale.value.grand_total ?? fyo.pesa(0),
    strong: true,
  };
  if (!discount.value) {
    return [total];
  }

  const value = sale.value.total_discount ?? fyo.pesa(0);
  return [{ label: t`Discount`, value, isDiscount: true }, total];
});

async function change(value: Discount | null) {
  try {
    await saleDiscount.set(value);
  } catch (error) {
    showToast({
      id: POS_ITEM_TOAST_ID,
      type: 'error',
      message: t`${error as string}`,
    });
  }
}

defineExpose({ commit: () => editor.value?.commit() ?? true });
</script>
