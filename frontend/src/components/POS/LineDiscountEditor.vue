<template>
  <DiscountEditor
    ref="editor"
    :key="row.name"
    :discount="getRowDiscount(row)"
    :base="undiscounted.abs()"
    :amount-label="t`Amount off the whole line`"
    :lines="lines"
    @change="change"
  />
</template>

<script setup lang="ts">
import { t } from 'fyo';
import type { SalesInvoiceItem } from 'models/invoices/InvoiceItem';
import { showToast } from 'src/utils/interactive';
import {
  getRowDiscount,
  getUndiscountedAmount,
  setRowDiscount,
} from 'src/utils/posDiscounts';
import { computed, ref } from 'vue';
import DiscountEditor from './DiscountEditor.vue';
import { type Discount, POS_ITEM_TOAST_ID } from './types';

/** The discount of one cart line, with the server's amounts under it. */
const props = defineProps<{ row: SalesInvoiceItem }>();

const editor = ref<InstanceType<typeof DiscountEditor>>();
const undiscounted = computed(() => getUndiscountedAmount(props.row));
const lines = computed(() => {
  const amount = { label: t`Amount`, value: undiscounted.value };
  if (!getRowDiscount(props.row)) {
    return [{ ...amount, strong: true }];
  }

  const total = props.row.item_discounted_total ?? undiscounted.value;
  return [
    amount,
    {
      label: t`Discount`,
      value: undiscounted.value.sub(total),
      isDiscount: true,
    },
    { label: t`Amount after discount`, value: total, strong: true },
  ];
});

async function change(discount: Discount | null) {
  try {
    await setRowDiscount(props.row, discount);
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
