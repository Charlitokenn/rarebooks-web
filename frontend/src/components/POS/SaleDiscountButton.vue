<template>
  <FrappeButton
    v-if="isSaleDiscountOffered(sale, permissions)"
    :theme="discount ? 'green' : 'gray'"
    :variant="discount ? 'subtle' : isMobile ? 'outline' : undefined"
    :size="isMobile ? 'md' : undefined"
    icon-left="lucide-percent"
    :disabled="!!getSaleDiscountBlock(sale)"
    :label="label"
  />
</template>

<script setup lang="ts">
import { Button as FrappeButton } from 'frappe-ui';
import { t } from 'fyo';
import type { SalesInvoice } from 'models/invoices/SalesInvoice';
import { fyo } from 'src/initFyo';
import {
  formatSaleMoney,
  getDiscountLabel,
  getSaleDiscount,
  getSaleDiscountBlock,
  isSaleDiscountOffered,
} from 'src/utils/posDiscounts';
import type { POSPermissions } from 'src/utils/posSetup';
import { isMobile } from 'src/utils/viewport';
import { computed, inject, type Ref } from 'vue';

/** Opens the discount of the whole sale, and shows the one it has (spec 0050 AC-4). */
const sale = inject('sinvDoc') as Ref<SalesInvoice>;
const permissions = inject('posPermissions') as Ref<POSPermissions>;

const discount = computed(() => getSaleDiscount(sale.value));
const label = computed(() => {
  if (!discount.value) {
    return t`Add sale discount`;
  }

  const given = t`Sale discount: ${getDiscountLabel(discount.value, sale.value)}`;
  // The phone shows the amount beside it, and an amount says it itself.
  if (isMobile.value || discount.value.type === 'Amount') {
    return given;
  }

  const amount = formatSaleMoney(
    sale.value.total_discount ?? fyo.pesa(0),
    sale.value
  );
  return `${given} · ${amount}`;
});
</script>
