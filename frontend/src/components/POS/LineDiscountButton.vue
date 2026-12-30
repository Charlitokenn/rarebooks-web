<template>
  <FrappeButton
    v-if="isRowDiscountOffered(row, permissions)"
    :theme="discount ? 'green' : 'gray'"
    :variant="discount ? 'subtle' : 'outline'"
    :size="size"
    icon-left="lucide-percent"
  >
    {{ label }}
    <span class="sr-only">{{ row.item }}</span>
  </FrappeButton>
</template>

<script setup lang="ts">
import { Button as FrappeButton } from 'frappe-ui';
import { t } from 'fyo';
import type { SalesInvoiceItem } from 'models/invoices/InvoiceItem';
import type { SalesInvoice } from 'models/invoices/SalesInvoice';
import {
  getDiscountLabel,
  getRowDiscount,
  isRowDiscountOffered,
} from 'src/utils/posDiscounts';
import type { POSPermissions } from 'src/utils/posSetup';
import { computed, inject, type Ref } from 'vue';

/** Opens a cart line's discount, and shows the one it has (spec 0050 AC-1). */
const props = defineProps<{ row: SalesInvoiceItem; size: 'xs' | 'md' }>();

const permissions = inject('posPermissions') as Ref<POSPermissions>;
const discount = computed(() => getRowDiscount(props.row));
const label = computed(() =>
  discount.value
    ? getDiscountLabel(discount.value, props.row.parentdoc as SalesInvoice)
    : t`Add discount`
);
</script>
