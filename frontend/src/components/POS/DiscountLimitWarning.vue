<template>
  <!-- Always there, so a screen reader hears the text when it comes. -->
  <div role="status">
    <p
      v-if="message"
      class="flex gap-2 rounded-4 bg-surface-amber-2 px-3 py-2 text-p-sm text-ink-amber-7"
    >
      <FrappeIcon icon="lucide-triangle-alert" class="mt-0.5 size-4 shrink-0" />
      {{ message }}
    </p>
  </div>
</template>

<script setup lang="ts">
import { Icon as FrappeIcon } from 'frappe-ui';
import type { SalesInvoice } from 'models/invoices/SalesInvoice';
import { getDiscountLimitMessage } from 'src/utils/posDiscounts';
import { computed, inject, type Ref } from 'vue';

/** Says above Pay why the open sale's discounts are above a limit, in the server's words (spec 0050 AC-31). */
const sale = inject('sinvDoc') as Ref<SalesInvoice>;
const message = computed(() => getDiscountLimitMessage(sale.value));
</script>
