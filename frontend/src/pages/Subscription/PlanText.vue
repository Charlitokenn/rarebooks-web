<template>
  <span class="block min-w-0 text-base">
    <span class="block font-medium">{{
      getPeriodLabel(price.billing_period)
    }}</span>
    <span class="block tabular-nums text-ink-gray-7">{{
      price.amount_text
    }}</span>
    <span
      v-if="saving"
      class="mt-1 block text-sm text-ink-green-7"
      data-testid="lipa-namba-saving"
      >{{ saving }}</span
    >
  </span>
</template>

<script setup lang="ts">
import { getPeriodLabel, type LipaNambaPrice } from 'src/utils/subscription';

defineProps<{ price: LipaNambaPrice; saving?: string | null }>();
</script>
